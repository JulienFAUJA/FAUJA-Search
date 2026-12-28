# SPDX-License-Identifier: MPL-2.0
"""Comportements autonomes repris des anciens nœuds READ et CONCATENATE."""

from __future__ import annotations

import ast
from pathlib import Path


def read_text(values: dict[str, object], base_dir: Path | None = None) -> str:
    path = values.get("FILEPATH")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("READ exige .FILEPATH")
    encoding = values.get("ENCODING") or "utf-8"
    if not isinstance(encoding, str):
        raise ValueError(".ENCODING exige un nom d'encodage")
    target = Path(path)
    if base_dir is not None and not target.is_absolute():
        target = base_dir / target
    try:
        return target.read_text(encoding=encoding)
    except (OSError, UnicodeError, LookupError) as error:
        raise ValueError(f"fichier .FILEPATH inaccessible : {error}") from error


def concatenate_text(values: dict[str, object]) -> str:
    if "ORIENTATION" in values:
        raise ValueError(".ORIENTATION est réservé à l'assemblage d'images")
    kind = values.get("TYPE") or "TEXT"
    if kind != "TEXT":
        raise ValueError("CONCATENATE prend en charge .TYPE: TEXT uniquement")
    if "LIST" in values:
        if any(name in values for name in ("TEXT1", "TEXT2", "TEXT3")):
            raise ValueError(".LIST et .TEXT1/.TEXT2/.TEXT3 sont incompatibles")
        parts = values["LIST"]
        if isinstance(parts, str):
            try:
                parts = ast.literal_eval(parts)
            except (SyntaxError, ValueError) as error:
                raise ValueError(".LIST exige une liste de textes") from error
        if not isinstance(parts, list):
            raise ValueError(".LIST exige une liste de textes")
    else:
        if "TEXT1" not in values or "TEXT2" not in values:
            raise ValueError("CONCATENATE exige .TEXT1 et .TEXT2, ou .LIST")
        parts = [values[name] for name in ("TEXT1", "TEXT2", "TEXT3") if name in values]
    if len(parts) < 2 or any(not isinstance(part, str) for part in parts):
        raise ValueError("CONCATENATE exige au moins deux textes")
    separator = values.get("SEPARATEUR") or ""
    if not isinstance(separator, str):
        raise ValueError(".SEPARATEUR exige un texte")
    result = separator.join(parts)
    if values.get("GESTION_GUILLEMETS") == "ENGLOBER_RESULTAT_ENTRE":
        return f'"{result}"'
    return result
