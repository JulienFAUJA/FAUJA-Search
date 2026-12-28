# SPDX-License-Identifier: MPL-2.0
"""Archives ZIP et fichiers gzip utilisés par les verbes FAUJA."""

from __future__ import annotations

import csv
import gzip
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile


MAX_UNPACKED_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 10_000


def _path(raw: object, base_dir: Path | None) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("chemin .SOURCE ou .DESTINATION manquant")
    path = Path(raw)
    return base_dir / path if base_dir is not None and not path.is_absolute() else path


def _destination(raw: object, base_dir: Path | None) -> Path:
    target = _path(raw, base_dir)
    if target.exists() or target.is_symlink():
        raise ValueError(f"destination existe déjà : {target}")
    if not target.parent.is_dir():
        raise ValueError(f"dossier de destination inexistant : {target.parent}")
    return target


def zip_sources(raw: object) -> list:
    sources = raw
    if isinstance(raw, str) and raw.lstrip().startswith("["):
        stripped = raw.strip()
        if not stripped.endswith("]"):
            raise ValueError(".SOURCE exige un chemin ou une liste de chemins")
        try:
            sources = next(csv.reader([stripped[1:-1]], skipinitialspace=True, strict=True))
        except (csv.Error, StopIteration) as error:
            raise ValueError(".SOURCE exige un chemin ou une liste de chemins") from error
    if isinstance(sources, str):
        sources = [sources]
    if not isinstance(sources, list) or not sources:
        raise ValueError(".SOURCE exige un chemin ou une liste non vide de chemins")
    return sources


def _source_files(raw: object, base_dir: Path | None) -> list[tuple[Path, str]]:
    sources = zip_sources(raw)
    entries: list[tuple[Path, str]] = []
    names: set[str] = set()
    for raw_path in sources:
        path = _path(raw_path, base_dir)
        if path.is_symlink():
            raise ValueError(f"lien symbolique non pris en charge : {path}")
        if path.is_file():
            candidates = [(path, path.name)]
        elif path.is_dir():
            candidates = [(file, (Path(path.name) / file.relative_to(path)).as_posix())
                          for file in sorted(path.rglob("*")) if file.is_file()]
        else:
            raise ValueError(f"source introuvable : {path}")
        for file, archive_name in candidates:
            if file.is_symlink():
                raise ValueError(f"lien symbolique non pris en charge : {file}")
            key = archive_name.casefold()
            if key in names:
                raise ValueError(f"nom en double dans l'archive : {archive_name}")
            names.add(key)
            entries.append((file, archive_name))
    if not entries:
        raise ValueError(".SOURCE ne contient aucun fichier")
    if len(entries) > MAX_ARCHIVE_ENTRIES:
        raise ValueError("archive trop volumineuse : trop de fichiers")
    return entries


def create_zip(source: object, destination: object, base_dir: Path | None = None) -> str:
    entries = _source_files(source, base_dir)
    target = _destination(destination, base_dir)
    created = False
    try:
        with ZipFile(target, "x", compression=ZIP_DEFLATED) as archive:
            created = True
            for file, name in entries:
                archive.write(file, name)
    except (OSError, ValueError) as error:
        if created:
            target.unlink(missing_ok=True)
        raise ValueError(f"création ZIP impossible : {error}") from error
    return str(target)


def _safe_member(name: str, is_dir: bool) -> Path:
    if (not name or "\\" in name or name.startswith("/") or ":" in name
            or "\x00" in name or "//" in name):
        raise ValueError(f"chemin dangereux dans l'archive : {name}")
    parts = PurePosixPath(name.rstrip("/")).parts
    if not parts or any(part in {".", ".."} for part in parts):
        raise ValueError(f"chemin dangereux dans l'archive : {name}")
    if is_dir and name.endswith("//"):
        raise ValueError(f"chemin dangereux dans l'archive : {name}")
    return Path(*parts)


def extract_zip(source: object, destination: object, base_dir: Path | None = None) -> list[str]:
    archive_path = _path(source, base_dir)
    target = _destination(destination, base_dir)
    staging: Path | None = None
    try:
        with ZipFile(archive_path) as archive:
            members = archive.infolist()
            if len(members) > MAX_ARCHIVE_ENTRIES or sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
                raise ValueError("archive trop volumineuse")
            paths: list[tuple[object, Path]] = []
            seen: set[str] = set()
            for member in members:
                relative = _safe_member(member.filename, member.is_dir())
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(f"lien symbolique interdit dans l'archive : {member.filename}")
                key = str(relative).casefold()
                if key in seen:
                    raise ValueError(f"nom en double dans l'archive : {member.filename}")
                seen.add(key)
                paths.append((member, relative))
            staging = Path(tempfile.mkdtemp(prefix=".fauja-unzip-", dir=target.parent))
            extracted: list[Path] = []
            written = 0
            for member, relative in paths:
                output = staging / relative
                if member.is_dir():
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as original, output.open("xb") as result:
                    while chunk := original.read(1024 * 1024):
                        written += len(chunk)
                        if written > MAX_UNPACKED_BYTES:
                            raise ValueError("archive trop volumineuse")
                        result.write(chunk)
                extracted.append(relative)
        if target.exists() or target.is_symlink():
            raise ValueError(f"destination existe déjà : {target}")
        staging.rename(target)
        staging = None
        return [str(target / relative) for relative in extracted]
    except (OSError, BadZipFile, EOFError) as error:
        raise ValueError(f"extraction ZIP impossible : {error}") from error
    finally:
        if staging is not None:
            shutil.rmtree(staging)


def _copy_limited(source, target) -> None:
    written = 0
    while chunk := source.read(1024 * 1024):
        written += len(chunk)
        if written > MAX_UNPACKED_BYTES:
            raise ValueError("fichier décompressé trop volumineux")
        target.write(chunk)


def gzip_file(source: object, destination: object, base_dir: Path | None = None,
              *, decompress: bool = False) -> str:
    original = _path(source, base_dir)
    if not original.is_file():
        raise ValueError(f"source introuvable : {original}")
    target = _destination(destination, base_dir)
    created = False
    try:
        with original.open("rb") as input_file, target.open("xb") as output_file:
            created = True
            if decompress:
                with gzip.GzipFile(fileobj=input_file, mode="rb") as stream:
                    _copy_limited(stream, output_file)
            else:
                with gzip.GzipFile(fileobj=output_file, mode="wb", mtime=0) as stream:
                    shutil.copyfileobj(input_file, stream)
    except (OSError, EOFError, ValueError) as error:
        if created:
            target.unlink(missing_ok=True)
        raise ValueError(f"traitement gzip impossible : {error}") from error
    return str(target)
