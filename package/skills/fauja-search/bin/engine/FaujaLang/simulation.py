# SPDX-License-Identifier: MPL-2.0
"""Conservative, read-only simulation of ordinary file mutations."""
from pathlib import Path
import stat

from .execution_plan import plan_script
from .file_ops import _path
from .operations import MOBILE_OPERATIONS, MUTATIONS


def _state(path, snapshot):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if snapshot is not None:
            snapshot.append((str(path), None))
        return "absent"
    mode = info.st_mode
    if snapshot is not None:
        snapshot.append((str(path), info.st_dev, info.st_ino, mode, info.st_size, info.st_mtime_ns))
    if stat.S_ISREG(mode):
        return "file"
    if stat.S_ISDIR(mode):
        return "directory"
    return "special"


def _paths(verb, fields, base):
    """Inputs precede the output. DELETE only has an input."""
    if verb in {"WRITE", "CREATE", "DELETE"}:
        raw = [fields.get("FILEPATH")]
    elif verb == "MODIFY":
        target = fields.get("FILEPATH")
        raw = [fields.get("SOURCE", target), target]
    else:
        source = fields.get("SOURCE")
        sources = [source]
        if verb == "ZIP":
            from .archive_ops import zip_sources
            sources = zip_sources(source)
        elif verb == "CONCATENATE_WAV":
            from .wav_files import wav_source_paths
            sources = wav_source_paths(source)
        raw = [*sources, fields.get("DESTINATION")]
    if not all(isinstance(value, str) and value.strip() for value in raw):
        raise OSError("Chemin dynamique ou incomplet")
    paths = [_path(value, base, "chemin") for value in raw]
    if verb == "CONCATENATE_WAV":
        paths = [base / Path(value).expanduser() for value in raw]
    if any(p.anchor.startswith(("\\\\", "//")) for p in paths):
        raise OSError("Chemin réseau non vérifié")
    if any(".." in p.parts or not p.is_absolute() for p in paths):
        raise OSError("Chemin indirect")
    return paths


def simulate_steps(steps, *, snapshot=None):
    virtual = {}
    rows = []
    uncertain = False
    stopped = False

    def state(path, *, parent=False):
        if path not in virtual:
            virtual[path] = _state(path, None if parent else snapshot)
        return virtual[path]

    for step in steps:
        verb = step["verb"]
        row = dict(verb=verb, owner=step.get("owner", "fauja"), status="unknown", changes=[],
                   effects=step.get("declared_effects", []), permissions=step.get("permissions", []))
        rows.append(row)
        if stopped:
            row["status"] = "skipped"
            continue
        try:
            if verb in MUTATIONS:
                base = Path(step["origin"]).parent
                paths = _paths(verb, step["file_arguments"], base)
                row["targets"] = list(dict.fromkeys(map(str, paths)))
            if step.get("conditional") or uncertain:
                row["reason"] = "Branche ou effet antérieur indéterminé"
                continue
            if verb in (MOBILE_OPERATIONS - {"DISPLAY"}) | {"SUM", "AVG", "MIN", "MAX", "LEN",
                                                           "CONCATENATE", "SET", "TIMER", "FIN_TIMER"}:
                row["status"] = "no_file_change"
                continue
            if verb not in MUTATIONS:
                raise OSError("Opération non simulée")
            if any(q.is_symlink() or getattr(q, "is_junction", lambda: False)()
                   for p in paths for q in reversed(p.parents)):
                raise OSError("Chemin indirect")
            before = [state(p) for p in paths]
            if "special" in before:
                raise OSError("Chemin spécial à vérifier")
            inputs = before if verb == "DELETE" else before[:-1]
            if "directory" in inputs and verb in {"MOVE", "ZIP"}:
                raise OSError("Dossier source à vérifier")
            if any(kind != "file" for kind in inputs):
                raise ValueError("Fichier ordinaire existant requis")
            inplace = verb == "MODIFY" and paths[0] == paths[-1]
            if verb != "DELETE" and not inplace:
                if before[-1] != "absent":
                    raise ValueError("Destination déjà occupée")
                if state(paths[-1].parent, parent=True) != "directory":
                    raise ValueError("Dossier de destination absent")
            if verb == "MOVE" and paths[0].anchor != paths[1].anchor:
                raise OSError("Volumes distincts")
        except (OSError, RuntimeError) as error:
            row["reason"] = str(error)
            uncertain = True
            continue
        except ValueError as error:
            row.update(status="blocked", reason=str(error))
            stopped = True
            continue
        changes = [(-1, "directory" if verb == "UNZIP" else "file")]
        if verb == "DELETE":
            changes = [(0, "absent")]
        elif verb == "MOVE":
            changes.insert(0, (0, "absent"))
        for index, new in changes:
            path = paths[index]
            virtual[path] = new
            row["changes"].append(dict(path=str(path), before=before[index], after=new))
        if verb == "UNZIP":
            # The extracted contents are deliberately not read.
            uncertain = True
        row["status"] = "would_change"
    return {"steps": rows, "execution_started": False, "authorization_checked": False,
            "scope": "regular_file_existence", "blocked": stopped}


def simulate_script(path, catalog=None, *, source_override=None):
    plan = plan_script(path, catalog, source_override=source_override, _simulation=True)
    return simulate_steps(plan["steps"])
