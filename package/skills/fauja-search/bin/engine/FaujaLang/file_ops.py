# SPDX-License-Identifier: MPL-2.0
"""Effets sur fichiers des verbes FAUJA, sans dépendance d'interface."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable


def _path(value: object, base_dir: Path | None, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f".{label} exige un chemin")
    path = Path(value)
    return base_dir / path if base_dir is not None and not path.is_absolute() else path


def _new_target(value: object, base_dir: Path | None, label: str) -> Path:
    target = _path(value, base_dir, label)
    if target.exists() or target.is_symlink():
        raise ValueError(f"destination existe déjà : {target}")
    if not target.parent.is_dir():
        raise ValueError(f"dossier de destination inexistant : {target.parent}")
    return target


def write_text_file(path: object, text: object, base_dir: Path | None = None,
                    check_cancelled: Callable[[], object] | None = None) -> str:
    """Publie un nouveau fichier complet ; ne remplace jamais une cible."""
    if not isinstance(text, str):
        raise ValueError(".TEXT exige un texte")
    target = _new_target(path, base_dir, "FILEPATH")
    from softhub_sdk.artifacts import publish_staged_file

    try:
        publish_staged_file(target, lambda staged: staged.write_text(text, encoding="utf-8"),
                            check_cancelled=check_cancelled, overwrite=False)
    except FileExistsError as error:
        raise ValueError(f"destination existe déjà : {target}") from error
    except OSError as error:
        raise ValueError(f"écriture impossible : {error}") from error
    return str(target)


def move_path(source: object, destination: object, base_dir: Path | None = None) -> str:
    """Déplace dans le même volume, sans fusion ni remplacement volontaire."""
    original = _path(source, base_dir, "SOURCE")
    if original.is_symlink() or not (original.is_file() or original.is_dir()):
        raise ValueError(f"source introuvable ou lien symbolique : {original}")
    target = _new_target(destination, base_dir, "DESTINATION")
    try:
        os.rename(original, target)
    except FileExistsError as error:
        raise ValueError(f"destination existe déjà : {target}") from error
    except OSError as error:
        raise ValueError(f"déplacement impossible : {error}") from error
    return str(target)


def delete_file(path: object, base_dir: Path | None = None) -> str:
    """Supprime uniquement un fichier ordinaire, sans récursion ni lien."""
    target = _path(path, base_dir, "FILEPATH")
    if target.is_symlink() or not target.is_file():
        raise ValueError(f"DELETE exige un fichier ordinaire existant : {target}")
    try:
        target.unlink()
    except OSError as error:
        raise ValueError(f"suppression impossible : {error}") from error
    return str(target)
