# SPDX-License-Identifier: MPL-2.0
"""Explicit local word execution through the existing language interpreter.

Compilation is effect free. Strings stay literals; no script text is generated.
External calls and script declarations are deliberately outside this adapter.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path

from .catalog import Catalog, key
from .command_words import parse_words
from .commands import parse_command, _resolve_word_command, _word_value_matches
from .operations import SCRIPT_TOOLS, WIRE_TYPES
from .local_schemas import input_schema, result_field
from .core import VOICE_FILE_OPERATIONS, Attribute, Instruction, ExecutionCancelled, execute, voice_trial_count
from .local_network_results import ROWS as NETWORK_RESULTS, result_schema as network_result_schema


_LOCAL_OPERATIONS = {'fauja.local.' + name.lower(): name for name in WIRE_TYPES}
_SESSION_ONLY_ATTRIBUTES = {
    'CHATGPT': frozenset({'MODE'}),
    'SEARCH': frozenset({'CODE', 'NUDENET'}),
    'VIDEO': frozenset({'NUDENET'}),
    **dict.fromkeys(NETWORK_RESULTS, frozenset({'AFFICHER_DANS'})),
}


def _instruction(verb, rows, catalog):
    attributes, nodes, leaves = [], {}, set()
    for row in rows:
        path, value = tuple(row['path']), deepcopy(row['value'])
        if len(path) > 1 and verb.canonical in {"DEDUIRE", "EXPLIQUER"} and path[0] == "FAITS":
            if ("FAITS",) not in nodes:
                nodes[("FAITS",)] = Attribute("FAITS", None, 1)
                attributes.append(nodes[("FAITS",)])
            nodes[("FAITS",)].children.append(
                Attribute(".".join(path[1:]), value, 1, quoted=isinstance(value, str)))
            continue
        if len(path) == 3 and verb.canonical == "REGLE" and path[0] == "SI":
            from decimal import Decimal

            raw = ("VRAI" if value else "FAUX") if isinstance(value, bool) else str(value)
            if isinstance(value, float):
                raw = format(Decimal(raw), "f")
            condition = Attribute(path[1], None, 1)
            condition.children.append(Attribute(path[2], raw, 1, quoted=type(value) is str))
            node = Attribute("SI", None, 1)
            node.children.append(condition)
            attributes.append(node)
            continue
        if path[0] == 'RETURN':
            raise ValueError('RETURN est réservé aux scripts')
        if path in nodes or any(path[:i] in leaves for i in range(1, len(path))):
            raise ValueError('paramètre scalaire, contexte ou répétition ambiguë')
        children = attributes
        for index, name in enumerate(path):
            prefix = path[:index + 1]
            if prefix not in nodes:
                node = Attribute(name, None, 1)
                nodes[prefix] = node
                children.append(node)
            node = nodes[prefix]
            children = node.children
        node.value, node.quoted = value, type(value) is str
        if (verb.based_on or verb.canonical) == 'DISPLAY' and path == ('TEXT',) and not isinstance(value, str):
            raise ValueError('DISPLAY attend un texte littéral')
        leaves.add(path)
    operation = verb.based_on or verb.canonical
    if operation == 'CONCATENATE_WAV':
        from .wav_files import wav_destination, wav_source_paths

        wav_source_paths(nodes[('SOURCE',)].value)
        wav_destination(nodes[('DESTINATION',)].value)
    if operation == 'CONCATENATE' and ('LIST',) in nodes:
        if not isinstance(nodes[('LIST',)].value, list):
            raise ValueError('LIST attend une liste typée')
    # Legacy scripts accept bracket syntax in these fields. A word string is
    # already decoded and must never enter that legacy string decoder.
    if operation == 'ZIP' and ('SOURCE',) in nodes:
        node = nodes[('SOURCE',)]
        if isinstance(node.value, str):
            node.value = [node.value]
    if operation in {'SEARCH', 'IMAGE', 'VIDEO', 'DOCUMENT'}:
        for path in (('EXT',), ('FILE', 'EXT')):
            if path in nodes and type(nodes[path].value) is str:
                nodes[path].value = [nodes[path].value]
    if operation == 'SEARCH' and ('CODE',) in nodes:
        from .code_search import code_attributes, prepare_code_search

        node = nodes[('CODE',)]
        if node.children:
            raise ValueError('ouvrez le bloc CODE pour saisir les critères')
        node.children = code_attributes(node.value, catalog, verb)
        node.value = None
        prepare_code_search(attributes, catalog, verb)
    if operation in {'SEARCH', 'VIDEO'} and ('NUDENET',) in nodes:
        from .nudenet_search import options

        options(attributes, catalog, verb)
    if operation == 'REGEX':
        from .regex_search import prepare

        prepare(attributes, 1)
    if operation == 'LECTURE':
        from .voice_reading import prepare_reading

        prepare_reading({attribute.name: attribute.value for attribute in attributes})
    if operation in VOICE_FILE_OPERATIONS and ('ESSAIS',) in nodes:
        voice_trial_count(nodes[('ESSAIS',)].value)
    if operation in NETWORK_RESULTS:
        for attribute in attributes:
            if attribute.name == 'AFFICHER_DANS':
                raise ValueError('AFFICHER_DANS exige une surface de présentation disponible')
            if not isinstance(attribute.value, str):
                raise ValueError(f'{attribute.name} exige une valeur textuelle')
    return Instruction(verb.canonical, attributes, 1)


def _local_verb(catalog, name, app='fauja'):
    verb = catalog.resolve_verb(name, app)
    if verb is None or key(verb.app) != 'fauja' or not verb.executable:
        raise ValueError('action locale non prise en charge')
    operation = verb.based_on or verb.canonical
    if (operation not in WIRE_TYPES and operation not in SCRIPT_TOOLS
            and not (catalog.extensions and catalog.extensions.handles(operation))
            and operation not in catalog.personal_builtins and operation not in {"DEDUIRE", "EXPLIQUER", "REGLE"}):
        raise ValueError('action locale non prise en charge')
    return verb


@lru_cache(maxsize=1)
def _builtin_local_catalog():
    return Catalog()


def parse_local_command(source: str, catalog: Catalog | None = None):
    """Return the compiled instruction and the original parsed arguments."""
    catalog = catalog if catalog is not None else _builtin_local_catalog().copy()
    words = parse_words(source)
    verb = _local_verb(catalog, words.verb, words.app)
    parsed = _resolve_word_command(source, catalog, words)
    if verb.canonical in catalog.personal_builtins and any(
            row["value"] is None for row in parsed["attributes"]):
        raise ValueError("Les attributs d’un mot-clé Python exigent une valeur.")
    return _instruction(verb, parsed['attributes'], catalog), parsed


def compile_python_pipe(source, catalog):
    """Local pipe only. Keep arbitrary code out of the public word command adapter."""
    words = parse_words(source)
    verb = catalog.resolve_verb(words.verb, words.app)
    if verb is None or verb.app != "fauja" or verb.canonical != "PYTHON":
        raise ValueError("Filtre PYTHON attendu")
    return _instruction(verb, _resolve_word_command(source, catalog, words)["attributes"], catalog)


def compile_local_command(source: str, catalog: Catalog | None = None) -> Instruction:
    instruction, _ = parse_local_command(source, catalog)
    return instruction


def _run(instruction, catalog, *, base_dir=None, cancel_event=None, on_search_results=None, on_detection_progress=None,
         chatgpt_conversation=None, on_chatgpt_text=None, voice_inventory=False, search_return=None):
    if cancel_event is not None and cancel_event.is_set():
        raise ExecutionCancelled('exécution annulée')
    origin = None
    if base_dir is not None:
        base = Path(base_dir).expanduser().resolve()
        if not base.is_dir():
            raise ValueError('base_dir exige un dossier existant')
        origin = lambda line: base / '__command__.fja'
        verb = catalog.resolve_verb(instruction.verb)
        operation = verb.based_on or verb.canonical
        field = ('DESTINATION' if operation in {'SEARCH', 'IMAGE', 'VIDEO', 'DOCUMENT'}
                 else 'FILEPATH' if operation == 'DISPLAY' else None)
        if field:
            node = next((item for item in instruction.attributes if item.name == field), None)
            if (node is None and field == 'DESTINATION'
                    and not any(item.name == 'NUDENET' for item in instruction.attributes)):
                instruction.attributes.append(Attribute(field, str(base), 1, quoted=True))
            elif node is not None and isinstance(node.value, str):
                node.value = str(base / Path(node.value).expanduser())
    return execute('', catalog, _program=(instruction,), file_origin=origin,
                   search_return=search_return,
                   cancel_event=cancel_event, on_search_results=on_search_results,
                   on_detection_progress=on_detection_progress,
                   chatgpt_conversation=chatgpt_conversation, on_chatgpt_text=on_chatgpt_text,
                   _voice_inventory=voice_inventory)


def identifier_script(source, catalog):
    """Compile validated Modux words to a single IDENTIFIER script for the FAUJA worker."""
    parsed = parse_command(source, catalog)
    verb = catalog.resolve_verb(parsed["verb"], parsed["app"])
    if verb is None or verb.app != "fauja" or (verb.based_on or verb.canonical) != "IDENTIFIER":
        raise ValueError("Commande IDENTIFIER attendue.")
    instruction = _instruction(verb, parsed["attributes"], catalog)
    lines = [instruction.verb + ":"]

    def render(attributes, indent):
        for attribute in attributes:
            value = attribute.value
            if value is not None and not isinstance(value, (str, int)):
                raise ValueError("Valeur de comparaison invalide.")
            literal = "" if value is None else " " + json.dumps(str(value), ensure_ascii=False)
            lines.append(indent + "." + attribute.name + ":" + literal)
            render(attribute.children, indent + "    ")

    render(instruction.attributes, "    ")
    return "\n".join(lines)


def execute_local_command(source, catalog=None, **options):
    catalog = catalog if catalog is not None else _builtin_local_catalog().copy()
    return _run(compile_local_command(source, catalog), catalog, **options)


def execute_local_instruction(instruction, catalog, **options):
    return _run(deepcopy(instruction), catalog, **options)


def _json_copy(value):
    def check(item, depth=0):
        if depth > 32:
            raise ValueError('valeur JSON trop imbriquée')
        if isinstance(item, dict):
            if not all(isinstance(name, str) for name in item):
                raise ValueError('clés JSON textuelles attendues')
            for child in item.values():
                check(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                check(child, depth + 1)
        elif item is not None and not isinstance(item, (str, int, float, bool)):
            raise ValueError('valeur JSON attendue')
    check(value)
    try:
        return json.loads(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError('valeur JSON finie attendue') from error


def execute_local_capability(capability, parameters, *, cancel_event=None, on_search_results=None):
    if not isinstance(capability, str) or capability not in _LOCAL_OPERATIONS:
        raise ValueError('capacité locale inconnue')
    if not isinstance(parameters, dict):
        raise ValueError('paramètres nommés attendus')
    parameters = _json_copy(parameters)
    catalog = _builtin_local_catalog().copy()
    verb = _local_verb(catalog, capability.removeprefix('fauja.local.'))
    session_fields = _SESSION_ONLY_ATTRIBUTES.get(verb.canonical, ())
    rows = []

    def read(values, parent=()):
        seen = set()
        for name, value in values.items():
            attr = catalog.resolve_attribute(verb, parent, name)
            if attr is None or attr.canonical in seen or attr.canonical == 'RETURN':
                raise ValueError('paramètre inconnu, répété ou réservé')
            if not parent and attr.canonical in session_fields:
                raise ValueError(f'{attr.canonical} exige une session FAUJA ou Modux')
            seen.add(attr.canonical)
            path = parent + (attr.canonical,)
            if isinstance(value, dict) and catalog.attributes(verb, path):
                if value:
                    read(value, path)
                else:
                    rows.append({'path': path, 'value': None})
            else:
                extension_list = (verb.canonical in {'SEARCH', 'IMAGE', 'VIDEO', 'DOCUMENT'}
                                  and path in {('EXT',), ('FILE', 'EXT')} and isinstance(value, list))
                if not _word_value_matches(value, 'ARRAY[STRING]' if extension_list else attr.value_type):
                    raise ValueError('type de paramètre incompatible')
                choice = str(value).lower() if isinstance(value, bool) else str(value)
                if attr.choices and choice not in attr.choices:
                    raise ValueError('valeur de paramètre incompatible')
                rows.append({'path': path, 'value': value})
        for attr in catalog.attributes(verb, parent):
            required = attr.required or (not parent and verb.canonical in {'SEARCH', 'VIDEO'} and attr.canonical == 'FILE')
            if required and attr.canonical not in seen:
                raise ValueError('paramètre obligatoire manquant')
    read(parameters)
    result = _run(_instruction(verb, rows, catalog), catalog, cancel_event=cancel_event,
                  on_search_results=on_search_results)
    return {'result': result['results'][0]}


def local_capabilities():
    """Return detached descriptors generated from the built-in catalogue."""
    return {capability: local_capability_definition(capability) for capability in _LOCAL_OPERATIONS}


def local_operation_names():
    """Return canonical names without building capability schemas."""
    return tuple(WIRE_TYPES)


def local_capability_definition(capability):
    return deepcopy(_local_capability(_LOCAL_OPERATIONS[capability]))


@lru_cache(maxsize=None)
def _local_capability(name):
    catalog = _builtin_local_catalog()

    def fields(attributes, parent=(), operation=None):
        result = {}
        for attr in attributes:
            if attr.canonical == 'RETURN' or (not parent and attr.canonical in
                                             _SESSION_ONLY_ATTRIBUTES.get(operation, ())):
                continue
            field = {'type': attr.value_type.lower()}
            if operation in NETWORK_RESULTS:
                field = {'type': 'string'}
                if attr.choices:
                    field['enum'] = list(attr.choices)
            if operation == 'CONCATENATE_WAV' and attr.canonical == 'SOURCE':
                field['items'] = {'type': 'string'}
            if operation == 'CONCATENATE_WAV' and attr.canonical == 'DESTINATION':
                field['type'] = 'string'
            if operation == 'DISPLAY' and attr.canonical == 'TEXT' and not parent:
                field['type'] = 'string'
            if attr.children:
                field['properties'] = fields(attr.children, (*parent, attr.canonical), operation)
                field['required'] = [a.canonical.lower() for a in attr.children if a.required]
            if attr.choices and operation not in NETWORK_RESULTS:
                field['values'] = list(attr.choices)
            if attr.recursive:
                field['recursive'] = True
            if attr.repeatable:
                field['repeatable'] = True
            result[attr.canonical.lower()] = field
        return result

    output = WIRE_TYPES[name]
    verb = _local_verb(catalog, name)
    attributes = catalog.attributes(verb)
    schema = network_result_schema(name) if name in NETWORK_RESULTS else result_field(name, output)
    entry = {
        'app': 'fauja', 'description': verb.summary,
        'parameters': fields(attributes, operation=name),
        'required': [attr.canonical.lower() for attr in attributes
                     if attr.required or (name in {'SEARCH', 'VIDEO'} and attr.canonical == 'FILE')],
        'result': {'type': 'object', 'properties': {'result': schema},
                   'required': ['result'], 'additionalProperties': False},
        'permission': None, 'headless': True, 'long_running': True,
        'cancellable': True, 'contract_version': 1,
    }
    if any(field['type'] not in {'string', 'integer', 'number', 'boolean'} or 'values' in field
           for field in entry['parameters'].values()):
        entry['input_schema'] = input_schema(name, entry['parameters'], entry['required'])
    if verb.permissions:
        entry['permission'] = verb.permissions[0]
    if verb.effects:
        entry['effects'] = list(verb.effects)
    return entry
