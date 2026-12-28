# SPDX-License-Identifier: MPL-2.0
"""Local console pipes with typed links and positioned completion."""

from FaujaLang.operations import PORTS, Port

from FaujaLang.command_words import CommandSyntaxError, lex_words, parse_words
from FaujaLang.commands import expand_word_contexts
from FaujaLang.local_commands import compile_local_command, compile_python_pipe, execute_local_instruction


def accepts(port, output):
    return bool(port and port.parameter and output in port.inputs)


def spans(source):
    start = 0
    depth = 0
    for token in lex_words(source, partial=True, pipes=True):
        if token.kind in ('[', '{'):
            depth += 1
        elif token.kind in (']', '}'):
            depth = max(0, depth - 1)
        elif token.kind == '|' and depth == 0:
            yield start, token.start
            start = token.end
    yield start, len(source)


def qualify(segment, catalog):
    words = lex_words(segment, partial=True)
    if words and words[0].kind == 'word' and words[0].value.casefold() in {
            app.casefold() for app in catalog.apps()}:
        return segment, 0
    return 'fauja ' + segment, 6


def port_for(catalog, verb):
    if verb is None or verb.app != 'fauja' or not verb.executable:
        return None
    port = PORTS.get(verb.based_on or verb.canonical)
    if port and port.parameter and catalog.resolve_attribute(verb, (), port.parameter) is None:
        return Port(port.output)
    return port


def provides_image_paths(stages, catalog):
    if not stages:
        return False
    instruction = stages[-1][0]
    verb = catalog.resolve_verb(instruction.verb)
    operation = verb.based_on or verb.canonical
    return operation in {"IMAGE", "PYTHON"} or (
        operation == "SEARCH" and not any(attr.name == "CODE" for attr in instruction.attributes))


def compile_pipeline(source, catalog, segments):
    stages = []
    previous = None
    for start, end in segments:
        segment = source[start:end]
        start += len(segment) - len(segment.lstrip())
        qualified, prefix = qualify(segment.strip(), catalog)
        try:
            qualified = expand_word_contexts(qualified, catalog)
            words = parse_words(qualified)
            verb = catalog.resolve_verb(words.verb, words.app)
            port = port_for(catalog, verb)
            if port is None:
                raise ValueError('Cette commande ne déclare pas de port compatible avec le pipe')
            if previous is not None:
                counting_phrases = (verb.canonical == 'LEN' and
                                    (previous.output == 'array[string]' or stages[-1][0].verb == 'LECTURE'))
                if not accepts(port, previous.output):
                    raise ValueError(f'Le pipe fournit {previous.output}, entrée compatible attendue')
                if any((field := catalog.resolve_attribute(verb, (), arg.path[0])) is not None
                       and field.canonical in {port.parameter, 'FILEPATH'} for arg in words.arguments):
                    raise ValueError(f'Le pipe fournit déjà le paramètre {port.parameter}')
                placeholder = '[]' if port.input == 'array[string]' or counting_phrases else '""'
                qualified += f' {port.parameter.lower()}={placeholder}'
            if verb.canonical == "PYTHON":
                if not provides_image_paths(stages, catalog):
                    raise ValueError("PYTHON attend une recherche d’images ou de fichiers")
                instruction = compile_python_pipe(qualified, catalog)
            else:
                instruction = compile_local_command(qualified, catalog)
            stages.append((instruction, port.parameter if previous else None))
            previous = port
        except CommandSyntaxError as error:
            raise CommandSyntaxError(error.message, source, start + max(0, error.start - prefix),
                                     min(end, start + max(0, error.end - prefix))) from error
        except ValueError as error:
            raise CommandSyntaxError(str(error), source, start, end) from error
    return stages, previous.output


def execute_pipeline(stages, catalog, *, on_chatgpt_text=None, on_search_results=None, **options):
    value = None
    counted_audio = False
    filtering = any(instruction.verb == "PYTHON" for instruction, _ in stages)
    from copy import deepcopy
    for index, (original, parameter) in enumerate(stages):
        instruction = deepcopy(original) if parameter is not None else original
        if parameter is not None:
            if parameter in {"SOURCE", "PHRASES"} or parameter == 'VALUE' and isinstance(value, list):
                if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                    raise ValueError('Le pipe attend une liste de chaînes de caractères.')
            elif parameter == "TEXT" and type(value) in (int, float) and (
                    accepts(port_for(catalog, catalog.resolve_verb(instruction.verb)), "number")):
                value = str(value)
            elif not isinstance(value, str):
                raise ValueError('Le pipe attend un résultat texte')
            node = next(attr for attr in instruction.attributes if attr.name == parameter)
            node.value = value
        inventory = (instruction.verb == 'LECTURE' and index + 1 < len(stages)
                     and stages[index + 1][0].verb == 'LEN')
        counted_audio |= inventory
        result = execute_local_instruction(instruction, catalog, voice_inventory=inventory,
                                           on_search_results=None if filtering else on_search_results,
                                           on_chatgpt_text=on_chatgpt_text if index == len(stages) - 1 else None,
                                           **options)
        value = result['results'][0]
    if filtering and instruction.verb == "PYTHON" and on_search_results is not None:
        on_search_results((), True)
        if value:
            on_search_results(tuple(value), False)
    if counted_audio:
        result['result_subjects'] = ['audio_count']
    return result
