# SPDX-License-Identifier: MPL-2.0
"""Inventaire statique des étapes potentielles, sans invocation métier."""

from pathlib import Path

from .catalog import Catalog
from .operations import MUTATIONS
from .script_command import LOCAL_OPERATION, prepare_local_script_command
from .script_files import inspect_script, _branches


def _declared_inputs(catalog, verb, attributes, parents=()):
    """Décrit le contrat et la présence des champs, jamais leurs valeurs.

    Les enfants sont détaillés seulement dans les groupes présents : une
    définition récursive ne doit pas déplier un arbre infini dans le plan.
    """
    if verb is None:
        return []
    supplied = {}
    for attribute in attributes:
        definition = catalog.resolve_attribute(verb, parents, attribute.name)
        if definition is not None:
            supplied.setdefault(definition.canonical, []).append(attribute)
    inputs = []
    for definition in catalog.attributes(verb, parents):
        path = (*parents, definition.canonical)
        occurrences = supplied.get(definition.canonical, ())
        inputs.append({'attribute': '.'.join(path), 'type': definition.value_type,
                       'required': definition.required, 'present': bool(occurrences)})
        for attribute in occurrences:
            if attribute.children:
                inputs.extend(_declared_inputs(catalog, verb, attribute.children, path))
    return inputs


def _declared_paths(catalog, verb, attributes, parents=()):
    """Ne révèle que les champs explicitement typés chemins dans le contrat."""
    paths = []
    if verb is None:
        return paths
    for attribute in attributes:
        definition = catalog.resolve_attribute(verb, parents, attribute.name)
        if definition is None:
            continue
        path = (*parents, definition.canonical)
        if definition.value_type in {'FILEPATH', 'FOLDERPATH', 'PATH'} and attribute.value is not None:
            dynamic = not attribute.quoted and attribute.value.startswith('%')
            paths.append({'attribute': '.'.join(path),
                          'value': None if dynamic else attribute.value,
                          'dynamic': dynamic, 'verified': False})
        paths.extend(_declared_paths(catalog, verb, attribute.children, path))
    return paths


def simulation_fields(catalog, verb, attributes):
    """Select only path arguments. Hidden presets take precedence at execution too."""
    operation = verb.based_on or verb.canonical
    values = {}
    if operation in MUTATIONS:
        for node in attributes:
            field = catalog.resolve_attribute(verb, (), node.name)
            if field and field.canonical in {"SOURCE", "DESTINATION", "FILEPATH"}:
                dynamic = not node.quoted and isinstance(node.value, str) and node.value.startswith("%")
                values[field.canonical] = None if dynamic else node.value
        for path, value in verb.presets:
            if path in {("SOURCE",), ("DESTINATION",), ("FILEPATH",)}:
                values[path[0]] = value
    return dict(verb=operation, file_arguments=values)


def plan_script(path: Path, catalog: Catalog | None = None, *,
                source_override: str | None = None, _simulation=False) -> dict:
    """Inspecte les dépendances ; les branches sont possibles, pas déjà choisies.

    Ce plan ne constitue ni une autorisation ni une simulation d'exécution.
    Les valeurs des paramètres ne sont pas exposées : elles peuvent être secrètes.
    """
    catalog = catalog or Catalog()
    units = {}
    inspection = inspect_script(path, catalog, source_override=source_override, _units=units)
    pending = [inspection.main]
    visited = set()
    steps = []
    while pending:
        current = pending.pop(0)
        if current in visited:
            continue
        visited.add(current)
        unit = units[current]
        instructions, origins = unit.instructions, unit.origins
        pending.extend(_branches(unit.source, origins, instructions))
        working_catalog = catalog.copy()
        from .semantic import _register_function_declarations, execute_set
        from .python_imports import prepare_import
        _register_function_declarations(working_catalog, instructions)
        for instruction in instructions:
            definition = working_catalog.resolve_verb(instruction.verb)
            step = {
                'verb': definition.canonical if definition else instruction.verb,
                'owner': (definition.provider_app or definition.app) if definition else None,
                'capability': definition.capability_id if definition else None,
                'permissions': list(definition.permissions) if definition else [],
                'declared_effects': list(definition.effects) if definition else [],
                'effects_complete': False,
                'inputs': _declared_inputs(working_catalog, definition, instruction.attributes),
                'output_type': definition.result_type if definition else 'ANY',
                'paths': _declared_paths(working_catalog, definition, instruction.attributes),
                'origin': str(origins[instruction.line - 1]),
                'expanded_line': instruction.line,
                'conditional': current != inspection.main,
                'resolved': definition is not None,
            }
            if _simulation and definition is not None:
                step.update(simulation_fields(working_catalog, definition, instruction.attributes))
            if definition is not None and (definition.based_on or definition.canonical) == LOCAL_OPERATION:
                stages, folder = prepare_local_script_command(
                    working_catalog, definition, instruction.attributes, instruction.line)
                commands = [working_catalog.resolve_verb(stage.verb) for stage, _ in stages]
                step['commands'] = [command.canonical for command in commands]
                step['declared_effects'] = list(dict.fromkeys(effect for command in commands
                                                              for effect in command.effects))
                step['permissions'] = list(dict.fromkeys(permission for command in commands
                                                         for permission in command.permissions))
                step['output_type'] = commands[-1].result_type
                # Only expose ordinary mutation targets to the explicit simulator.
                # A normal plan must keep the literal command and its arguments private.
                if _simulation and len(commands) == 1 and (commands[0].based_on or commands[0].canonical) in MUTATIONS:
                    base = Path(step["origin"]).parent
                    if folder is not None:
                        base = base / Path(folder).expanduser()
                    step.update(origin=str(base / "__command__.fja"),
                                **simulation_fields(working_catalog, commands[0], stages[0][0].attributes))
            steps.append(step)
            # Register declarations only; these helpers inspect syntax/AST and
            # never invoke the declared function or import the Python module.
            if definition is not None and definition.canonical == 'SET':
                execute_set(instruction, working_catalog)
            elif definition is not None and definition.canonical == 'IMPORT':
                prepare_import(instruction, working_catalog, current.parent)
    return {'main': str(inspection.main), 'files': list(map(str, inspection.files)),
            'steps': steps, 'authorization_checked': False,
            'scope': 'static_possible_steps', 'execution_order_guaranteed': False}


def format_plan(plan: dict) -> str:
    """Présentation lisible ; aucune valeur d'argument ou secret n'est rendu."""
    lines = ['Plan avant exécution',
             'Étapes possibles ; les branches seront choisies pendant l’exécution.',
             'Les permissions seront vérifiées par les logiciels au lancement.', '']
    for number, step in enumerate(plan['steps'], 1):
        label = f"{number}. {step['verb']} · {step['owner'] or 'propriétaire à résoudre'}"
        if step['conditional']:
            label += ' · branche conditionnelle'
        lines.append(label)
        if step.get('commands'):
            lines.append('   Commandes Modux · ' + ' → '.join(step['commands']))
        for entry in step['inputs']:
            type_label = 'non déclaré' if entry['type'] == 'ANY' else entry['type']
            requirement = 'obligatoire' if entry['required'] else 'facultative'
            presence = 'présente' if entry['present'] else 'absente'
            lines.append(f"   Entrée .{entry['attribute']} : {type_label} · {requirement} · {presence}")
        output_label = 'non déclarée' if step['output_type'] == 'ANY' else step['output_type']
        lines.append(f"   Sortie : {output_label}")
        for path in step['paths']:
            value = 'valeur connue pendant l’exécution' if path['dynamic'] else repr(path['value'])
            lines.append(f"   Chemin .{path['attribute']} : {value} (non vérifié)")
        if step['permissions']:
            lines.append('   Permissions déclarées : ' + ', '.join(step['permissions']))
        if step['declared_effects']:
            lines.append('   Effets déclarés : ' + ', '.join(step['declared_effects']))
        if not step['effects_complete']:
            lines.append('   Effets non exhaustivement déterminés par cette analyse.')
    lines.extend(['', 'Fichiers du script et dépendances :', *plan['files']])
    return '\n'.join(lines)
