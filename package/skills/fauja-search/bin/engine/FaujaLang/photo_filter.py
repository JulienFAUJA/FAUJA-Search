# SPDX-License-Identifier: MPL-2.0
"""Optional CPU predicate for the standalone skill's existing IMAGE file plan."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing, contextmanager
import ctypes
from dataclasses import dataclass, replace
import hashlib
import mimetypes
import os
from pathlib import Path
import threading
import unicodedata

from .data_search import ordered_files
from .file_projection import project_paths, validate_selection
from .search_contract import relative_name

ASSETS = Path(__file__).resolve().parents[2] / "photos"
MAX_FILE = 64 * 1024 * 1024
FORMATS = frozenset(".jpg .jpeg .jpe .mpo .png .bmp .gif .tif .tiff".split())
RUNTIME_SHA = "45af47c6118f0f722cf333972d9d37cffc237d99118befe3df68701c244f9997"


@dataclass(frozen=True)
class Profile:
    name: str
    workers: int
    model: str
    sha256: str


PROFILES = {
    "rapide": Profile("rapide", 4, "person_ssd8s.tflite",
                      "8a1a8a829d6608802cda3aab07472f4eabde0ff01d25b3837ee95ba3a9ce7d53"),
    "precision": Profile("precision", 6, "person_det08.tflite",
                         "7d3989cca56392de5219b5b555bdd424fc7794f1300bd2151fb77c7f6adbb5ef"),
}


def configure(name, workers, selection):
    key = unicodedata.normalize("NFC", name.strip().casefold())
    key = {"précision": "precision", "fast": "rapide"}.get(key, key)
    if key not in PROFILES:
        raise ValueError("--people attend rapide ou precision")
    mode = PROFILES[key]
    if workers is not None:
        if type(workers) is not int or not 1 <= workers <= 8:
            raise ValueError("--people-workers attend un entier de 1 à 8")
        mode = replace(mode, workers=workers)
    return replace(mode, workers=1) if selection.first or selection.aggregate == "EXISTE" else mode


@contextmanager
def cli_diagnostics():
    """Keep the CLI's JSON diagnostic stream free of vendor startup messages."""
    saved = os.dup(2)
    try:
        with open(os.devnull, "wb") as silent:
            os.dup2(silent.fileno(), 2)
        yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)


def _verified(name, expected):
    path = ASSETS / name
    with path.open("rb") as stream:
        data = stream.read(8 * 1024 * 1024 + 1)
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError(f"Fichier photo incompatible ou altéré : {name}")
    return data


class Detectors:
    """One interpreter per active worker, backed by one immutable model buffer."""

    def __init__(self, mode):
        self.mode = mode
        self.weights = _verified(mode.model, mode.sha256)
        _verified("libLiteRt.dll", RUNTIME_SHA)
        try:
            # LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32
            self.lib = ctypes.CDLL(str(ASSETS / "people_cpu.dll"), winmode=0x900)
        except OSError as exc:
            raise RuntimeError("Module photo indisponible. Vérifier les DLL du paquet et le "
                               "redistribuable Microsoft Visual C++ x64.") from exc
        lib = self.lib
        ptr, size, number = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int
        lib.photo_abi.argtypes = []
        lib.photo_abi.restype = number
        if lib.photo_abi() != 1:
            raise RuntimeError("Version du module photo incompatible")
        lib.photo_open.argtypes = [ptr, size, number]
        lib.photo_open.restype = ptr
        lib.photo_match.argtypes = [ptr, ptr, size]
        lib.photo_match.restype = number
        lib.photo_close.argtypes = [ptr]
        lib.photo_close.restype = None
        self.local = threading.local()
        self.handles = []

    def match(self, path, folder):
        if path.suffix.casefold() not in FORMATS:
            return None
        try:
            if not path.resolve(strict=True).is_relative_to(folder):
                return None
            with path.open("rb") as stream:
                size = os.fstat(stream.fileno()).st_size
                if size < 8 or size > MAX_FILE:
                    return None
                data = stream.read(size + 1)
                if len(data) != size:
                    return None
        except OSError:
            return None
        if not hasattr(self.local, "handle"):
            handle = self.lib.photo_open(self.weights, len(self.weights), self.mode.name == "rapide")
            if not handle:
                raise RuntimeError("Initialisation du détecteur de personnes impossible")
            self.handles.append(handle)
            self.local.handle = handle
        result = self.lib.photo_match(self.local.handle, data, size)
        if result == -1:
            return None
        if result not in (0, 1):
            raise RuntimeError("Détection interrompue (ressources ou calcul)")
        return bool(result)

    def close(self):
        for handle in self.handles:
            self.lib.photo_close(handle)
        self.handles.clear()


def _results(paths, workers, match, check):
    """Bound queued work and preserve file order even on partial results."""
    if workers == 1:
        for path in paths:
            check()
            value = match(path)
            check()
            yield path, value
        return
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="photos")
    pending = deque()
    try:
        exhausted = False
        while True:
            while not exhausted and len(pending) < workers:
                check()
                path = next(paths, None)
                if path is None:
                    exhausted = True
                else:
                    pending.append((path, pool.submit(match, path)))
            if not pending:
                return
            path, job = pending.popleft()
            while True:
                check()
                try:
                    value = job.result(timeout=0.1)
                    break
                except TimeoutError:
                    if job.done():
                        value = job.result()
                        break
            check()
            yield path, value
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def project_people(plan, root, selection, check, mode):
    selection = validate_selection(selection)
    check()
    if not plan.root.is_dir() or plan.media != "IMAGE":
        raise ValueError("Un dossier IMAGE est requis pour --people")
    # Include MPO even on machines without a MIME registration. Reuse FAUJA's
    # file filters, order and projection, including the byte limit and lookahead.
    paths = (p for p in ordered_files(plan.root, True, check)
             if p.suffix.casefold() in FORMATS
             or (mimetypes.guess_type(p.name)[0] or "").startswith("image/"))
    candidates = replace(plan, media="").candidates(check, paths=paths)
    missed = []

    def hits(results):
        for path, match in results:
            if match:
                yield path
            elif match is None and len(missed) < 8:
                missed.append(relative_name(path, root))

    with closing(Detectors(mode)) as detectors:
        def detect(path):
            return detectors.match(path, plan.root)

        with closing(_results(candidates, mode.workers, detect, check)) as results:
            result = project_paths(hits(results), root, selection, check, unique=True)
    check()
    if missed:
        if selection.aggregate == "EXISTE" and result.value is True:
            pass  # One verified hit proves existence even after a broken file.
        elif selection.aggregate and selection.aggregate != "FICHIERS":
            raise ValueError("Résultat incertain, image illisible ou non prise en charge : " + missed[0])
        else:
            result = replace(result, truncated=True, total=None, skipped=tuple(missed))
    return replace(result, backend="litert-cpu/" + mode.name)
