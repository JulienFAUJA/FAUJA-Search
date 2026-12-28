# SPDX-License-Identifier: MPL-2.0
"""Vérification et transport de scripts FAUJA conservés dans des fichiers."""

from __future__ import annotations

import json
import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .catalog import Catalog
from .chatgpt import ChatGPTConversation
from .core import Instruction, NO_ACTIVE_RESULT, FaujaError, ScriptVariables, execute, parse
from .imports import (END, START, ImportError as ScriptImportError, _imported_source,
                      refresh_import_block)
from .semantic import validate
from .voice_execution import script_voice_scope
from .vocabulary import ATTRIBUTES, VERBS, spellings


_IF_NAMES = frozenset(spellings("IF", VERBS)[0])
_BRANCH_NAMES = frozenset(word for key in ("THEN", "ELSE") for word in spellings(key, ATTRIBUTES)[0])


class ScriptFileError(ValueError):
    """Un script ou l'une de ses dépendances ne peut pas être utilisé."""


@dataclass(frozen=True)
class _ScriptUnit:
    source: str
    origins: tuple[Path, ...]
    instructions: tuple[Instruction, ...]


@dataclass(frozen=True)
class ScriptInspection:
    main: Path
    files: tuple[Path, ...]

    @property
    def dependencies(self) -> tuple[Path, ...]:
        return tuple(path for path in self.files if path != self.main)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise ScriptFileError(f"script inaccessible : {path.name}") from error


def _imports(source: str, parent: Path) -> tuple[Path, ...]:
    found = []
    for number, line in enumerate(source.splitlines(), 1):
        if not line.startswith(START):
            continue
        try:
            reference = json.loads(line[len(START):])
            if not isinstance(reference, str) or not reference:
                raise ValueError("référence vide")
        except (ValueError, json.JSONDecodeError) as error:
            raise ScriptFileError(f"ligne {number} : référence d'import invalide") from error
        found.append((parent / reference).resolve())
    return tuple(found)


def _expand_with_origins(source: str, path: Path,
                         stack: frozenset[Path] = frozenset(), sources=None) -> tuple[str, tuple[Path, ...]]:
    lines = source.splitlines(keepends=True)
    output: list[str] = []
    origins: list[Path] = []
    index = 0
    while index < len(lines):
        line = lines[index].rstrip("\r\n")
        if not line.startswith(START):
            output.append(lines[index])
            origins.append(path)
            index += 1
            continue
        first_line = index + 1
        reference = json.loads(line[len(START):])
        child_path = (path.parent / reference).resolve()
        if child_path in stack or child_path == path:
            raise ScriptFileError(f"dépendance cyclique : {child_path}")
        child_source = sources[child_path] if sources is not None else _read(child_path)
        preview: list[str] = []
        index += 1
        while index < len(lines) and lines[index].rstrip("\r\n") != END:
            preview.append(lines[index].rstrip("\r\n"))
            index += 1
        if index == len(lines):
            raise ScriptFileError(f"{path.name}, ligne {first_line} : fin d'import absente")
        exposed = _imported_source(preview, child_source, first_line)
        expanded, child_origins = _expand_with_origins(exposed, child_path, stack | {path}, sources)
        output.append(expanded)
        origins.extend(child_origins)
        index += 1
    return "".join(output), tuple(origins)


def _resolve_branch(parent: Path, reference: str) -> Path:
    parts = reference.upper().split(".")
    if len(parts) < 2 or parts[0] != "SCRIPT" or not all(
            part.isidentifier() for part in parts[1:]):
        raise ScriptFileError("référence SCRIPT.<chemin> attendue")
    target = parent
    for component in (*parts[1:-1], parts[-1] + ".fja"):
        direct = target / component
        if direct.exists():
            target = direct
            continue
        try:
            matches = [child for child in target.iterdir()
                       if child.name.casefold() == component.casefold()]
        except OSError:
            matches = []
        if len(matches) > 1:
            raise ScriptFileError(f"référence ambiguë : {reference}")
        target = matches[0] if matches else direct
    return target.resolve()


def _branches(source: str, origins: tuple[Path, ...], instructions=None) -> tuple[Path, ...]:
    found = []
    for instruction in (parse(source) if instructions is None else instructions):
        if instruction.verb not in _IF_NAMES:
            continue
        for attribute in instruction.attributes:
            if attribute.name not in _BRANCH_NAMES:
                continue
            reference = attribute.value or ""
            try:
                found.append(_resolve_branch(origins[attribute.line - 1].parent, reference))
            except ScriptFileError as error:
                raise ScriptFileError(f"ligne {attribute.line} : {error}") from error
    return tuple(found)


def _check_source(source: str, path: Path, catalog: Catalog,
                  session_variable_types: dict[str, str] | None = None, *, allow_python=True, sources=None,
                  rule_session=None) -> _ScriptUnit:
    try:
        expanded, origins = _expand_with_origins(source, path, sources=sources)
        instructions = parse(expanded)
        for instruction in instructions:
            verb = catalog.resolve_verb(instruction.verb)
            if not allow_python:
                from .safety import reject_python
                reject_python(instruction, catalog)
            if verb is None or verb.canonical != "CONFIGURE":
                continue
            environment = next((attribute.value for attribute in instruction.attributes
                                if (definition := catalog.resolve_attribute(verb, (), attribute.name)) is not None
                                and definition.canonical == "ENVIRONMENT"), None)
            from .python_runtime import resolve_venv_interpreter
            try:
                resolve_venv_interpreter(environment, origins[instruction.line - 1].parent)
            except (OSError, ValueError) as error:
                raise ScriptFileError(f"{path.name}, ligne {instruction.line} : {error}") from error
        errors = validate(expanded, catalog, base_dir=path.parent,
                          session_variable_types=session_variable_types, _instructions=instructions,
                          rule_session=rule_session)
        if errors:
            first = errors[0]
            raise ScriptFileError(f"{path.name}, ligne {first['line']} : {first['message']}")
        working_catalog = catalog.copy()
        from .semantic import _register_function_declarations
        _register_function_declarations(working_catalog, instructions)
        for instruction in instructions:
            verb = working_catalog.resolve_verb(instruction.verb)
            if verb is None or not verb.executable:
                raise ScriptFileError(f"{path.name}, ligne {instruction.line} : "
                                      f"verbe {instruction.verb} non exécutable")
            present = {working_catalog.resolve_attribute(verb, (), attr.name).canonical: attr
                       for attr in instruction.attributes
                       if working_catalog.resolve_attribute(verb, (), attr.name) is not None}
            for attribute in working_catalog.attributes(verb):
                if attribute.required and attribute.canonical not in present:
                    raise ScriptFileError(f"{path.name}, ligne {instruction.line} : "
                                          f".{attribute.canonical} obligatoire")
                if attribute.required and attribute.canonical in present and \
                        present[attribute.canonical].value is None and \
                        not present[attribute.canonical].children and not attribute.children:
                    raise ScriptFileError(f"{path.name}, ligne {instruction.line} : "
                                          f".{attribute.canonical} exige une valeur")
            if verb.canonical == "SET":
                from .semantic import execute_set
                execute_set(instruction, working_catalog)
            elif verb.canonical == "IMPORT":
                try:
                    from .python_imports import prepare_import
                    prepare_import(instruction, working_catalog, path.parent)
                except (KeyError, TypeError, ValueError) as error:
                    raise ScriptFileError(f"{path.name}, ligne {instruction.line} : {error}") from error
        return _ScriptUnit(expanded, origins, instructions)
    except (FaujaError, ScriptImportError) as error:
        raise ScriptFileError(f"{path.name} : {error}") from error


def inspect_script(path: Path, catalog: Catalog | None = None, *,
                   source_override: str | None = None,
                   session_variable_types: dict[str, str] | None = None,
                   _units=None, allow_python=True, rule_session=None) -> ScriptInspection:
    """Valide toutes les branches et imports avant le moindre effet métier."""
    main = Path(path).resolve()
    catalog = catalog or Catalog()
    done: set[Path] = set()
    visiting: set[Path] = set()
    files: list[Path] = []
    sources = {}

    def visit(current: Path) -> None:
        if current in visiting:
            raise ScriptFileError(f"dépendance cyclique : {current}")
        if current in done:
            return
        source = source_override if current == main and source_override is not None else _read(current)
        sources[current] = source
        visiting.add(current)
        try:
            imports = _imports(source, current.parent)
            for child in imports:
                visit(child)
            unit = _check_source(source, current, catalog, session_variable_types if current == main else None,
                                 allow_python=allow_python, sources=sources,
                                 rule_session=rule_session if current == main else None)
            if _units is not None:
                _units[current] = unit
            for child in _branches(unit.source, unit.origins, unit.instructions):
                visit(child)
        finally:
            visiting.remove(current)
        done.add(current)
        files.append(current)

    visit(main)
    return ScriptInspection(main, tuple(files))


def _check_software_targets(main: Path, units: dict[Path, _ScriptUnit],
                            catalog: Catalog) -> None:
    targets: set[str] = set()
    visited: set[Path] = set()

    def collect(current: Path) -> None:
        if current in visited:
            return
        visited.add(current)
        unit = units[current]
        origins = unit.origins
        for instruction in unit.instructions:
            verb = catalog.resolve_verb(instruction.verb)
            if verb is not None and (verb.based_on or verb.canonical) == "SOFTHUB.RUN":
                for attribute in instruction.attributes:
                    definition = catalog.resolve_attribute(verb, (), attribute.name)
                    if definition is not None and definition.canonical == "TARGET" and attribute.value:
                        targets.add(attribute.value)
            if instruction.verb in _IF_NAMES:
                for attribute in instruction.attributes:
                    if attribute.name in _BRANCH_NAMES and attribute.value:
                        collect(_resolve_branch(origins[attribute.line - 1].parent,
                                                attribute.value))

    collect(main)
    if not targets:
        return
    try:
        from softhub_client import Client

        available = {entry["name"].casefold() for entry in Client().list_software()}
    except (ImportError, RuntimeError, KeyError, TypeError) as error:
        raise ScriptFileError(f"lanceur SoftHUB indisponible : {error}") from error
    missing = sorted(target for target in targets if target.casefold() not in available)
    if missing:
        raise ScriptFileError("logiciel requis indisponible : " + ", ".join(missing))


@script_voice_scope()
def run_script(path: Path, catalog: Catalog | None = None, *,
               source_override: str | None = None, executor=None,
               cancel_event=None, external_client=None, session_variables: ScriptVariables | None = None,
               active_result=NO_ACTIVE_RESULT, on_active_result=None, voice_commands=None,
               script_command_client_factory=None, on_chatgpt_text=None, on_face_selection=None,
               on_reference_progress=None, search_return=None,
               allow_python=True) -> dict[str, object]:
    """Exécute un fichier validé, les branches IF étant résolues à côté de lui."""
    main = Path(path).resolve()
    base_catalog = catalog or Catalog()
    default_executor = executor is None
    executor = executor or execute
    chatgpt_conversation = (session_variables.chatgpt_conversation if session_variables is not None
                           else ChatGPTConversation())

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            from .core import ExecutionCancelled
            raise ExecutionCancelled("Exécution annulée")

    check_cancelled()
    units = {}
    inspection = inspect_script(main, base_catalog, source_override=source_override, _units=units,
                                allow_python=allow_python,
                                rule_session=getattr(session_variables, "rule_session", None),
                                session_variable_types=session_variables.types if session_variables is not None else None)
    check_cancelled()
    _check_software_targets(main, units, base_catalog)
    check_cancelled()
    from . import intersoftware
    from .return_values import ACTIVE_RESULT_REQUIRED, active_return_instruction
    all_instructions = []
    for current in inspection.files:
        instructions = units[current].instructions
        if default_executor and active_result is NO_ACTIVE_RESULT and on_active_result is None:
            pending = active_return_instruction(instructions, base_catalog)
            if pending is not None:
                raise FaujaError(pending.line, 1, ACTIVE_RESULT_REQUIRED)
        all_instructions.extend(instructions)
    # A standalone IDENTIFIER has no earlier effects or branches to protect.
    # execute() checks it immediately before running it, with the same catalogue.
    single = base_catalog.resolve_verb(all_instructions[0].verb) if len(all_instructions) == 1 else None
    if not (default_executor and single and single.canonical == "IDENTIFIER"):
        intersoftware.preflight_external(all_instructions, base_catalog, external_client)
    from .script_command import prepare_script_commands

    commands = prepare_script_commands(all_instructions, base_catalog, external_client,
        client_factory=script_command_client_factory, cancel_event=cancel_event)
    from .landmark_consent import preflight_landmarks
    preflight_landmarks(all_instructions, base_catalog, external_client)
    check_cancelled()

    def run(current: Path, *, active_result=active_result, on_active_result=on_active_result) -> dict[str, object]:
        check_cancelled()
        if current not in units:
            raise ScriptFileError("Dépendance modifiée depuis la vérification")
        unit = units[current]
        source, origins = unit.source, unit.origins

        def branch(reference: str, line: int, *, active_result=active_result,
                   on_active_result=on_active_result) -> dict[str, object]:
            owner = origins[line - 1]
            return run(_resolve_branch(owner.parent, reference), active_result=active_result,
                       on_active_result=on_active_result)

        current_catalog = base_catalog if current == main else base_catalog.copy()
        origin_option = {"file_origin": lambda line: origins[line - 1]} if default_executor else {}
        if default_executor and cancel_event is not None:
            origin_option["cancel_event"] = cancel_event
        if default_executor:
            origin_option["_program"] = unit.instructions
            if search_return is not None and current == main:
                origin_option["search_return"] = search_return
            origin_option["external_client"] = external_client
            origin_option["chatgpt_conversation"] = chatgpt_conversation
            origin_option["on_chatgpt_text"] = on_chatgpt_text
            if on_reference_progress is not None:
                origin_option["on_reference_progress"] = on_reference_progress
            if on_face_selection is not None:
                origin_option["on_face_selection"] = on_face_selection
        if commands is not None:
            origin_option["_script_commands"] = commands
        if current == main and session_variables is not None:
            origin_option["session_variables"] = session_variables
        if active_result is not NO_ACTIVE_RESULT:
            origin_option["active_result"] = active_result
        if on_active_result is not None:
            origin_option["on_active_result"] = on_active_result
        if default_executor and voice_commands is not None:
            origin_option["voice_commands"] = voice_commands
        if any(item.verb in _IF_NAMES for item in unit.instructions):
            from .core import _ContextualSubscript
            return executor(source, catalog=current_catalog,
                            subscript_executor_with_line=_ContextualSubscript(branch), **origin_option)
        return executor(source, catalog=current_catalog, **origin_option)

    return run(main)


def export_script(path: Path, destination: Path, catalog: Catalog | None = None) -> Path:
    """Copie les fichiers liés et remplace les chemins d'import par des chemins relatifs."""
    report = inspect_script(path, catalog)
    root = report.main.parent
    external_roots = set()
    for source in report.files:
        for imported in _imports(_read(source), source.parent):
            if not imported.is_relative_to(root):
                external_roots.add(imported.parent)
    relative_paths: dict[Path, Path] = {}
    for source in report.files:
        if source.is_relative_to(root):
            relative = source.relative_to(root)
        else:
            owners = [candidate for candidate in external_roots if source.is_relative_to(candidate)]
            if not owners:
                raise ScriptFileError(f"dépendance externe sans import : {source}")
            owner = min(owners, key=lambda candidate: len(candidate.parts))
            digest = hashlib.sha256(str(owner).encode("utf-8")).hexdigest()[:8]
            relative = Path("_imports") / digest / source.relative_to(owner)
        relative_paths[source] = relative
    destination = Path(destination).resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ScriptFileError(f"dossier de partage non vide : {destination}")
    if len(set(relative_paths.values())) != len(relative_paths):
        raise ScriptFileError("deux scripts ont le même chemin dans l'export")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".fauja-export-", dir=destination.parent)).resolve()
    if staging.parent != destination.parent or not staging.name.startswith(".fauja-export-"):
        raise ScriptFileError("dossier temporaire d'export invalide")
    mapping = {source: staging / relative for source, relative in relative_paths.items()}
    try:
        for source, target in mapping.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            lines = _read(source).splitlines(keepends=True)
            output: list[str] = []
            index = 0
            while index < len(lines):
                line = lines[index].rstrip("\r\n")
                if not line.startswith(START):
                    output.append(lines[index])
                    index += 1
                    continue
                reference = json.loads(line[len(START):])
                imported = (source.parent / reference).resolve()
                relative = Path(os.path.relpath(mapping[imported], target.parent)).as_posix()
                block = [START + json.dumps(relative, ensure_ascii=False) + "\n"]
                index += 1
                while index < len(lines):
                    block.append(lines[index])
                    if lines[index].rstrip("\r\n") == END:
                        index += 1
                        break
                    index += 1
                try:
                    output.append(refresh_import_block("".join(block), target.parent))
                except ScriptImportError as error:
                    raise ScriptFileError(f"export de {source.name} : {error}") from error
            target.write_text("".join(output), encoding="utf-8")
        inspect_script(mapping[report.main], catalog)
        if destination.exists():
            destination.rmdir()
        staging.replace(destination)
    finally:
        if staging.exists() and staging.parent == destination.parent:
            shutil.rmtree(staging)
    return destination
