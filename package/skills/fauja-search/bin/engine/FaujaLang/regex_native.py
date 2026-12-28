# SPDX-License-Identifier: MPL-2.0
"""Optional native accelerator for a conservative, tested subset of custom regex."""
from __future__ import annotations

import ctypes
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys

from .file_ops import _path

_BATCH = 256
_ALLOWED_ESCAPES = frozenset(r"\.^$*+?()[]{}|-") | {"n", "r", "t", "A"}

def eligible(spec):
    """Fail closed: Python retains full Unicode/category, empty and capture semantics."""
    kind, pattern, filters = spec
    if kind != "CUSTOM" or filters or not isinstance(pattern, str) or not pattern.isascii() or len(pattern) > 1024:
        return False
    if any(m[1] not in _ALLOWED_ESCAPES for m in re.finditer(r"\\(.)", pattern)):
        return False
    try:
        # The private stdlib parser is only a conservative gate. If unavailable, fall back.
        from re import _parser as parser, _constants as c
        compiled = re.compile(pattern)
        if compiled.groupindex or compiled.flags & ~(re.UNICODE | re.MULTILINE | re.DOTALL):
            return False
        tree = parser.parse(pattern, 0)
        if tree.getwidth()[0] == 0:
            return False
        def ok(ops):
            for op, arg in ops:
                if op in (c.LITERAL, c.NOT_LITERAL, c.ANY):
                    continue
                if op == c.IN and all(code in (c.LITERAL, c.RANGE, c.NEGATE) for code, _ in arg):
                    continue
                if op == c.AT and arg in (c.AT_BEGINNING,c.AT_BEGINNING_LINE,
                                           c.AT_BEGINNING_STRING,c.AT_END,c.AT_END_LINE):
                    continue
                if op in (c.MAX_REPEAT,c.MIN_REPEAT) and ok(arg[2]):
                    continue
                if op == c.SUBPATTERN and not arg[1] and not arg[2] and ok(arg[3]):
                    continue
                if op == c.BRANCH and all(ok(branch) for branch in arg[1]):
                    continue
                return False
            return True
        return ok(tree)
    except (ImportError, AttributeError, ValueError, re.error, RecursionError, OverflowError):
        return False

@lru_cache(maxsize=1)
def _load():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        return None
    directory = Path(__file__).parent / "_regex_native_bin"
    pcre, core = directory / "libpcre2-8-0.dll", directory / "fauja_regex.dll"
    if not pcre.is_file() or not core.is_file():
        return None
    try:
        lib = ctypes.CDLL(str(pcre.resolve()), winmode=0x1100)
        dll = ctypes.CDLL(str(core.resolve()), winmode=0x1100)
        dll.fauja_regex_scan.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p),
            ctypes.c_size_t, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        dll.fauja_regex_scan.restype = ctypes.c_void_p
        dll.fauja_regex_release.argtypes = [ctypes.c_void_p]
        dll.fauja_regex_release.restype = None
        return lib, dll
    except (OSError, AttributeError):
        return None

def available():
    return os.environ.get("FAUJA_DISABLE_NATIVE") != "1" and _load() is not None

def try_search(spec, source, base_dir, check_cancelled):
    """Return original search rows, or None to request the existing Python fallback."""
    if not eligible(spec) or not available() or source[0] not in {"FILE","FOLDER"}:
        return None
    kind, value, recursive = source
    path = _path(value, base_dir, kind)
    if kind == "FOLDER" and not path.is_dir():
        return None
    files = []
    for file in ((path,) if kind == "FILE" else path.rglob("*") if recursive else path.glob("*")):
        check_cancelled()
        if kind == "FOLDER" and not file.is_file():
            continue
        files.append(str(file))
    lib, dll = _load()
    result = []
    pattern = spec[1].encode("ascii")
    for start in range(0, len(files), _BATCH):
        check_cancelled()
        batch = files[start:start+_BATCH]
        paths = (ctypes.c_wchar_p * len(batch))(*batch)
        error = ctypes.c_int()
        pointer = dll.fauja_regex_scan(lib._handle, paths, len(batch), pattern,
                                     min(4,len(batch)), int(kind=="FOLDER"), ctypes.byref(error))
        if not pointer:
            return None
        try:
            rows = json.loads(ctypes.string_at(pointer))
        except (ValueError, UnicodeError):
            return None
        finally:
            dll.fauja_regex_release(pointer)
        for i,line,offset,match in rows:
            check_cancelled()
            result.append({"source":batch[i],"valeur":match,"position":offset,"ligne":line,"groupes":{}})
    return result
