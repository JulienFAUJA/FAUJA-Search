# SPDX-License-Identifier: MPL-2.0
"""Shared voice library. Only Python's standard library is needed for portable packs."""

import os
import sys
from pathlib import Path

API_VERSION = 1


def vocals_directory():
    if home := os.environ.get("FAUJA_ROOT"):
        parent = Path(home).expanduser().resolve()
    elif getattr(sys, "frozen", False):
        parent = Path(sys.executable).resolve().parent
    else:
        parent = Path(__file__).resolve().parents[2]
        if not (parent / "pyproject.toml").exists() and not (parent / "packages.json").exists():
            parent = Path(sys.prefix)
            if parent.name == ".venv":
                parent = parent.parent
    return parent / "Assets" / "Audio" / "Vocals"


def profile_path(previous, child):
    """Keep custom/test profiles isolated and accept an explicit standalone root."""
    root = vocals_directory()
    marker = root / ".profile"
    if os.environ.get("FAUJA_ROOT") or getattr(sys, "frozen", False):
        return root / child
    if not marker.exists() and not Path(previous).exists():
        normal = Path.home() / "AppData" / "Local" / "FAUJA"
        if Path(previous).is_relative_to(normal):
            return root / child
    if marker.is_file() and str(Path(previous).resolve()) in marker.read_text(encoding="utf8").splitlines():
        return root / child
    return Path(previous)


def voice_folder(snippets):
    return profile_path(snippets / "cloned-voices", "cloned-voices")


def cache_folder(profile):
    return profile_path(profile / "modux-voice-cache", "Cache")


def settings_folder(directory):
    if directory == vocals_directory() / "cloned-voices":
        return vocals_directory()
    return directory.parent


def legacy_source(source):
    import json
    from hashlib import sha256

    if not isinstance(source, Path) or source.suffix != ".pt":
        return None
    data = source.parent / ".legacy.json"
    if data.is_file():
        record = json.loads(data.read_text(encoding="utf8")).get(source.name)
        if record and sha256(source.read_bytes()).hexdigest() == record[1]:
            return record[0], source.stat().st_size, record[2]
    return None


def voice_output_prefix(name, *, root=None):
    wav = (root or vocals_directory()) / "WAV"
    try:
        folder = next((path for path in wav.iterdir()
                       if path.name.casefold() == name.casefold() and path.is_dir()), wav / name)
    except OSError:
        folder = wav / name
    return str(folder) + os.sep
