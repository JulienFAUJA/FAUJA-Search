# SPDX-License-Identifier: MPL-2.0
"""Optional, all-or-nothing adapter for fauja_regex_project_v2."""
from __future__ import annotations

import ctypes as C
from itertools import islice
import json
import os
import re

from . import regex_native
from .search_contract import NATIVE_BITS, VERSION, collect, compact, relative_name, scalar

_BATCH = 256
_THREADS = min(6, (getattr(os, "process_cpu_count", os.cpu_count)() or 1))
_UNLIMITED = (1 << 64) - 1
_CANCEL = C.CFUNCTYPE(C.c_int)
_U32, _U64 = C.c_uint32, C.c_uint64


class _Request(C.Structure):
    _fields_ = [(name, _U32) for name in ("abi", "size", "mask", "threads", "folder", "count")] + [
        ("row_limit", _U64), ("library", C.c_void_p), ("paths", C.POINTER(C.c_wchar_p)),
        ("pattern", C.c_char_p), ("cancelled", _CANCEL)]


class _Rejected(Exception):
    """Retry the entire query. Never expose rows from the incomplete attempt."""


def _capabilities():
    if not regex_native.available():
        return 0, 0, False
    try:
        _, dll = regex_native._load()
        dll.fauja_regex_project_v2.argtypes = [
            C.POINTER(_Request), C.POINTER(_U64), C.POINTER(C.c_void_p)]
        dll.fauja_regex_project_v2.restype = C.c_int
        return (dll.fauja_regex_projection_abi(), dll.fauja_regex_projection_fields(),
                bool(dll.fauja_regex_avx2()))
    except (AttributeError, OSError):
        return 0, 0, False


def available():
    abi, mask, avx2 = _capabilities()
    return abi == VERSION and avx2 and bool(mask)


def _compatible(spec, kind, selection):
    if kind not in {"FILE", "FOLDER"} or not all(f in NATIVE_BITS for f in selection.fields):
        return False
    if not regex_native.eligible(spec):
        return False
    # Exclude embedded C terminators, Python-only flags, POSIX classes and quantifiers
    # whose interpretation changed across PCRE2 versions.
    pattern = spec[1]
    if ("\0" in pattern or re.search(r"\(\?[ims]*u|\{,|\{\s|\[\[:|&&|~~|--", pattern)
            or re.search(r"\{[^{}]*\s[^{}]*\}", pattern)):
        return False
    abi, mask, avx2 = _capabilities()
    return abi == VERSION and avx2 and all(mask & NATIVE_BITS[f] for f in selection.fields)


def _scan(batch, pattern, mask, folder, limit, check):
    lib, dll = regex_native._load()
    failures = []

    @_CANCEL
    def cancelled():
        try:
            check()
            return 0
        except BaseException as error:
            failures.append(error)
            return 1

    paths = (C.c_wchar_p * len(batch))(*(str(p) for p in batch))
    request = _Request(VERSION, C.sizeof(_Request), mask, min(_THREADS, len(batch)), folder,
                       len(batch), limit, lib._handle, paths, pattern, cancelled)
    total, output = _U64(), C.c_void_p()
    try:
        try:
            status = dll.fauja_regex_project_v2(C.byref(request), C.byref(total), C.byref(output))
        except (OSError, C.ArgumentError, AttributeError):
            if failures:
                raise failures[0]
            return None
        if failures:
            raise failures[0]
        if status:
            return None
        if not output.value:
            return total.value, None
        try:
            rows = json.loads(C.string_at(output))
        except (ValueError, UnicodeError, RecursionError):
            return None
        if not isinstance(rows, list) or len(rows) != total.value or len(rows) > limit:
            return None
        return total.value, rows
    finally:
        if output.value:
            dll.fauja_regex_release(output)


def _decode(rows, batch, root, selection):
    if rows is None:
        raise _Rejected
    paths = {}
    wire = [key for key in NATIVE_BITS if key in selection.fields]
    previous = -1
    for row in rows:
        if selection.aggregate == "FICHIERS":
            row = [row]
        if not isinstance(row, list) or len(row) != len(wire):
            raise _Rejected
        values = {}
        for key, value in zip(wire, row):
            if key == "VALEUR":
                if not isinstance(value, str):
                    raise _Rejected
            elif type(value) is not int or value < int(key in ("LIGNE", "COLONNE")):
                raise _Rejected
            if key in ("SOURCE", "FICHIERS"):
                if value < previous or value >= len(batch) or (key == "FICHIERS" and value == previous):
                    raise _Rejected
                previous = value
                if value not in paths:
                    paths[value] = relative_name(batch[value], root)
                value = paths[value]
            values[key] = value
        yield (values["FICHIERS"] if selection.aggregate == "FICHIERS" else
               {key.lower(): values[key] for key in selection.fields})


def try_project(spec, files, root, kind, selection, check):
    if not _compatible(spec, kind, selection):
        return None
    pattern = spec[1].encode("ascii")
    mask = sum(NATIVE_BITS[key] for key in selection.fields)
    mode = selection.aggregate
    counter = mode is not None and mode != "FICHIERS"

    def batches():
        stream = iter(files())
        remaining = _UNLIMITED if selection.row_limit is None else min(
            _UNLIMITED, selection.row_limit + int(not selection.first))
        if not counter and selection.max_bytes is not None:
            # At least this many bytes per record, plus the separator. Request
            # exactly one extra record to prove truncation even on dense inputs.
            shortest = (b'""' if mode == "FICHIERS" else
                        compact({name.lower(): 0 for name in selection.fields}))
            remaining = min(remaining, max(0, selection.max_bytes - 1) // (len(shortest) + 1) + 1)
        batch_size = 1 if mode == "EXISTE" or selection.first else _BATCH
        while remaining:
            batch = list(islice(stream, batch_size))
            if not batch:
                return
            check()
            result = _scan(batch, pattern, mask, kind == "FOLDER", remaining, check)
            check()
            if result is None:
                raise _Rejected
            total, rows = result
            if counter:
                if rows is not None or (mode == "EXISTE" and total > 1):
                    raise _Rejected
                yield total
            else:
                for index, row in enumerate(_decode(rows, batch, root, selection)):
                    if index % 512 == 0:
                        check()
                    yield row
                remaining -= total
            batch_size = _BATCH
    try:
        if counter:
            value = any(batches()) if mode == "EXISTE" else sum(batches())
            return scalar(value, selection, "avx2")
        return collect(batches(), selection, "avx2")
    except _Rejected:
        return None
