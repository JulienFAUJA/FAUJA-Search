# SPDX-License-Identifier: MPL-2.0
"""Execution policies for incoming scripts. Local user scripts retain their own profile."""
from .core import FaujaError, execute, parse
from .catalog import Catalog
from .operations import MOBILE_OPERATIONS


def reject_python(instruction, catalog):
    """Reject before loading a module, including declarations inside function bodies."""
    verb = catalog.resolve_verb(instruction.verb)
    if verb and (verb.based_on or verb.canonical) == "MICRO":
        raise FaujaError(instruction.line, 1, "Prise micro réservée aux commandes et scripts locaux")
    if verb and ((verb.based_on or verb.canonical) in {"IMPORT", "CONFIGURE", "PYTHON_CALL", "PYTHON"}
                 or (verb.based_on or verb.canonical) in catalog.personal_builtins):
        raise FaujaError(instruction.line, 1, "Python interdit pour un script externe")
    if verb and verb.canonical == "SET":
        from .semantic import _set_value
        base = _set_value(catalog, instruction.attributes, "BASED_ON")
        target = catalog.resolve_verb(base) if base else None
        if target and (target.based_on or target.canonical) == "MICRO":
            raise FaujaError(instruction.line, 1, "Prise micro réservée aux commandes et scripts locaux")
        if target and (target.based_on or target.canonical) in {"PYTHON", "MODUX.COMMAND"}:
            raise FaujaError(instruction.line, 1, "Python interdit pour un script externe")
    if verb and (verb.based_on or verb.canonical) == "MODUX.COMMAND":
        from .script_command import prepare_local_script_command
        stages, _ = prepare_local_script_command(catalog, verb, instruction.attributes, instruction.line)
        for stage, _ in stages:
            reject_python(stage, catalog)
    stack = list(instruction.attributes)
    while stack:
        field = stack.pop()
        stack.extend(field.children)
        for child in field.instructions:
            reject_python(child, catalog)


def execute_restricted(source, *, cancel_event=None):
    """Pure builtins only, in a fresh session. No imports, host catalog or IO."""
    from .semantic import validate
    from .imports import START

    if len(source) > 256_000 or any(line.startswith(START) for line in source.splitlines()):
        raise ValueError("Script trop long ou import interdit en mode restreint")
    catalog = Catalog()
    program = parse(source)
    for item in program:
        verb = catalog.resolve_verb(item.verb)
        if verb is None or verb.canonical not in MOBILE_OPERATIONS | {
                "SUM", "AVG", "MIN", "MAX", "LEN", "CONCATENATE"}:
            raise FaujaError(item.line, 1, f"{item.verb} indisponible en mode restreint")
        # No variable storage or reuse. Repeated concatenations could otherwise
        # amplify a tiny script into an arbitrarily large value.
        for attr in item.attributes:
            field = catalog.resolve_attribute(verb, (), attr.name)
            if (verb.canonical == "CONCATENATE" and field and field.canonical == "SEPARATEUR"
                    and len(attr.value or "") > 64):
                raise FaujaError(attr.line, attr.column, "Séparateur trop long en mode restreint")
            if ((field and field.canonical == "RETURN") or attr.children or attr.instructions
                    or (not attr.quoted and (attr.value or "").startswith("%"))):
                raise FaujaError(attr.line, attr.column, "Valeurs simples sans stockage attendues")
        if verb.canonical == "DISPLAY":
            for attr in item.attributes:
                field = catalog.resolve_attribute(verb, (), attr.name)
                if field is None or field.canonical != "TEXT":
                    raise FaujaError(attr.line, attr.column, "Affichage de texte uniquement")
    errors = validate(source, catalog, _instructions=program)
    if errors:
        first = errors[0]
        raise FaujaError(first["line"], first["column"], first["message"])
    return execute(source, catalog, _program=program, cancel_event=cancel_event)
