# SPDX-License-Identifier: MPL-2.0
"""Prepare declarations, provider checks and timers for a single execution."""
from pathlib import Path

from .core import FaujaError
from .semantic import _attributes, _validate_set


def prepare_execution(instructions, catalog, file_origin, external_client, commands,
                      script_command_client_factory, cancel_event, function_depth):
    if function_depth == 0 and any(
            (set_verb := catalog.resolve_verb(item.verb)) is not None
            and set_verb.canonical == "SET"
            and any((definition := catalog.resolve_attribute(set_verb, (), attr.name)) is not None
                    and definition.canonical == "TYPE"
                    and (attr.value or "").strip().upper() in {"FUNCTION", "FONCTION"}
                    for attr in item.attributes)
            for item in instructions):
        # Les fonctions sont locales à ce script ; ne pas les laisser survivre
        # dans le catalogue fourni par l'appelant après son exécution.
        catalog = catalog.copy()
    # Les signatures Python sont inspectées avant le précontrôle des fonctions.
    # L'import réel reste exécuté à sa place dans le programme.
    for declaration in instructions:
        import_verb = catalog.resolve_verb(declaration.verb)
        if import_verb is None or import_verb.canonical != "IMPORT":
            continue
        base = file_origin(declaration.line).parent if file_origin is not None else Path.cwd()
        try:
            from .python_imports import prepare_import
            prepare_import(declaration, catalog, base)
        except (OSError, ValueError) as error:
            raise FaujaError(declaration.line, 1, f"import Python impossible : {error}") from error
    from .semantic import _register_function_declarations
    _register_function_declarations(catalog, instructions)
    from . import intersoftware
    intersoftware.preflight_external(instructions, catalog, external_client)
    if commands is None:
        from .script_command import prepare_script_commands

        commands = prepare_script_commands(instructions, catalog, external_client,
            client_factory=script_command_client_factory, cancel_event=cancel_event)
    from .landmark_consent import preflight_landmarks
    preflight_landmarks(instructions, catalog, external_client)
    for declaration in instructions:
        set_verb = catalog.resolve_verb(declaration.verb)
        if set_verb is not None and set_verb.canonical == "SET":
            type_attr = next((attr for attr in declaration.attributes
                              if (definition := catalog.resolve_attribute(set_verb, (), attr.name)) is not None
                              and definition.canonical == "TYPE"), None)
            if type_attr is not None and (type_attr.value or "").strip().upper() in {"FUNCTION", "FONCTION"}:
                errors = _validate_set(catalog, declaration)
                if errors:
                    first = errors[0]
                    raise FaujaError(int(first["line"]), int(first["column"]), str(first["message"]))
        candidate = set_verb
        if candidate is not None and candidate.origin == "user-function":
            errors = _attributes(catalog, candidate, declaration.attributes)
            definition = catalog.user_functions.get(candidate.canonical)
            supplied = {attr.name.upper() for attr in declaration.attributes}
            for parameter in definition.parameters if definition else ():
                if not parameter.has_default and parameter.name.upper() not in supplied:
                    errors.append({"line": declaration.line, "column": 1,
                                   "message": f"attribut requis manquant : .{parameter.name.upper()}"})
            if errors:
                first = errors[0]
                raise FaujaError(int(first["line"]), int(first["column"]), str(first["message"]))
    from .semantic import _timer_errors
    timer_errors = _timer_errors(instructions, catalog)
    if timer_errors:
        first = timer_errors[0]
        raise FaujaError(first["line"], first["column"], first["message"])
    return catalog, commands
