# SPDX-License-Identifier: MPL-2.0
"""Recherche de fichiers du builtin SEARCH, sans dépendance au projet historique."""

from __future__ import annotations

import ast
import mimetypes
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .command_words import lex_words, read_value
from .core import Attribute
from .predicates import Predicate, compile_field_condition, compile_predicate, evaluate
from .value_expressions import is_expression

if TYPE_CHECKING:
    from .nudenet_search import Options


def _extensions(raw: str | list[str] | None) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, list):
        if not all(isinstance(item, str) for item in raw):
            raise ValueError(".EXT attend une liste de chaînes")
        return tuple(item.lstrip(".").casefold() for item in raw)
    value = raw.strip()
    if value.startswith("["):
        try:
            parsed = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            tokens = lex_words(value)
            parsed, end = read_value(tokens, 0, value, extension_constants=True)
            if end != len(tokens):
                raise ValueError("liste .EXT invalide")
        if not isinstance(parsed, (list, tuple)) or not all(isinstance(item, str) for item in parsed):
            raise ValueError(".EXT attend une liste de chaînes")
        return tuple(item.lstrip(".").casefold() for item in parsed)
    return (value.lstrip(".").casefold(),)


def _file_paths(root: Path, check_cancelled=None):
    """Reuse directory entry metadata; never follow directory symlinks."""
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if check_cancelled is not None:
                        check_cancelled()
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(Path(entry.path))
                        elif entry.is_file():
                            yield Path(entry.path)
                    except OSError:
                        continue
        except OSError:
            continue


@dataclass(frozen=True)
class FileFilter:
    extensions: tuple[str, ...]
    filename: str | None
    filepath: str | None
    conditions: tuple[Predicate, ...]

    def accepts(self, path: Path) -> bool:
        if self.extensions and path.suffix.lstrip(".").casefold() not in self.extensions:
            return False
        if self.filename and self.filename not in path.stem:
            return False
        if self.filepath and str(path) != self.filepath:
            return False
        for condition in self.conditions:
            if not evaluate(condition, path, _known_file=True):
                return False
        return True


@dataclass(frozen=True)
class FileSearch:
    root: Path
    media: str
    filters: FileFilter
    detection: Options | None

    def candidates(self, check_cancelled, *, paths=None):
        if paths is None:
            paths = _file_paths(self.root, check_cancelled)
        for path in paths:
            if check_cancelled is not None:
                check_cancelled()
            if self.media:
                media_type = mimetypes.guess_type(path.name)[0] or ""
                if self.media == "IMAGE" and not media_type.startswith("image/"):
                    continue
                if self.media == "VIDEO" and not media_type.startswith("video/"):
                    continue
            if self.filters.accepts(path):
                yield path

    def media_inventory(self, check_cancelled, progress):
        """One filtered traversal. The detector must not see its own output copies."""
        from .nudenet_search import NudeSearch

        inventory = []
        cache = NudeSearch.cache_directory()
        for path in self.candidates(check_cancelled):
            if path.is_relative_to(cache):
                continue
            inventory.append(path)
            if len(inventory) % 128 == 0:
                progress((), len(inventory), None)
        progress((), 0, len(inventory))
        if check_cancelled is not None:
            check_cancelled()
        return inventory


def compile_search(attributes: list[Attribute], catalog, verb, *, base_dir: Path | None = None) -> FileSearch:
    """Resolve the same file criteria for a traversal and a refinement of its results."""
    values = {catalog.resolve_attribute(verb, (), item.name).canonical: item for item in attributes}
    file_spec = values.get("FILE")
    preset_file = any(path[0] == "FILE" for path, _ in verb.presets)
    operation = verb.based_on or verb.canonical
    detect = operation in {"SEARCH", "VIDEO"} and "NUDENET" in values
    legacy_media = operation in {"IMAGE", "VIDEO", "DOCUMENT"}
    root_criteria = {name: item for name, item in values.items()
                     if legacy_media and name in {"EXT", "FILEPATH", "FILENAME"}}
    if (file_spec is None and not preset_file and not root_criteria and not legacy_media and not detect
            and "WHERE" not in values) or \
            (file_spec is not None and file_spec.value is not None):
        raise ValueError(".FILE/.FICHIER doit contenir les critères de recherche")
    destination = values["DESTINATION"].value if "DESTINATION" in values else next(
        (value for path, value in verb.presets if path == ("DESTINATION",)), None)
    if destination is not None and not isinstance(destination, str):
        raise ValueError(".DESTINATION exige un chemin")
    subject = {"IMAGE": "image", "VIDEO": "video"}.get(operation, "file")
    predicate = compile_predicate(values["WHERE"], subject) if "WHERE" in values else None
    request = None
    if detect:
        from .nudenet_search import options

        request = options(attributes, catalog, verb)
    root = Path(request.folder if detect else destination or ".")
    if base_dir is not None:
        root = base_dir / root.expanduser()
    if detect:
        root = root.expanduser().absolute()
    criteria = dict(root_criteria)
    criteria.update({catalog.resolve_attribute(verb, ("FILE",), item.name).canonical: item
                     for item in (file_spec.children if file_spec else ())})
    for path, value in verb.presets:
        if len(path) == 2 and path[0] == "FILE":
            criteria[path[1]] = Attribute(path[1], value, 0)
    if detect and destination is None:
        criteria.pop("FILEPATH", None)  # Already used as the search folder.
    structured = [predicate] if predicate is not None else []
    for name in ("EXT", "FILENAME", "FILEPATH"):
        item = criteria.get(name)
        if item and is_expression(item.value, item.quoted):
            structured.append(compile_file_expression(item, name, subject))
            del criteria[name]
    extensions = _extensions(criteria["EXT"].value) if "EXT" in criteria else ()
    filename = criteria["FILENAME"].value if "FILENAME" in criteria else None
    filepath = criteria["FILEPATH"].value if "FILEPATH" in criteria else None
    for name in ("TYPE", "NAME", "SIZE", "CREATED_AT", "DIMENSIONS", "DURATION"):
        if name in criteria:
            item = criteria[name]
            structured.append(compile_field_condition(item, subject))
    filters = FileFilter(extensions, filename, filepath, tuple(structured))
    media = operation if legacy_media else "IMAGE" if detect else ""
    return FileSearch(root, media, filters, request)


def compile_file_expression(item, name, subject):
    # NOM_FICHIER historically selects substrings of the stem.
    if name == "FILENAME":
        item = Attribute(name, None, item.line, [Attribute("CONTAINS", item.value, item.line)])
    return compile_field_condition(item, subject)


def search_files(attributes: list[Attribute], catalog, verb, *, base_dir: Path | None = None, check_cancelled=None,
                 on_results=None, collect=True, batch_size=1024, on_detection_progress=None, selection=None):
    plan = compile_search(attributes, catalog, verb, base_dir=base_dir)
    if selection is not None:
        from .file_projection import project, project_paths, validate_selection
        if not plan.detection:
            return project(plan, selection, check_cancelled or (lambda: None))
        selection = validate_selection(selection)
        collect = True
        on_results = None
    if on_results is not None:
        on_results((), True)
    if not plan.root.is_dir():
        if plan.detection:
            raise ValueError(f".DESTINATION ne désigne pas un dossier accessible : {plan.root}")
        return []
    progress = on_detection_progress if plan.detection else None
    if progress is not None:
        paths = plan.media_inventory(check_cancelled, progress)
    else:
        paths = plan.candidates(check_cancelled)
    detector = None
    if plan.detection:
        from .nudenet_search import NudeSearch
        detector = NudeSearch(plan.detection)
    results: list[str] = []
    count = 0
    batch = []
    last_delivery = time.monotonic()
    for index, path in enumerate(paths, 1):
        if detector is not None:
            if check_cancelled is not None:
                check_cancelled()
            path = detector.match(path, check_cancelled)
            if progress is not None:
                progress((path,) if path is not None else (), index, len(paths))
            if path is None:
                continue
        count += 1
        if collect:
            results.append(str(path))
        if on_results is not None:
            batch.append(str(path))
            if count == 1 or len(batch) >= batch_size or time.monotonic() - last_delivery >= 0.1:
                on_results(tuple(batch), False)
                batch.clear()
                last_delivery = time.monotonic()
    if batch:
        on_results(tuple(batch), False)
    results = sorted(results, key=Path)
    if selection is not None:
        root = detector.output if plan.detection.blur and detector.output is not None else plan.root
        return project_paths(results, root, selection, check_cancelled or (lambda: None))
    return results


def search_instruction(source, catalog, console):
    """Parse exactly one local instruction with the selected existing grammar."""
    from .core import parse
    from .local_commands import compile_local_command
    if console:
        from fauja.command_pipeline import qualify
        from .commands import expand_word_contexts
        qualified, _ = qualify(source, catalog)
        instruction = compile_local_command(expand_word_contexts(qualified, catalog), catalog)
    else:
        items = parse(source)
        if len(items) != 1:
            raise ValueError("Une seule recherche attendue")
        instruction = items[0]
    return instruction


def stream_search(source, base_dir, on_batch, *, batch_size=1024, cancel_event=None, console=False):
    """Deliver unsorted filesystem hits without retaining a result list."""
    from .catalog import Catalog
    from .core import ExecutionCancelled
    from .semantic import _attributes
    if not isinstance(batch_size, int) or not 1 <= batch_size <= 4096:
        raise ValueError("Taille de lot entre 1 et 4096 attendue")
    catalog = Catalog()
    instruction = search_instruction(source, catalog, console)
    verb = catalog.resolve_verb(instruction.verb)
    if not verb or verb.canonical not in {"SEARCH", "IMAGE", "VIDEO", "DOCUMENT"}:
        raise ValueError("Recherche de fichiers attendue")
    errors = _attributes(catalog, verb, instruction.attributes, instruction_line=instruction.line)
    if errors:
        raise ValueError(errors[0]["message"])
    for field in instruction.attributes:
        if catalog.resolve_attribute(verb, (), field.name).canonical in {"CODE", "RETURN"}:
            raise ValueError("CODE et RETURN indisponibles en flux")
    count = 0

    def check():
        if cancel_event is not None and cancel_event.is_set():
            raise ExecutionCancelled("Recherche annulée")

    def deliver(paths, reset):
        nonlocal count
        if not reset:
            check()
            on_batch(paths)
            count += len(paths)
            check()

    check()
    search_files(instruction.attributes, catalog, verb, base_dir=Path(base_dir), on_results=deliver,
                 check_cancelled=check, collect=False, batch_size=batch_size)
    return count
