# SPDX-License-Identifier: MPL-2.0
"""Lit une commande littérale enregistrée dans un script indenté."""

import json
import re

from .command_words import CommandSyntaxError, lex_words, parse_words
from .core import FaujaError
from .intersoftware import _instruction_tree


OPERATION = "SOFTHUB.COMMAND"
LOCAL_OPERATION = "MODUX.COMMAND"
_JSON_SOURCE = "JSON:"
_UNSUPPORTED_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def format_script_source(source):
    quoted_value_spans_lines = False
    if len(source.splitlines()) != 1:
        tokens = [source[token.start:token.end] for token in lex_words(source, pipes=True)]
        quoted_value_spans_lines = any(len(token.splitlines()) != 1 for token in tokens)
        if not quoted_value_spans_lines:
            source = " ".join(tokens)
    if _UNSUPPORTED_CONTROLS.search(source):
        raise ValueError("La commande contient un caractère de contrôle incompatible avec un script.")
    if quoted_value_spans_lines:
        return f"{_JSON_SOURCE} {json.dumps(source)}"
    return source


def _read_source(value, line):
    value = value.strip()
    if not value.startswith(_JSON_SOURCE):
        return value
    try:
        source = json.loads(value.removeprefix(_JSON_SOURCE).strip())
    except ValueError as error:
        raise FaujaError(line, 1, ".SOURCE contient une chaîne JSON invalide") from error
    if not isinstance(source, str) or _UNSUPPORTED_CONTROLS.search(source):
        raise FaujaError(line, 1, ".SOURCE exige une chaîne JSON sans caractère de contrôle incompatible")
    return source.strip()


def script_commands(instructions, catalog):
    for instruction in _instruction_tree(instructions):
        verb = catalog.resolve_verb(instruction.verb)
        if verb is not None and (verb.based_on or verb.canonical) == OPERATION:
            yield instruction, verb


def prepare_script_commands(instructions, catalog, client, *, client_factory=None, cancel_event=None):
    steps = list(script_commands(instructions, catalog))
    if not steps:
        return None
    from fauja.script_commands import prepare_script_commands as prepare

    return prepare(steps, catalog, client, client_factory=client_factory, cancel_event=cancel_event)


def _literal_fields(catalog, verb, attributes):
    fields = {}
    for attribute in attributes:
        definition = catalog.resolve_attribute(verb, (), attribute.name)
        if definition is None:
            raise FaujaError(attribute.line, 1, f"attribut incompatible : {attribute.name}")
        if definition.canonical == "RETURN":
            continue
        field = definition.canonical
        if (field in fields or attribute.children or not isinstance(attribute.value, str)
                or (not attribute.quoted and attribute.value.startswith("%"))):
            raise FaujaError(attribute.line, 1, f".{attribute.name} exige une seule valeur littérale")
        fields[field] = attribute.value
    return fields


def read_script_command(catalog, verb, attributes, line):
    fields = _literal_fields(catalog, verb, attributes)
    source = _read_source(fields.get("SOURCE", ""), line)
    signature = fields.get("SIGNATURE", "").strip()
    if not source:
        raise FaujaError(line, 1, "SOFTHUB.COMMANDE exige .SOURCE")
    try:
        # Modux contexts are resolved only when the published catalogue is known.
        parse_words(source, allow_contexts=True, retain_word_values=True)
    except CommandSyntaxError as error:
        raise FaujaError(line, 1, f".SOURCE invalide · {error.message}") from error
    if not re.fullmatch(r"[0-9a-f]{64}", signature):
        raise FaujaError(line, 1, "SOFTHUB.COMMANDE exige .EMPREINTE, fournie par EXPORTER SCRIPT dans Modux")
    return source, signature


def prepare_local_script_command(catalog, verb, attributes, line):
    """Compile an exported local command without a broker or an execution."""
    from fauja.command_pipeline import compile_pipeline, qualify, spans
    from .commands import expand_word_contexts
    from .local_commands import compile_local_command

    fields = _literal_fields(catalog, verb, attributes)
    source = _read_source(fields.get("SOURCE", ""), line)
    if not source:
        raise FaujaError(line, 1, "MODUX.COMMANDE exige .SOURCE")
    folder = fields.get("FOLDER")
    if folder is not None and not folder.strip():
        raise FaujaError(line, 1, ".DOSSIER exige le dossier de travail de la commande")
    try:
        segments = list(spans(source))
        if len(segments) == 1:
            qualified, _ = qualify(source, catalog)
            instruction = compile_local_command(expand_word_contexts(qualified, catalog), catalog)
            stages = [(instruction, None)]
        else:
            stages, _ = compile_pipeline(source, catalog, segments)
    except ValueError as error:
        raise FaujaError(line, 1, f"Commande Modux locale invalide · {error}") from error
    return stages, folder
