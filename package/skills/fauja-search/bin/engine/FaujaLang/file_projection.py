# SPDX-License-Identifier: MPL-2.0
"""Only read file metadata needed by a filter or the selected return fields."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import mimetypes
from pathlib import Path
import struct

from .return_values import _field_name
from .search_contract import relative_name
from .types import DimensionsValue, SizeValue


def image_dimensions(path):
    try:
        from .media_metadata import image_dimensions as read
    except ModuleNotFoundError:
        return portable_dimensions(path)
    return read(path)


def portable_dimensions(path):
    """Read PNG, GIF or JPEG frame sizes in the standalone Python archive."""
    with path.open("rb") as stream:
        header = stream.read(24)
        if len(header) == 24 and header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
            return struct.unpack_from(">II", header, 16)
        if len(header) >= 10 and header[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack_from("<HH", header, 6)
        if header[:2] == b"\xff\xd8":
            stream.seek(2)
            # Only length-delimited metadata segments precede a JPEG frame.
            for _ in range(4096):
                if stream.read(1) != b"\xff":
                    break
                marker = stream.read(1)
                while marker == b"\xff" and stream.tell() < 1_048_576:
                    marker = stream.read(1)
                if not marker or marker in (b"\xd9", b"\xda", b"\xff"):
                    break
                length = int.from_bytes(stream.read(2), "big")
                if length < 2:
                    break
                if 0xc0 <= marker[0] <= 0xcf and marker[0] not in (0xc4, 0xc8, 0xcc):
                    frame = stream.read(5)
                    if len(frame) != 5 or length < 8:
                        break
                    height, width = struct.unpack_from(">HH", frame, 1)
                    return width, height
                stream.seek(length - 2, 1)
    raise ValueError("Dimensions indisponibles")


def _kind(path):
    mime = mimetypes.guess_type(path.name)[0] or ""
    if mime == "application/pdf" or path.suffix.casefold() == ".pdf":
        return "PDF"
    return {"image": "Image", "video": "Video", "audio": "Audio"}.get(
        mime.partition("/")[0], "Fichier")


def _row(path, root, fields):
    details = path.stat() if any(k in fields for k in ("DATE_CREATED", "DATE_MODIFIED", "SIZE")) else None
    dimensions = None
    geometry = any(k in fields for k in ("DIMENSIONS", "WIDTH", "HEIGHT"))
    kind = _kind(path) if geometry or "TYPE" in fields else None
    if geometry and kind == "Image":
        try:
            dimensions = DimensionsValue(*image_dimensions(path))
        except (ValueError, OSError):
            pass  # The property is unavailable, not a zero-size image.
    row = {}
    for key in fields:
        if key in ("SOURCE", "FILEPATH"):
            value = relative_name(path, root)
        elif key == "FILENAME":
            value = path.name
        elif key == "EXT":
            value = path.suffix or None
        elif key == "SIZE":
            value = SizeValue(details.st_size)
        elif key == "TYPE":
            value = kind
        elif key in ("DATE_CREATED", "DATE_MODIFIED"):
            timestamp = getattr(details, "st_birthtime", None) if key == "DATE_CREATED" else details.st_mtime
            value = (datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds")
                     if timestamp is not None else None)
        elif key == "DIMENSIONS":
            value = dimensions
        elif key in ("WIDTH", "HEIGHT"):
            value = getattr(dimensions, key.lower(), None)
        else:
            raise ValueError(f"Propriété non disponible : {key}")
        row[key.lower()] = value
    return row


def validate_selection(selection):
    selection = replace(selection, fields=tuple(_field_name(name) for name in selection.fields))
    selection.require("files")
    return selection


def project(plan, selection, check, *, result_root=None):
    from .data_search import ordered_files
    selection = validate_selection(selection)
    check()
    if not plan.root.is_dir():
        raise ValueError(f"Dossier de recherche inaccessible : {plan.root}")
    paths = plan.candidates(check, paths=ordered_files(plan.root, True, check))
    root = result_root if result_root is not None else plan.root
    return project_paths(paths, root, selection, check, unique=True)


def project_paths(paths, root, selection, check, *, unique=False):
    """Preserve provider order for SELECT, detector and Python-filter results."""
    from .data_search import reduce_rows
    selection = validate_selection(selection)

    def rows():
        seen = set()
        for item in paths:
            check()
            path = item if isinstance(item, Path) else Path(item)
            if not unique and selection.aggregate in ("FICHIERS", "NB_FICHIERS"):
                if path in seen:
                    continue
                seen.add(path)
            if selection.aggregate == "FICHIERS":
                yield relative_name(path, root)
            elif selection.aggregate:
                yield 1
            else:
                yield path

    render = None if selection.aggregate else lambda path: _row(path, root, selection.fields)
    return reduce_rows(rows(), selection, render=render)
