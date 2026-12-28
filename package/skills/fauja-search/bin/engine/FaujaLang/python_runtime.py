# SPDX-License-Identifier: MPL-2.0
"""Execution des fonctions importées dans le venv choisi par un script FAUJA."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from threading import Event, Thread
from time import monotonic


_WORKER = r'''
import contextlib, importlib.abc, importlib.machinery, importlib.util, json, sys
from pathlib import Path


class FreshLocalSource(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname):
        # Les imports éditables ne réutilisent jamais un pyc validé uniquement
        # par taille/date. Compiler les octets lus respecte aussi leur encodage.
        return self.source_to_code(self.get_data(self.path), self.path)


class LocalSources(importlib.abc.MetaPathFinder):
    def __init__(self, root):
        self.root = root

    def find_spec(self, fullname, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if (spec is not None and isinstance(spec.loader, importlib.machinery.SourceFileLoader)
                and spec.origin and Path(spec.origin).resolve().is_relative_to(self.root)):
            spec.loader = FreshLocalSource(fullname, spec.origin)
            return spec
        return None

def filter_images(function, paths):
    from PIL import Image
    kept = []
    for index, path in enumerate(paths):
        try:
            with Image.open(path) as image:
                decision = function(image)
                if type(decision) is not bool:
                    raise TypeError("le filtre doit renvoyer un booléen (True ou False)")
                if decision:
                    kept.append(index)
        except Exception as error:
            raise ValueError(f"{path} · {error}") from error
    return kept


request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
try:
    with contextlib.redirect_stdout(sys.stderr):
        if "source" in request:
            namespace = {"__name__": "__fauja_builtin__"}
            exec(compile(request["source"], "<builtin FAUJA>", "exec"), namespace)
            function = namespace[request["function"]]
        else:
            module_path = str(Path(request["module"]).resolve())
            if "images" in request:
                sys.path.insert(0, str(Path(module_path).parent))
            sys.meta_path.insert(0, LocalSources(Path(module_path).parent))
            loader = FreshLocalSource("fauja_external_import", module_path)
            spec = importlib.util.spec_from_file_location("fauja_external_import", module_path, loader=loader)
            if spec is None or spec.loader is None:
                raise ImportError("chargeur Python indisponible")
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            target = module
            if request.get("class"):
                target = getattr(target, request["class"])()
            function = getattr(target, request["function"])
        if "images" in request:
            result = filter_images(function, request["images"])
        else:
            result = function(**request["arguments"])
    payload = {"ok": True, "result": result}
    json.dumps(payload, ensure_ascii=False, allow_nan=False)
except BaseException as error:
    payload = {"ok": False, "error": f"{type(error).__name__}: {error}"}
sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"))
'''


def resolve_venv_interpreter(environment: str, base_dir: str | Path | None = None) -> tuple[Path, Path]:
    """Resolve a venv root to its interpreter; paths may be relative to the FAUJA file."""
    if not isinstance(environment, str) or not environment.strip():
        raise ValueError(".ENVIRONNEMENT doit désigner le dossier d'un venv Python")
    root = Path(environment).expanduser()
    if not root.is_absolute() and base_dir is not None:
        root = Path(base_dir) / root
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"venv introuvable : {root}")
    if not (root / "pyvenv.cfg").is_file():
        raise ValueError(f"ce dossier n'est pas un venv Python : {root}")
    executable = root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not executable.is_file():
        raise ValueError(f"interpréteur Python absent du venv : {executable}")
    return root, executable


def call_imported_function(executable: Path, module_path: Path, function_name: str,
                           class_name: str | None, arguments: dict[str, object],
                           cancel_event: Event | None = None) -> object:
    """Call a Python import out of process using a small JSON request/response."""
    request = {
        "module": str(module_path),
        "class": class_name,
        "function": function_name,
        "arguments": arguments,
    }
    return _run_request(executable, request, cancel_event)


def compile_builtin(interpreter: str, source: str) -> None:
    try:
        result = subprocess.run(
            [interpreter, "-I", "-S", "-c",
             "import sys; compile(sys.stdin.buffer.read().decode('utf-8'), '<builtin FAUJA>', 'exec')"],
            input=source.encode("utf-8"), capture_output=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"Impossible de vérifier cet interpréteur Python : {error}") from error
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "Compilation Python refusée.")


def _run_request(executable: Path, request: dict, cancel_event: Event | None, *, cwd=None,
                 timeout=300.0, max_output=16 * 1024 * 1024) -> object:
    from .core import ExecutionCancelled
    if cancel_event is not None and cancel_event.is_set():
        raise ExecutionCancelled("appel Python externe annulé")
    try:
        payload = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as error:
        raise ValueError(f"paramètres non transmissibles au venv Python : {error}") from error

    isolated = "source" in request or "images" in request
    process = subprocess.Popen(
        [str(executable), *(["-I"] if isolated else []), "-c", _WORKER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
        env={key: value for key, value in os.environ.items()
             if key.upper() not in {"SOFTHUB_APP_TOKEN", "SOFTHUB_WORKER"}},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if isolated else 0,
    )

    def stop_process() -> None:
        if process.poll() is not None:
            return
        try:
            from softhub_sdk.processes import stop_tree
            stop_tree(process)
        except Exception:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    # Read both pipes concurrently. A timeout on communicate() alone would
    # retain every previously received byte until the child finishes.
    overflow = Event()
    stdout, stderr = bytearray(), bytearray()

    def drain(stream, target):
        with stream:
            while chunk := stream.read1(65536):
                if len(target) + len(chunk) > max_output:
                    overflow.set()
                    return
                target.extend(chunk)

    def send():
        try:
            with process.stdin:
                process.stdin.write(payload)
        except (BrokenPipeError, OSError):
            pass  # The worker may have failed before consuming the request.

    threads = [Thread(target=drain, args=(process.stdout, stdout), daemon=True),
               Thread(target=drain, args=(process.stderr, stderr), daemon=True),
               Thread(target=send, daemon=True)]
    deadline = monotonic() + timeout
    try:
        for thread in threads:
            thread.start()
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise ExecutionCancelled("appel Python externe annulé")
            if overflow.is_set():
                raise RuntimeError("Limite de sortie du processus Python dépassée")
            if monotonic() >= deadline:
                raise RuntimeError("Le délai de l’appel Python est dépassé")
            if process.poll() is not None and not any(thread.is_alive() for thread in threads):
                if overflow.is_set():
                    raise RuntimeError("Limite de sortie du processus Python dépassée")
                break
            if process.poll() is None:
                try:
                    process.wait(timeout=.05)
                except subprocess.TimeoutExpired:
                    pass
            else:
                overflow.wait(.01)
    except BaseException:
        stop_process()
        raise
    finally:
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=.5)

    error_output = stderr.decode("utf-8", errors="replace").strip()
    if process.returncode != 0:
        detail = error_output or f"processus Python terminé avec le code {process.returncode}"
        raise RuntimeError(detail[-4000:])
    try:
        response = json.loads(stdout.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        detail = error_output or "réponse JSON illisible du processus Python"
        raise RuntimeError(detail[-4000:]) from error
    if not isinstance(response, dict) or response.get("ok") is not True:
        message = response.get("error") if isinstance(response, dict) else None
        detail = str(message or error_output or "échec de l'appel dans le venv Python")
        raise RuntimeError(detail[-4000:])
    return response.get("result")
