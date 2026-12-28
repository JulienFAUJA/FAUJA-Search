# SPDX-License-Identifier: MPL-2.0
"""Résolution sémantique des scripts, sans effet ni dépendance d'interface."""

from __future__ import annotations

import re

from .choice_locales import resolve_choices
from .catalog import Catalog, FunctionParameter, UserFunction, VerbDef
from .types import result_type
from .core import (RETIRED_FILTER_VERBS, VOICE_FILE_OPERATIONS, Attribute, FaujaError, Instruction,
                   _valid_script_name, missing_voice_fields, parse, voice_trial_count)
from .network_catalog import SIGNATURES as NETWORK_SIGNATURES
from .operations import SCRIPT_TOOLS
from .return_values import FILE_SELECTION_OPERATIONS
from .predicates import compile_direct_conditions, compile_field_condition, compile_predicate
from .value_expressions import ExpressionSource, compile_value, criterion_type, is_expression


def _effective_fields(catalog, verb, item):
    fields = {definition.canonical: attr for attr in item.attributes
              if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
    for path, value in verb.presets:
        if len(path) == 1:
            fields[path[0]] = Attribute(path[0], value, item.line, quoted=True)
    return fields


def _attributes(catalog: Catalog, verb: VerbDef, items: list[Attribute],
                parent: tuple[str, ...] = (), field_kind: str = "file", *,
                instruction_line: int | None = None) -> list[dict[str, object]]:
    errors: list[dict[str, object]] = []
    seen: set[str] = set()
    if not parent:
        from .map_commands import geo_verb, options
        if geo := geo_verb(verb.canonical, ()):
            try:
                options(geo, [a for a in items if a.name not in {"RETOUR","RETURN","RETOURNER"}], script=True)
            except ValueError as exc:
                errors.append({"line": instruction_line or (items[0].line if items else 1),
                               "column": 1, "message": str(exc)})
    for item in items:
        target = verb
        if (verb.based_on or verb.canonical) == "SELECT" and "FIELDS" in parent and field_kind in {"image", "video"}:
            target = catalog.resolve_verb(field_kind.upper()) or verb
        definition = catalog.resolve_attribute(target, parent, item.name)
        if definition is None:
            if item.name in {"FILTER", "FILTRE"}:
                message = "FILTER remplacé par .WHERE et des blocs .TEST/.ALL/.ANY/.NOT"
            elif item.name in {"WHEN", "QUAND"} and (verb.based_on or verb.canonical) == "IF":
                message = "QUAND superflu : placez .CONDITION directement sous SI"
            else:
                from difflib import get_close_matches
                message = f"attribut incompatible : {item.name}"
                candidates = [name for attr in catalog.attributes(target, parent) for name in attr.names]
                close = get_close_matches(item.name, candidates, n=1, cutoff=.75)
                if close:
                    message += f" · vouliez-vous dire .{close[0]} ?"
            errors.append({"line": item.line, "column": item.column, "message": message})
            continue
        if definition.canonical in seen and not definition.repeatable:
            errors.append({"line": item.line, "column": item.column, "message": f"attribut répété : {item.name}"})
        seen.add(definition.canonical)
        if isinstance(item.value, ExpressionSource):
            kind = criterion_type(verb, (*parent, definition.canonical))
            if kind and (definition.canonical != "EXT" or verb.canonical == "RESEAU.FTP.LISTER"):
                try:
                    compile_value(item.value, kind)
                except ValueError as error:
                    errors.append({"line": item.line, "column": item.column, "message": str(error)})
        if (verb.origin == "user-builtin" and definition.canonical != "RETURN"
                and (item.value is None or item.children)):
            errors.append({"line": item.line, "column": 1,
                           "message": f".{item.name} exige une valeur"})
        # NudeNet validates each member (including script references) in options().
        if (definition.choices and definition.value_type != "NUDENET_CLASS"
                and item.value is not None and item.value not in definition.choices):
            errors.append({"line": item.line, "column": 1, "message": f"valeur incompatible : {item.value}"})
        if item.value is not None and item.children:
            errors.append({"line": item.line, "column": 1, "message": "valeur et sous-contexte incompatibles"})
        errors.extend(_attributes(catalog, verb, item.children,
                                  parent + (definition.canonical,), field_kind))
        if not parent and definition.canonical == "RETURN":
            from .return_values import return_options

            try:
                return_options(item, catalog, verb)
            except FaujaError as error:
                errors.append({"line": item.line, "column": 1,
                               "message": error.message})
    if instruction_line is not None and not errors and (verb.based_on or verb.canonical) in {"MICRO", "EXTRAIRE"}:
        from .media_steps import script_plan
        fields = {catalog.resolve_attribute(verb, (), a.name).canonical: a.value for a in items}
        if not any(str(value).startswith("%") for value in fields.values()):
            try:
                script_plan(verb.based_on or verb.canonical, fields)
            except ValueError as error:
                errors.append({"line": instruction_line, "column": 1, "message": str(error)})
    if instruction_line is not None and not errors and (verb.based_on or verb.canonical) in {"SEARCH", "VIDEO"}:
        from .code_search import prepare_code_search

        try:
            if "NUDENET" in seen:
                from .nudenet_search import options

                options(items, catalog, verb, allow_references=True)
            elif (verb.based_on or verb.canonical) == "SEARCH":
                prepare_code_search(items, catalog, verb)
        except ValueError as error:
            errors.append({"line": instruction_line, "column": 1, "message": str(error)})
    if instruction_line is not None and not errors and (verb.based_on or verb.canonical) == "RETURN":
        from .return_values import active_return_options

        try:
            active_return_options(items, catalog, verb, instruction_line)
        except FaujaError as error:
            errors.append({"line": error.line, "column": error.column, "message": error.message})
    if instruction_line is not None and not errors and verb.canonical in NETWORK_SIGNATURES:
        from .network_catalog import options

        try:
            options(catalog, verb, items, instruction_line)
        except FaujaError as error:
            errors.append({"line": error.line, "column": error.column, "message": error.message})
    if instruction_line is not None and not errors and (verb.based_on or verb.canonical) == "REGEX":
        from .regex_search import prepare

        try:
            prepare(items, instruction_line)
        except FaujaError as error:
            errors.append({"line": error.line, "column": error.column, "message": error.message})
    if (instruction_line is not None and not errors
            and (verb.based_on or verb.canonical) in {"SOFTHUB.COMMAND", "MODUX.COMMAND"}):
        from .script_command import prepare_local_script_command, read_script_command

        try:
            if (verb.based_on or verb.canonical) == "MODUX.COMMAND":
                prepare_local_script_command(catalog, verb, items, instruction_line)
            else:
                read_script_command(catalog, verb, items, instruction_line)
        except FaujaError as error:
            errors.append({"line": error.line, "column": error.column, "message": error.message})
    if (instruction_line is not None and not errors and (verb.based_on or verb.canonical) == "LECTURE"
            and not any(isinstance(item.value, str) and not item.quoted and item.value.startswith("%")
                        for item in items)):
        from .voice_reading import prepare_reading

        fields = {catalog.resolve_attribute(verb, (), item.name).canonical: item.value for item in items}
        fields.update({path[0]: value for path, value in verb.presets if len(path) == 1})
        try:
            prepare_reading(fields, script=True)
        except ValueError as error:
            errors.append({"line": instruction_line, "column": 1,
                           "message": getattr(error, "message", str(error))})
    if (instruction_line is not None and not errors
            and (verb.based_on or verb.canonical) in VOICE_FILE_OPERATIONS):
        fields = {catalog.resolve_attribute(verb, (), item.name).canonical: item.value for item in items}
        fields.update({path[0]: value for path, value in verb.presets if len(path) == 1})
        for field in missing_voice_fields(verb, catalog, fields):
            errors.append({"line": instruction_line, "column": 1,
                           "message": f".{field} exige une valeur texte."})
        if "ESSAIS" in fields and not (isinstance(fields["ESSAIS"], str) and fields["ESSAIS"].startswith("%")):
            try:
                voice_trial_count(fields["ESSAIS"], script=True)
            except ValueError as error:
                errors.append({"line": instruction_line, "column": 1, "message": str(error)})
    return errors


def _timer_errors(instructions, catalog):
    errors = []
    timer_starts: dict[str, int] = {}
    for instruction in instructions:
        timer_verb = catalog.resolve_verb(instruction.verb)
        if timer_verb is None:
            continue
        if timer_verb.canonical not in {"TIMER", "FIN_TIMER"}:
            continue
        name_attr = next((attr for attr in instruction.attributes
                          if (definition := catalog.resolve_attribute(timer_verb, (), attr.name)) is not None
                          and definition.canonical == "NAME"), None)
        raw_name = name_attr.value.strip() if name_attr and name_attr.value else ""
        is_reference = timer_verb.canonical == "FIN_TIMER"
        if is_reference and raw_name.startswith("%"):
            raw_name = raw_name[1:]
        name = raw_name.upper()
        if (not _valid_script_name(name) or name_attr is None or name_attr.quoted
                or (is_reference and not name_attr.value.strip().startswith("%"))):
            errors.append({"line": instruction.line, "column": 1,
                           "message": f"{timer_verb.canonical} exige .NOM: {'%NOM' if is_reference else 'NOM'}"})
            continue
        if timer_verb.canonical == "TIMER":
            if name in timer_starts:
                errors.append({"line": instruction.line, "column": 1,
                               "message": f"chronomètre déjà ouvert : {name}"})
            else:
                timer_starts[name] = instruction.line
        elif timer_verb.canonical == "FIN_TIMER":
            if name not in timer_starts:
                errors.append({"line": instruction.line, "column": 1,
                               "message": f"aucun TIMER ouvert pour {name}"})
            else:
                del timer_starts[name]
    errors.extend({"line": line, "column": 1,
                   "message": f"TIMER {name} doit être fermé par FIN_TIMER .NOM: %{name}"}
                  for name, line in timer_starts.items())
    return errors


def validate(source: str, catalog: Catalog | None = None, *, base_dir=None, module_base=None,
             session_variable_types: dict[str, str] | None = None, _instructions=None,
             rule_session=None) -> list[dict[str, object]]:
    """Signale les noms incompatibles ; les erreurs de grammaire restent des FaujaError."""
    if base_dir is None:
        base_dir = module_base
    catalog = catalog.copy() if catalog is not None else Catalog()
    errors: list[dict[str, object]] = []
    return_types = dict(session_variable_types or {})
    verb_subjects: dict[str, str] = {}
    instructions = parse(source) if _instructions is None else _instructions
    from .core import RULE_VERBS, RULE_QUERIES
    if any(item.verb in RULE_VERBS for item in instructions):
        from .rule_program import RuleProgram
        try:
            RuleProgram(instructions, session=rule_session)
        except FaujaError as error:
            errors.append({"line": error.line, "column": error.column, "message": error.message})
    _register_function_declarations(catalog, instructions)
    errors.extend(_timer_errors(instructions, catalog))

    for item in instructions:
        if item.verb in RULE_VERBS:
            if item.verb in RULE_QUERIES:
                from .rule_program import query_return
                try:
                    _, mode, name = query_return(item, catalog)
                    if name and mode in {"STORE", "RETURN_STORE"}:
                        return_types[name.upper()] = "ANY"
                except FaujaError as error:
                    errors.append({"line": error.line, "column": error.column, "message": error.message})
            continue
        if item.verb in RETIRED_FILTER_VERBS:
            errors.append({"line": item.line, "column": 1,
                           "message": "FILTER remplacé par .WHERE, SELECT ou IF"})
            continue
        verb = catalog.resolve_verb(item.verb)
        if verb is None:
            from difflib import get_close_matches
            names = [name for definition in catalog.verbs() for name in definition.names]
            close = get_close_matches(item.verb, names, n=1, cutoff=.75)
            hint = f" · vouliez-vous écrire {close[0]} ?" if close else ""
            errors.append({"line": item.line, "column": 1, "message": f"verbe inconnu : {item.verb}{hint}"})
            continue
        item = resolve_choices(catalog, verb, item)
        if verb.origin == "software":
            errors.append({"line": item.line, "column": 1,
                           "message": f"verbe réservé aux commandes, non aux scripts : {item.verb}"})
            continue
        if verb.canonical == "SET":
            set_errors = _validate_set(catalog, item)
            errors.extend(set_errors)
            if not set_errors:
                try:
                    execute_set(item, catalog)
                except ValueError as error:
                    errors.append({"line": item.line, "column": 1, "message": str(error)})
        elif verb.canonical == "IMPORT":
            from pathlib import Path
            from .python_imports import prepare_import
            try:
                prepare_import(item, catalog, Path(base_dir) if base_dir is not None else Path.cwd())
            except (ValueError, OSError) as error:
                errors.append({"line": item.line, "column": 1, "message": str(error)})
        else:
            operation = verb.based_on or verb.canonical
            if verb.origin == "user-function":
                definition = catalog.user_functions.get(verb.canonical)
                if definition is not None:
                    supplied = {attr.name.upper() for attr in item.attributes}
                    for parameter in definition.parameters:
                        if not parameter.has_default and parameter.name.upper() not in supplied:
                            errors.append({"line": item.line, "column": 1,
                                           "message": f"attribut requis manquant : .{parameter.name.upper()}"})
            if operation == "CONFIGURE":
                environment = next((attr.value for attr in item.attributes
                                    if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                    and definition.canonical == "ENVIRONMENT"), None)
                if not isinstance(environment, str) or not environment.strip():
                    errors.append({"line": item.line, "column": 1,
                                   "message": "CONFIGURER exige .ENVIRONNEMENT: dossier_du_venv"})
            if verb.origin in {"python-import", "user-builtin"}:
                present = {definition.canonical for attr in item.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
                for argument in catalog.attributes(verb):
                    if argument.required and argument.canonical not in present:
                        errors.append({"line": item.line, "column": 1,
                                       "message": f".{argument.canonical} obligatoire"})
            subject = {"IMAGE": "image", "PYTHON": "image", "VIDEO": "video"}.get(operation, "file")
            if operation == "SEARCH" and any(attr.name == "NUDENET" for attr in item.attributes):
                subject = "image"
            if operation == "SELECT":
                source = next((attr.value for attr in item.attributes
                               if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                               and definition.canonical == "SOURCE"), None)
                if isinstance(source, str):
                    reference = source.removeprefix("%").upper()
                    subject = return_types.get(reference, verb_subjects.get(reference, "file"))
            errors.extend(_attributes(catalog, verb, item.attributes, field_kind=subject,
                                      instruction_line=item.line))
            if operation == "IDENTIFIER":
                from .identifier import identifier_options
                try:
                    identifier_options(item.attributes, verb, catalog, allow_unresolved=True, line=item.line)
                except FaujaError as error:
                    errors.append({"line": error.line, "column": error.column, "message": error.message})
            if verb.origin == "software" or operation in SCRIPT_TOOLS or operation == "PYTHON":
                supplied = {definition.canonical: attr.value for attr in item.attributes
                            if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
                for required in (attribute for attribute in verb.attributes if attribute.required):
                    if supplied.get(required.canonical) is None:
                        errors.append({"line": item.line, "column": 1,
                                       "message": f".{required.canonical} obligatoire"})
            if operation in {"CREATE", "MODIFY"}:
                present = {definition.canonical: attr.value for attr in item.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
                action_node = next((attr for attr in item.attributes
                                    if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                    and definition.canonical == "ACTION"), None)
                nested_actions = [catalog.resolve_attribute(verb, ("ACTION",), child.name).canonical
                                  for child in action_node.children] if action_node and action_node.children else []
                for required in (("TYPE", "FILEPATH", "ACTION") if operation == "MODIFY"
                                 else ("TYPE", "FILEPATH")):
                    if (required == "ACTION" and nested_actions):
                        continue
                    if not isinstance(present.get(required), str) or not present[required].strip():
                        errors.append({"line": item.line, "column": 1,
                                       "message": f".{required} obligatoire"})
                if present.get("TYPE") == "TEXT" and operation == "MODIFY":
                    if present.get("ACTION") in {"SET", "APPEND", "REPLACE"} and "TEXT" not in present:
                        errors.append({"line": item.line, "column": 1,
                                       "message": ".TEXT obligatoire"})
                    if present.get("ACTION") == "REPLACE" and not present.get("FIND"):
                        errors.append({"line": item.line, "column": 1,
                                       "message": ".FIND obligatoire"})
                if operation == "CREATE" and present.get("TYPE") == "VIDEO":
                    errors.append({"line": item.line, "column": 1,
                                   "message": "CREATE prend en charge TEXT ou IMAGE"})
                if operation == "CREATE" and action_node is not None:
                    errors.append({"line": action_node.line, "column": 1,
                                   "message": "CREATE n'accepte pas .ACTION ; utilisez ensuite MODIFY"})
                if operation == "MODIFY" and present.get("TYPE") == "VIDEO":
                    if not present.get("SOURCE"):
                        errors.append({"line": item.line, "column": 1,
                                       "message": ".SOURCE obligatoire pour la vidéo"})
                    if (nested_actions or [present.get("ACTION")]) != ["EXTRACT_AUDIO"]:
                        errors.append({"line": item.line, "column": 1,
                                       "message": ".ACTION .EXTRACT_AUDIO attendu pour la vidéo"})
                if nested_actions:
                    allowed = {"TEXT": {"SET", "APPEND", "REPLACE"},
                               "IMAGE": {"BLUR", "RESIZE", "CONVERT", "GRAYSCALE", "EDGE",
                                         "ROTATE", "ANNOTATE", "LANDMARKS"},
                               "VIDEO": {"EXTRACT_AUDIO"}}.get(present.get("TYPE"), set())
                    for child, name in zip(action_node.children, nested_actions):
                        if name not in allowed:
                            errors.append({"line": child.line, "column": 1,
                                           "message": f".{name} incompatible avec {present.get('TYPE')}"})
                        if name in {"RESIZE", "CONVERT"} and not child.value:
                            errors.append({"line": child.line, "column": 1,
                                           "message": f".{name} exige une valeur"})
                        if name == "BLUR" and not any(
                                grandchild.value and
                                (option := catalog.resolve_attribute(verb, ("ACTION", name), grandchild.name))
                                and option.canonical == "RADIUS" for grandchild in child.children):
                            errors.append({"line": child.line, "column": 1,
                                           "message": ".BLUR exige .RADIUS"})
            if operation in {"LEN", "WRITE", "MOVE", "DELETE", "WAIT"}:
                from .basic_ops import duration_seconds, length_of

                present = _effective_fields(catalog, verb, item)
                for name in {
                    "LEN": ("VALUE",), "WRITE": ("FILEPATH", "TEXT"),
                    "MOVE": ("SOURCE", "DESTINATION"), "DELETE": ("FILEPATH",),
                    "WAIT": ("DURATION",),
                }[operation]:
                    attribute = present.get(name)
                    if attribute is None or attribute.value is None or (
                            name != "TEXT" and isinstance(attribute.value, str)
                            and not attribute.value.strip()):
                        errors.append({"line": attribute.line if attribute else item.line,
                                       "column": 1, "message": f".{name} obligatoire"})
                target = present.get("VALUE" if operation == "LEN" else "DURATION")
                if operation in {"LEN", "WAIT"} and target is not None and target.value is not None \
                        and not (isinstance(target.value, str) and target.value.startswith("%")):
                    try:
                        if operation == "LEN":
                            length_of(target.value, quoted=target.quoted)
                        else:
                            duration_seconds(target.value)
                    except ValueError as error:
                        errors.append({"line": target.line, "column": 1, "message": str(error)})
            if operation in {"SUM", "AVG", "MIN", "MAX"}:
                from .collection_ops import calculate

                raw_list = next((attr.value for attr in item.attributes
                                 if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                 and definition.canonical == "LIST"),
                                dict(verb.presets).get(("LIST",)))
                if raw_list is None:
                    errors.append({"line": item.line, "column": 1, "message": ".LIST obligatoire"})
                elif not (isinstance(raw_list, str) and raw_list.startswith("%")):
                    try:
                        calculate(operation, raw_list)
                    except ValueError as error:
                        errors.append({"line": item.line, "column": 1, "message": str(error)})
            if operation == "CONCATENATE_WAV":
                from .wav_files import wav_destination, wav_source_paths

                present = _effective_fields(catalog, verb, item)
                for name, check in (("SOURCE", wav_source_paths), ("DESTINATION", wav_destination)):
                    attr = present.get(name)
                    if attr is None:
                        errors.append({"line": item.line, "column": 1, "message": f".{name} obligatoire"})
                    elif attr.quoted or not str(attr.value).startswith("%"):
                        try:
                            check(attr.value)
                        except ValueError as error:
                            errors.append({"line": attr.line, "column": 1, "message": str(error)})
            if operation in {"ZIP", "UNZIP", "COMPRESS", "DECOMPRESS"}:
                present = {path[0]: value for path, value in verb.presets if len(path) == 1}
                present.update({definition.canonical: attr.value for attr in item.attributes
                                if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None})
                for name in ("SOURCE", "DESTINATION"):
                    if not isinstance(present.get(name), str) or not present[name].strip():
                        errors.append({"line": item.line, "column": 1, "message": f".{name} obligatoire"})
            if operation == "READ":
                field = _effective_fields(catalog, verb, item).get("FILEPATH")
                path = field.value if field else None
                if not isinstance(path, str) or not path.strip():
                    errors.append({"line": item.line, "column": 1,
                                   "message": "READ exige .FILEPATH"})
            if operation == "CONCATENATE":
                present = {definition.canonical for attr in item.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
                if "TYPE" in present:
                    kind = next((attr.value for attr in item.attributes
                                 if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                 and definition.canonical == "TYPE"), None)
                    if kind != "TEXT":
                        errors.append({"line": item.line, "column": 1,
                                       "message": "CONCATENATE prend en charge .TYPE: TEXT uniquement"})
                if not ("LIST" in present or {"TEXT1", "TEXT2"} <= present):
                    errors.append({"line": item.line, "column": 1,
                                   "message": "CONCATENATE exige .TEXT1 et .TEXT2, ou .LIST"})
                if "LIST" in present and present & {"TEXT1", "TEXT2", "TEXT3"}:
                    errors.append({"line": item.line, "column": 1,
                                   "message": ".LIST et .TEXT1/.TEXT2/.TEXT3 sont incompatibles"})
                if "ORIENTATION" in present:
                    errors.append({"line": item.line, "column": 1,
                                   "message": ".ORIENTATION est réservé à l'assemblage d'images"})
            if operation == "DISPLAY":
                inputs = {definition.canonical: attribute
                          for attribute in item.attributes
                          if (definition := catalog.resolve_attribute(verb, (), attribute.name))
                          is not None and definition.canonical in {"TEXT", "FILEPATH"}}
                if len(inputs) != 1:
                    errors.append({"line": item.line, "column": 1,
                                   "message": "DISPLAY exige un seul .TEXT ou un seul .FILEPATH"})
                elif "TEXT" in inputs and inputs["TEXT"].value is None:
                    errors.append({"line": inputs["TEXT"].line, "column": 1,
                                   "message": ".TEXT exige une valeur"})
                elif "FILEPATH" in inputs and (
                        not isinstance(inputs["FILEPATH"].value, str)
                        or not inputs["FILEPATH"].value.strip()):
                    errors.append({"line": inputs["FILEPATH"].line, "column": 1,
                                   "message": ".FILEPATH doit désigner un fichier texte"})
            for attribute in item.attributes:
                definition = catalog.resolve_attribute(verb, (), attribute.name)
                if definition is None or definition.canonical not in {"WHERE", "FILE", "EXT", "FILENAME", "FILEPATH"}:
                    continue
                try:
                    from .search import compile_file_expression

                    if (operation in {"IMAGE", "VIDEO", "DOCUMENT"}
                            and definition.canonical in {"EXT", "FILENAME", "FILEPATH"}
                            and is_expression(attribute.value, attribute.quoted)):
                        compile_file_expression(attribute, definition.canonical, subject)
                    if definition.canonical == "WHERE":
                        compile_predicate(attribute, subject)
                    elif definition.canonical == "FILE":
                        for child in attribute.children:
                            member = catalog.resolve_attribute(verb, ("FILE",), child.name)
                            if member is not None and member.canonical in {
                                    "TYPE", "NAME", "SIZE", "CREATED_AT", "DIMENSIONS", "DURATION"}:
                                compile_field_condition(child, subject)
                            elif (member is not None and member.canonical in {"EXT", "FILENAME", "FILEPATH"}
                                  and is_expression(child.value, child.quoted)):
                                compile_file_expression(child, member.canonical, subject)
                except ValueError as error:
                    errors.append({"line": getattr(error, "line", attribute.line), "column": 1,
                                   "message": getattr(error, "message", str(error))})
            if operation in {"SELECT", "IF"}:
                required = {"SELECT": {"SOURCE", "WHERE"}, "IF": {"THEN"}}[operation]
                present = {definition.canonical for attr in item.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None}
                for missing in sorted(required - present):
                    errors.append({"line": item.line, "column": 1,
                                   "message": f".{missing} obligatoire"})
            if operation in {"SELECT", "PYTHON"}:
                source_attr = next((attr for attr in item.attributes
                                    if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                    and definition.canonical == "SOURCE"), None)
                if source_attr is not None and (source_attr.quoted or not isinstance(source_attr.value, str)
                                                or re.fullmatch(r"%[^\W\d_]\w*", source_attr.value) is None):
                    errors.append({"line": source_attr.line, "column": 1,
                                   "message": ".SOURCE exige une référence %NOM"})
            if operation == "IF":
                conditions = [attr for attr in item.attributes
                              if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                              and definition.canonical in {"TEST", "ALL", "ANY", "NOT"}]
                try:
                    compile_direct_conditions(conditions, item.line, "value")
                except ValueError as error:
                    errors.append({"line": getattr(error, "line", item.line), "column": 1,
                                   "message": getattr(error, "message", str(error))})
                for attr in item.attributes:
                    definition = catalog.resolve_attribute(verb, (), attr.name)
                    if definition is not None and definition.canonical in {"THEN", "ELSE"}:
                        if (not isinstance(attr.value, str) or not attr.value.upper().startswith("SCRIPT.")
                                or not _valid_script_name(attr.value)):
                            errors.append({"line": attr.line, "column": 1,
                                           "message": "branche : référence SCRIPT.<chemin> attendue"})
            if (verb.based_on or verb.canonical) == "SOFTHUB.RUN":
                targets = [attr for attr in item.attributes
                           if catalog.resolve_attribute(verb, (), attr.name) is not None
                           and catalog.resolve_attribute(verb, (), attr.name).canonical == "TARGET"]
                if not targets or targets[0].value is None or not targets[0].value.strip():
                    errors.append({"line": item.line, "column": 1,
                                   "message": "SOFTHUB.LANCER exige .CIBLE: nom du logiciel"})
            if (verb.based_on or verb.canonical) == "SOFTHUB.LIST":
                objects = [attr for attr in item.attributes
                           if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                           and definition.canonical == "OBJECT"]
                if not objects or objects[0].value is None or not objects[0].value.strip():
                    errors.append({"line": item.line, "column": 1,
                                   "message": "SOFTHUB.LISTER exige .OBJET: catégorie"})
                elif objects[0].value.strip() != "ACTIONS":
                    for attr in item.attributes:
                        definition = catalog.resolve_attribute(verb, (), attr.name)
                        if definition is not None and definition.canonical in {"TARGET", "FILTER"}:
                            errors.append({"line": attr.line, "column": 1,
                                           "message": ".CIBLE et .FILTRE exigent .OBJET: ACTIONS"})
            if operation in FILE_SELECTION_OPERATIONS:
                from .return_values import ACTIVE_RESULT_MODE, return_options

                returned = next((attr for attr in item.attributes
                                 if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                 and definition.canonical == "RETURN"), None)
                try:
                    mode, name = return_options(returned, catalog, verb, item.line)
                except ValueError:
                    continue
                for spelling in (*verb.names, verb.canonical, operation, item.verb):
                    if mode == ACTIVE_RESULT_MODE:
                        verb_subjects.pop(spelling.upper(), None)
                    else:
                        verb_subjects[spelling.upper()] = subject
                if name and mode == ACTIVE_RESULT_MODE:
                    return_types.pop(name.upper(), None)
                elif name and mode in {"STORE", "RETURN_STORE"}:
                    return_types[name.upper()] = subject
    return errors


def _validate_set(catalog: Catalog, item: Instruction) -> list[dict[str, object]]:
    set_verb = catalog.resolve_verb("SET")
    set_type = (_set_value(catalog, item.attributes, "TYPE") or "").strip().upper()
    function_mode = set_type in {"FUNCTION", "FONCTION"}
    errors = _attributes(catalog, set_verb, [attr for attr in item.attributes
                                             if _set_name(catalog, attr) != "HIDDEN"
                                             and not (function_mode and _set_name(catalog, attr) == "PARAMETERS")
                                             and not (function_mode and _set_name(catalog, attr) == "BODY")
                                             and _set_name(catalog, attr) != "TYPE"])
    type_attr = next((attr for attr in item.attributes if _set_name(catalog, attr) == "TYPE"), None)
    if type_attr is not None and set_type not in {"ALIAS", "FUNCTION", "FONCTION"}:
        errors.append({"line": type_attr.line, "column": 1,
                       "message": f"type SET non pris en charge : {type_attr.value}"})
    for field in item.attributes:
        if _set_name(catalog, field) == "RETURN_TYPE":
            try:
                if not function_mode:
                    raise ValueError("RETURN_TYPE est réservé aux fonctions SET")
                result_type(field.value)
            except ValueError as error:
                errors.append({"line": field.line, "column": field.column, "message": str(error)})
    if function_mode:
        allowed_fields = {"TYPE", "NAME", "PARAMETERS", "BODY", "RETURN_TYPE"}
        for attribute in item.attributes:
            if _set_name(catalog, attribute) not in allowed_fields:
                errors.append({"line": attribute.line, "column": 1,
                               "message": f"attribut incompatible pour une fonction SET : {attribute.name}"})
        name = _set_value(catalog, item.attributes, "NAME")
        params_attr = next((attr for attr in item.attributes if _set_name(catalog, attr) == "PARAMETERS"), None)
        body_attr = next((attr for attr in item.attributes if _set_name(catalog, attr) == "BODY"), None)
        if not name:
            errors.append({"line": item.line, "column": 1, "message": "SET de type FONCTION exige .NOM"})
        elif not _valid_script_name(name):
            errors.append({"line": item.line, "column": 1, "message": f"nom de fonction invalide : {name}"})
        else:
            existing = catalog.resolve_verb(name)
            current = catalog.user_functions.get(name.upper())
            if existing is not None and (existing.origin != "user-function" or current is None
                                         or current.line != item.line):
                errors.append({"line": item.line, "column": 1,
                               "message": f"nom de verbe déjà utilisé : {name.upper()}"})
        if _set_value(catalog, item.attributes, "BASED_ON") is not None:
            errors.append({"line": item.line, "column": 1,
                           "message": "une fonction SET ne peut pas déclarer .BASED_ON"})
        if params_attr is None or params_attr.value is not None:
            errors.append({"line": params_attr.line if params_attr else item.line,
                           "column": 1, "message": "SET de type FONCTION exige le bloc .PARAMETRES"})
        else:
            seen_parameters: set[str] = set()
            allowed_types = {"ANY", "TEXT", "TEXTE", "NUMBER", "NOMBRE",
                             "BOOLEAN", "BOOLEEN", "LIST", "LISTE"}
            for parameter in params_attr.children:
                parameter_name = parameter.name.upper()
                if not parameter_name.isidentifier():
                    errors.append({"line": parameter.line, "column": 1,
                                   "message": f"nom de paramètre invalide : {parameter.name}"})
                if parameter_name in seen_parameters:
                    errors.append({"line": parameter.line, "column": 1,
                                   "message": f"paramètre répété : {parameter.name}"})
                seen_parameters.add(parameter_name)
                fields = {child.name.upper(): child for child in parameter.children}
                if len(fields) != len(parameter.children):
                    errors.append({"line": parameter.line, "column": 1,
                                   "message": f"attribut de paramètre répété : {parameter.name}"})
                for field in parameter.children:
                    if field.name.upper() not in {"TYPE", "DEFAULT", "DEFAUT"}:
                        errors.append({"line": field.line, "column": 1,
                                       "message": f"attribut de paramètre incompatible : {field.name}"})
                type_name = fields.get("TYPE").value.upper() if fields.get("TYPE") and fields["TYPE"].value else "ANY"
                if type_name not in allowed_types:
                    errors.append({"line": fields["TYPE"].line if fields.get("TYPE") else parameter.line,
                                   "column": 1, "message": f"type de paramètre inconnu : {type_name}"})
                default_node = fields.get("DEFAULT") or fields.get("DEFAUT")
                if default_node is not None and default_node.value is None:
                    errors.append({"line": default_node.line, "column": 1,
                                   "message": ".DEFAUT exige une valeur"})
                if parameter.value is not None:
                    errors.append({"line": parameter.line, "column": 1,
                                   "message": "un paramètre formel ne prend pas de valeur inline"})
        if body_attr is None or body_attr.value is not None or not body_attr.instructions:
            errors.append({"line": body_attr.line if body_attr else item.line,
                           "column": 1, "message": "SET de type FONCTION exige un .CORPS non vide"})
        else:
            for child in body_attr.instructions:
                verb = catalog.resolve_verb(child.verb)
                if verb is None or not verb.executable:
                    errors.append({"line": child.line, "column": 1,
                                   "message": f"verbe non implémenté dans le corps : {child.verb}"})
                    continue
                child = resolve_choices(catalog, verb, child)
                errors.extend(_attributes(catalog, verb, child.attributes, instruction_line=child.line))
        return errors
    based = _set_value(catalog, item.attributes, "BASED_ON")
    base = catalog.resolve_verb(based) if based else None
    if base is None:
        errors.append({"line": item.line, "column": 1, "message": "SET exige .BASED_ON valide"})
    for attr in item.attributes:
        if _set_name(catalog, attr) != "HIDDEN":
            continue
        if base is not None:
            errors.extend(_attributes(catalog, base, attr.children))
    if sum(_set_name(catalog, attr) == "HIDDEN"
           for attr in item.attributes) > 1:
        errors.append({"line": item.line, "column": 1, "message": "attribut .HIDDEN répété"})
    return errors


def _set_name(catalog: Catalog, item: Attribute) -> str | None:
    definition = catalog.resolve_attribute(catalog.resolve_verb("SET"), (), item.name)
    return definition.canonical if definition else None


def _set_value(catalog: Catalog, items: list[Attribute], canonical: str) -> str | None:
    return next((item.value for item in items if _set_name(catalog, item) == canonical), None)


def _register_function_declarations(catalog: Catalog, instructions: tuple[Instruction, ...]) -> None:
    """Pré-déclare les fonctions pour permettre les appels avant leur SET."""
    for item in instructions:
        verb = catalog.resolve_verb(item.verb)
        if verb is None or verb.canonical != "SET":
            continue
        item = resolve_choices(catalog, verb, item)
        kind = (_set_value(catalog, item.attributes, "TYPE") or "").strip().upper()
        if kind not in {"FUNCTION", "FONCTION"}:
            continue
        name = _set_value(catalog, item.attributes, "NAME")
        parameters_node = next((attr for attr in item.attributes
                               if _set_name(catalog, attr) == "PARAMETERS"), None)
        body_node = next((attr for attr in item.attributes
                          if _set_name(catalog, attr) == "BODY"), None)
        if not name or parameters_node is None or body_node is None:
            continue
        parameters = []
        for parameter in parameters_node.children:
            fields = {child.name.upper(): child for child in parameter.children}
            type_node = fields.get("TYPE")
            default_node = fields.get("DEFAULT") or fields.get("DEFAUT")
            parameters.append(FunctionParameter(
                parameter.name.upper(),
                (type_node.value if type_node and type_node.value else "ANY").upper(),
                default_node.value if default_node else None, default_node is not None))
        try:
            catalog.define_function(UserFunction(name, tuple(parameters),
                                                 tuple(body_node.instructions), item.line,
                                                 _set_value(catalog, item.attributes, "RETURN_TYPE") or "ANY"))
        except ValueError:
            # La validation SET signale ensuite les collisions et définitions invalides.
            pass


def _flatten_hidden(catalog: Catalog, base: VerbDef, items: list[Attribute],
                    parent: tuple[str, ...] = ()) -> dict[tuple[str, ...], str]:
    values: dict[tuple[str, ...], str] = {}
    for item in items:
        definition = catalog.resolve_attribute(base, parent, item.name)
        if definition is None:
            raise ValueError(f"attribut figé incompatible : {item.name}")
        path = parent + (definition.canonical,)
        if item.value is not None:
            values[path] = item.value
        values.update(_flatten_hidden(catalog, base, item.children, path))
    return values


def execute_set(item: Instruction, catalog: Catalog) -> str:
    item = resolve_choices(catalog, catalog.resolve_verb("SET"), item)
    errors = _validate_set(catalog, item)
    if errors:
        raise ValueError(errors[0]["message"])
    set_type = _set_value(catalog, item.attributes, "TYPE")
    if set_type and set_type.strip().upper() in {"FUNCTION", "FONCTION"}:
        name = _set_value(catalog, item.attributes, "NAME")
        params_attr = next(attr for attr in item.attributes if _set_name(catalog, attr) == "PARAMETERS")
        body_attr = next(attr for attr in item.attributes if _set_name(catalog, attr) == "BODY")
        parameters = []
        for parameter in params_attr.children:
            fields = {child.name.upper(): child for child in parameter.children}
            type_name = fields.get("TYPE").value if fields.get("TYPE") else "ANY"
            default_attr = fields.get("DEFAULT") or fields.get("DEFAUT")
            parameters.append(FunctionParameter(
                parameter.name.upper(), (type_name or "ANY").upper(),
                default_attr.value if default_attr else None, default_attr is not None))
        catalog.define_function(UserFunction(name, tuple(parameters), tuple(body_attr.instructions), item.line,
                                             _set_value(catalog, item.attributes, "RETURN_TYPE") or "ANY"))
        return name.upper()
    if set_type and set_type.strip().upper() != "ALIAS":
        raise ValueError(f"type SET non pris en charge : {set_type}")
    name = _set_value(catalog, item.attributes, "NAME")
    based_on = _set_value(catalog, item.attributes, "BASED_ON")
    if not name or not based_on:
        raise ValueError("SET exige .NAME et .BASED_ON")
    base = catalog.resolve_verb(based_on)
    hidden = next((attr for attr in item.attributes if _set_name(catalog, attr) == "HIDDEN"), None)
    presets = _flatten_hidden(catalog, base, hidden.children) if hidden else {}
    def names_of(field: str) -> tuple[str, ...]:
        value = _set_value(catalog, item.attributes, field)
        if not value:
            return ()
        return tuple(part.strip() for part in value.strip("[]").replace('"', "").split(",") if part.strip())
    fillable = names_of("FILLABLE") if any(_set_name(catalog, attr) == "FILLABLE"
                                        for attr in item.attributes) else None
    catalog.define_alias(name, based_on, aliases_fr=names_of("ALIASES_FR"),
                         aliases_en=names_of("ALIASES_EN"), hidden=presets,
                         fillable=fillable,
                         summary=_set_value(catalog, item.attributes, "SUMMARY") or "")
    return name.upper()
