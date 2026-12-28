# SPDX-License-Identifier: MPL-2.0
"""Portable SoftHUB schemas. Keep editor attributes and transport types separate."""


def _object(properties, required=()):
    return {'type': 'object', 'properties': properties, 'required': list(required),
            'additionalProperties': False}


def _union(*choices):
    return {'x-softhub-type': 'any', 'oneOf': list(choices)}


def _strings():
    return {'type': 'array', 'items': {'type': 'string'}, 'x-softhub-type': 'array[string]'}


def result_field(operation, output):
    text = {'type': 'string'}
    path = {'type': 'string', 'x-softhub-type': 'filepath'}
    if operation == 'REGEX':
        match = _object({
            'source': text, 'valeur': text, 'ligne': {'type': 'integer'},
            'position': {'type': 'integer'}, 'parametres': _strings(),
            'groupes': {'type': 'object', 'additionalProperties': {
                'anyOf': [text, {'type': 'null'}]}},
        }, ('source', 'valeur', 'ligne'))
        return _union({'type': 'array', 'items': match}, text)
    if operation in {'LECTURE', 'CONVERTIR_VOIX'}:
        return _union(_strings(), path if operation == 'CONVERTIR_VOIX' else text)
    if output == 'array[string]':
        return _strings()
    if output == 'filepath':
        return path
    return {'type': output}


def _leaf(operation, path, field):
    name = path[-1]
    kind = field['type']
    text = {'type': 'string'}
    number = {'type': 'number'}
    if 'values' in field:
        return {**text, 'enum': field['values']}
    if kind in {'path', 'filepath', 'folderpath'}:
        return {**text, 'minLength': 1, 'x-softhub-type': kind}
    if kind == 'array':
        if operation in {'SUM', 'AVG', 'MIN', 'MAX'}:
            return {'type': 'array', 'items': number, 'minItems': 0 if operation == 'SUM' else 1}
        if operation == 'CONCATENATE_WAV':
            return {**_strings(), 'minItems': 2}
        return _strings()
    if operation == 'LEN':
        return _union(text, {'type': 'array', 'items': _union(
            text, number, {'type': 'boolean'}, {'type': 'null'})})
    if operation == 'CONCATENATE' and name == 'list':
        return _strings()
    if (operation == 'ZIP' and name == 'source') or path in {('ext',), ('file', 'ext')}:
        return _union(text, {**_strings(), 'minItems': 1})
    if kind == 'taille':
        return number
    if kind in {'integer', 'number', 'boolean'}:
        return {'type': kind}
    if kind == 'any' and (path[0] == 'where' or name in {
            'width', 'height', 'angle', 'radius', 'exaggeration', 'cfg_weight'}):
        return _union(text, number)
    return text


def _field(operation, path, field):
    if 'properties' not in field:
        return _leaf(operation, path, field)
    properties = {key: _field(operation, path + (key,), child)
                  for key, child in field['properties'].items() if not child.get('recursive')}
    # Word plans carry a named object, not the repeated nodes of a script.
    if path == ('where',):
        for key, child in field['properties'].items():
            if child.get('recursive'):
                properties[key] = _object({'test': properties['test']}, ['test'])
    group = _object(properties, field['required'])
    if path in {('file',), ('where',), ('source',)} or path[-1] in {'fields', 'test', 'regex'}:
        return group
    scalar = _leaf(operation, path, field)
    return _union(group, *scalar.get('oneOf', [scalar]))


def input_schema(operation, fields, required):
    return _object({key: _field(operation, (key,), field) for key, field in fields.items()}, required)
