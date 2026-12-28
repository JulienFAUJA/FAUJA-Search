# SPDX-License-Identifier: MPL-2.0
"""Find Python declarations by their source AST without loading the modules."""

import ast
from pathlib import Path
import tokenize

from .core import Attribute
from .search import _file_paths
from .value_expressions import Condition, ExpressionSource, compile_value, is_expression


_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_KINDS = {"FONCTION": "FONCTION", "FUNCTION": "FONCTION",
          "CLASSE": "CLASSE", "CLASS": "CLASSE", "MODULE": "MODULE"}


def code_attributes(fields, catalog, verb, parent=("CODE",)):
    """Decode the typed word object into the same tree as the script parser."""
    if not isinstance(fields, dict):
        raise ValueError(f"{parent[-1]} exige un bloc")
    children = []
    seen = set()
    for name, value in fields.items():
        definition = catalog.resolve_attribute(verb, parent, name)
        if definition is None or definition.canonical in seen:
            raise ValueError(f"attribut incompatible ou répété : {name}")
        canonical = definition.canonical
        seen.add(canonical)
        if definition.repeatable:
            if not isinstance(value, list) or not value:
                raise ValueError(f"{name} exige une liste de blocs")
            for block in value:
                nested = code_attributes(block, catalog, verb, (*parent, canonical))
                children.append(Attribute(canonical, None, 1, children=nested))
        else:
            if (canonical != "TYPE" and isinstance(value, dict) and set(value) == {"expression"}
                    and isinstance(value["expression"], str)):
                children.append(Attribute(canonical, ExpressionSource(value["expression"]), 1))
                continue
            if not isinstance(value, str):
                raise ValueError(f"{name} exige une valeur textuelle")
            children.append(Attribute(canonical, value, 1, quoted=True))
    return children


def _criteria(node, catalog, verb, parent):
    fields = {}
    for child in node.children:
        definition = catalog.resolve_attribute(verb, parent, child.name)
        if definition is None:
            raise ValueError(f"attribut incompatible : {child.name}")
        name = definition.canonical
        if definition.repeatable:
            if child.value is not None or not child.children:
                raise ValueError(f".{name} exige des critères")
            fields.setdefault(name, []).append(_criteria(child, catalog, verb, (*parent, name)))
        elif isinstance(child.value, str) and child.value.strip() and not child.children:
            fields[name] = (compile_value(child.value, "STRING")
                            if name != "TYPE" and is_expression(child.value, child.quoted) else child.value)
        else:
            raise ValueError(f".{name} exige une valeur textuelle")
    return fields


def prepare_code_search(attributes, catalog, verb):
    fields = {catalog.resolve_attribute(verb, (), attr.name).canonical: attr for attr in attributes}
    code = fields.get("CODE")
    if code is None:
        return None
    if code.value is not None or fields.keys() & {"FILE", "WHERE", "NUDENET"}:
        raise ValueError(".CODE exige un bloc et s’utilise seul, sans .FICHIER, .CRITERES ni .NUDENET")
    criteria = _criteria(code, catalog, verb, ("CODE",))
    kind = _KINDS.get(criteria.pop("TYPE", "").upper())
    if kind is None:
        raise ValueError(".CODE exige .TYPE FONCTION, CLASSE ou MODULE")
    allowed = {"FONCTION": {"ARG", "RETURN_TYPE"}, "CLASSE": {"METHOD"}, "MODULE": set()}
    if invalid := criteria.keys() - ({"NAME", "DOCSTRING"} | allowed[kind]):
        raise ValueError(f"critère incompatible avec {kind} : {', '.join(sorted(invalid))}")
    return kind, criteria


def _annotation(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ast.unparse(node) if node is not None else None


def _annotation_matches(node, expected):
    if expected is None:
        return True
    if isinstance(expected, Condition):
        return expected.matches(node, _annotation_matches)
    actual = _annotation(node)
    if actual is None:
        return False
    try:
        return ast.dump(ast.parse(actual, mode="eval")) == ast.dump(ast.parse(expected, mode="eval"))
    except SyntaxError:
        return actual == expected


def _distinct_matches(criteria, candidates, matches, check_cancelled):
    """Find a one-to-one assignment, including when a broad filter comes first."""
    owners = {}
    for index, criterion in enumerate(criteria):
        queue = [index]
        visited = {}
        incoming = {}
        for request in queue:
            for candidate, value in enumerate(candidates):
                if check_cancelled is not None:
                    check_cancelled()
                if candidate in visited or not matches(criteria[request], value):
                    continue
                visited[candidate] = request
                if candidate not in owners:
                    break
                owner = owners[candidate]
                incoming[owner] = candidate
                queue.append(owner)
            else:
                continue
            while True:
                owner = visited[candidate]
                owners[candidate] = owner
                if owner == index:
                    break
                candidate = incoming[owner]
            break
        else:
            return False
    return True


def _named(name, criteria):
    expected = criteria.get("NAME", name)
    return expected.matches(name) if isinstance(expected, Condition) else expected == name


def _description_matches(node, name, criteria):
    if not _named(name, criteria):
        return False
    if "DOCSTRING" not in criteria:
        return True
    expected = criteria.get("DOCSTRING", "")
    doc = (ast.get_docstring(node) or "").casefold()
    if isinstance(expected, Condition):
        return expected.matches(doc, lambda actual, term: term.casefold() in actual)
    return expected.casefold() in doc


def _function_matches(node, criteria, check_cancelled):
    if not _description_matches(node, node.name, criteria) or not _annotation_matches(
            node.returns, criteria.get("RETURN_TYPE")):
        return False
    if not criteria.get("ARG"):
        return True
    args = node.args
    parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    parameters.extend(arg for arg in (args.vararg, args.kwarg) if arg is not None)
    return _distinct_matches(criteria.get("ARG", ()), parameters, lambda rule, parameter:
                             _named(parameter.arg, rule) and
                             _annotation_matches(parameter.annotation, rule.get("ARG_TYPE")),
                             check_cancelled)


def _declarations(node, prefix=(), parent=None):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (*_FUNCTIONS, ast.ClassDef)):
            path = (*prefix, child.name)
            yield child, ".".join(path), parent
            yield from _declarations(child, path, child)
        elif isinstance(child, (ast.stmt, ast.ExceptHandler, ast.match_case)):
            yield from _declarations(child, prefix, parent)


def matching_nodes(tree, path, kind, criteria, check_cancelled):
    """Keep the original AST node until the caller selects a representation."""
    if kind == "MODULE":
        if _description_matches(tree, path.stem, criteria):
            yield tree, path.stem, None
        return
    for node, name, parent in _declarations(tree):
        if check_cancelled is not None:
            check_cancelled()
        if kind == "FONCTION" and isinstance(node, _FUNCTIONS) and _function_matches(
                node, criteria, check_cancelled):
            yield node, name, parent
        if kind == "CLASSE" and isinstance(node, ast.ClassDef) and _description_matches(
                node, node.name, criteria):
            if not criteria.get("METHOD") or _distinct_matches(
                                 criteria["METHOD"], [c for c in node.body if isinstance(c, _FUNCTIONS)],
                                 lambda rule, method: _function_matches(method, rule, check_cancelled),
                                 check_cancelled):
                yield node, name, parent


def _matches(tree, path, kind, criteria, check_cancelled):
    for node, name, _ in matching_nodes(tree, path, kind, criteria, check_cancelled):
        if kind == "MODULE":
            yield name, 1, ""
        elif kind == "FONCTION":
            declaration = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            returned = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
            yield name, node.lineno, f"{declaration} {name}({ast.unparse(node.args)}){returned}"
        else:
            bases = ", ".join(ast.unparse(base) for base in (*node.bases, *node.keywords))
            yield name, node.lineno, f"class {name}" + (f"({bases})" if bases else "")


def search_code(request, destination, base_dir, *, check_cancelled=None, on_skipped=None, selection=None):
    if selection is not None:
        from .data_search import search_code as project
        return project(request, destination, base_dir, check_cancelled=check_cancelled,
                       on_skipped=on_skipped, selection=selection)
    if destination is not None and not isinstance(destination, str):
        raise ValueError(".DESTINATION exige un chemin")
    root = ((base_dir or Path.cwd()) / Path(destination or ".").expanduser()).resolve()
    if not root.is_dir():
        raise ValueError(".DESTINATION exige un dossier existant")
    kind, criteria = request
    results = []
    for path in _file_paths(root, check_cancelled):
        if path.suffix.casefold() != ".py":
            continue
        try:
            with tokenize.open(path) as source:
                tree = ast.parse(source.read(), filename=str(path))
        except (OSError, UnicodeError, SyntaxError, RecursionError, LookupError) as error:
            if on_skipped is not None:
                on_skipped(path, error)
            continue
        results.extend({"source": str(path), "ligne": line, "nom": name,
                        "signature": signature, "type": kind}
                       for name, line, signature in _matches(tree, path, kind, criteria, check_cancelled))
    return sorted(results, key=lambda row: (row["source"], row["ligne"], row["nom"]))
