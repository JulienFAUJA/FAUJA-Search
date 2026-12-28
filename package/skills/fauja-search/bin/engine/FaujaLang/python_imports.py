# SPDX-License-Identifier: MPL-2.0
"""Lecture AST des signatures Python exposées comme verbes FAUJA."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Parameter:
    name: str
    required: bool


@dataclass(frozen=True)
class CallableDefinition:
    alias: str
    target: str
    parameters: tuple[tuple[str, str, bool], ...]  # nom FAUJA, nom Python, obligatoire
    class_name: str | None = None


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef, *, bound: bool) -> tuple[Parameter, ...]:
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults_start = len(positional) - len(arguments.defaults)
    result: list[Parameter] = []
    for index, argument in enumerate(positional):
        if bound and index == 0:
            continue
        result.append(Parameter(argument.arg, index < defaults_start))
    for argument, default in zip(arguments.kwonlyargs, arguments.kw_defaults):
        result.append(Parameter(argument.arg, default is None))
    return tuple(result)


def _module_ast(path: Path) -> ast.Module:
    try:
        source = path.read_text(encoding="utf-8-sig")
        return ast.parse(source, filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as error:
        raise ValueError(f"module Python illisible : {path.name} ({error})") from error


def _function(node: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    return next((child for child in ast.iter_child_nodes(node)
                 if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and child.name == name), None)


def inspect_function(path: Path, name: str) -> tuple[Parameter, ...]:
    function = _function(_module_ast(path), name)
    if function is None:
        raise ValueError(f"fonction Python introuvable dans l’AST : {name}")
    return _parameters(function, bound=False)


def inspect_class(path: Path, class_name: str) -> dict[str, tuple[Parameter, ...]]:
    module = _module_ast(path)
    class_node = next((node for node in module.body
                       if isinstance(node, ast.ClassDef) and node.name == class_name), None)
    if class_node is None:
        raise ValueError(f"classe Python introuvable dans l’AST : {class_name}")
    methods: dict[str, tuple[Parameter, ...]] = {}
    for node in class_node.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_") or node.name == "__init__":
            continue
        decorators = {item.id for item in node.decorator_list if isinstance(item, ast.Name)}
        bound = not ({"staticmethod", "classmethod"} & decorators)
        methods[node.name] = _parameters(node, bound=bound)
    return methods


def _parameter_aliases(parameters: tuple[Parameter, ...], mapping: list[tuple[str, str]] | None):
    provided = mapping or []
    by_python = {python_name: fauja_name for fauja_name, python_name in provided}
    if len(by_python) != len(provided):
        raise ValueError("un paramètre Python est renommé plusieurs fois")
    known = {parameter.name for parameter in parameters}
    unknown = set(by_python) - known
    if unknown:
        raise ValueError("paramètre Python inconnu : " + ", ".join(sorted(unknown)))
    aliases: set[str] = set()
    result = []
    for parameter in parameters:
        alias = by_python.get(parameter.name, parameter.name.upper())
        if not alias.isidentifier():
            raise ValueError(f"nom d’attribut FAUJA invalide : {alias}")
        if alias.casefold() in aliases:
            raise ValueError(f"nom d’attribut FAUJA en double : {alias}")
        aliases.add(alias.casefold())
        result.append((alias.upper(), parameter.name, parameter.required))
    return tuple(result)


def _value(catalog, verb, instruction, name: str):
    for item in instruction.attributes:
        definition = catalog.resolve_attribute(verb, (), item.name)
        if definition is not None and definition.canonical == name:
            return item
    return None


def _parameter_mapping(catalog, verb, parent) -> list[tuple[str, str]]:
    candidates = getattr(parent, "children", getattr(parent, "attributes", ()))
    parameters_node = next((child for child in candidates
                            if (definition := catalog.resolve_attribute(verb, (), child.name)) is not None
                            and definition.canonical == "PARAMETERS"), None)
    if parameters_node is None:
        return []
    if parameters_node.value is not None:
        raise ValueError(".PARAMETERS attend un sous-contexte")
    result = []
    for item in parameters_node.children:
        alias = item.name.strip()
        python_name = item.value
        if item.children or not isinstance(python_name, str) or not python_name.isidentifier():
            raise ValueError("chaque attribut de .PARAMETERS doit mapper un nom FAUJA vers un paramètre Python")
        result.append((alias, python_name))
    return result


def prepare_import(instruction, catalog, base_dir: Path) -> tuple[CallableDefinition, ...]:
    """Analyse une instruction IMPORT et enregistre ses verbes dans le catalogue."""
    import_verb = catalog.resolve_verb("IMPORT")
    values = {definition.canonical: item for item in instruction.attributes
              if (definition := catalog.resolve_attribute(import_verb, (), item.name)) is not None}
    allowed = {"MODULE", "FUNCTION", "NAME", "CLASS", "METHODS", "PARAMETERS"}
    unknown = [item.name for item in instruction.attributes
               if catalog.resolve_attribute(import_verb, (), item.name) is None
               or catalog.resolve_attribute(import_verb, (), item.name).canonical not in allowed]
    if unknown:
        raise ValueError("attribut d’import inconnu : " + ", ".join(unknown))
    module_node = values.get("MODULE")
    if module_node is None or not isinstance(module_node.value, str) or not module_node.value.strip():
        raise ValueError(".MODULE obligatoire")
    from .environment import load_environment
    environment_config = load_environment()
    module_path = environment_config.module_path(module_node.value, base_dir)
    if module_path.suffix.casefold() != ".py" or not module_path.is_file():
        raise ValueError(f"module Python introuvable : {module_node.value}")
    environment_config.interpreter_for(module_path)
    module_reference = str(module_path)
    function_node, name_node, class_node = (values.get(key) for key in ("FUNCTION", "NAME", "CLASS"))
    definitions: list[CallableDefinition] = []
    if function_node is not None or class_node is None:
        if (function_node is None or not isinstance(function_node.value, str)
                or name_node is None or not isinstance(name_node.value, str)):
            raise ValueError(".FUNCTION et .NAME sont requis pour importer une fonction")
        signature = inspect_function(module_path, function_node.value)
        mapping = _parameter_mapping(catalog, import_verb, instruction)
        parameters = _parameter_aliases(signature, mapping)
        catalog.define_python_import(module_reference, function_node.value, name_node.value, parameters)
        definitions.append(CallableDefinition(name_node.value.upper(), function_node.value, parameters))
        return tuple(definitions)

    if not isinstance(class_node.value, str) or not class_node.value.strip():
        raise ValueError(".CLASS doit nommer une classe Python")
    signatures = inspect_class(module_path, class_node.value)
    methods_node = values.get("METHODS")
    if methods_node is None:
        declarations = [(method, method, None) for method in signatures]
    else:
        if methods_node.value is not None:
            raise ValueError(".METHODS attend un sous-contexte")
        declarations = []
        for method_node in methods_node.children:
            python_node = next((child for child in method_node.children
                                if (definition := catalog.resolve_attribute(import_verb, (), child.name)) is not None
                                and definition.canonical == "FUNCTION"), None)
            python_name = python_node.value if python_node is not None else method_node.name.lower()
            if not isinstance(python_name, str) or python_name not in signatures:
                raise ValueError(f"méthode Python introuvable : {python_name}")
            declarations.append((method_node.name, python_name, method_node))
    seen: set[str] = set()
    for alias, method_name, method_node in declarations:
        if alias.casefold() in seen:
            raise ValueError(f"méthode renommée plusieurs fois : {alias}")
        seen.add(alias.casefold())
        mapping = _parameter_mapping(catalog, import_verb, method_node) if method_node else []
        parameters = _parameter_aliases(signatures[method_name], mapping)
        catalog.define_python_import(module_reference, f"{class_node.value}.{method_name}", alias,
                                     parameters, class_name=class_node.value)
        definitions.append(CallableDefinition(alias.upper(), method_name, parameters, class_node.value))
    return tuple(definitions)
