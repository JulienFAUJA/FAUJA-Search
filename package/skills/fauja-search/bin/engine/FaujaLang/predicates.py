# SPDX-License-Identifier: MPL-2.0
"""Arbres de conditions des scripts FAUJA, indépendants de l'interface."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from datetime import datetime
import mimetypes
import os
import re

from .core import Attribute, FaujaError
from .value_expressions import (Condition, FIELDS, NUMERIC_OPS, TEXT_OPS, EQUALITY,
                                compile_value, is_expression, compatible_child, scalar_kind)
from .vocabulary import ATTRIBUTES, spellings


_OPERATORS = EQUALITY | NUMERIC_OPS | TEXT_OPS
# A name may be reused outside predicates. Resolve only the grammar accepted
# here, so FIELD and a module's CHAMP cannot shadow one another.
_PREDICATES = _OPERATORS | {"TEST", "ALL", "ANY", "NOT", "FIELD", "FIELDS", "VALUE", "DIMENSIONS"}
_NAMES = {word.casefold(): key for key in _PREDICATES for word in spellings(key, ATTRIBUTES)[0]}
_NUMERIC = NUMERIC_OPS
_TEXT = TEXT_OPS
_FIELD_TYPES = {
    "TYPE": "text", "NAME": "text", "EXT": "text", "FILENAME": "text",
    "FILEPATH": "text", "SIZE": "number", "CREATED_AT": "text",
    "DIMENSIONS.WIDTH": "number", "DIMENSIONS.HEIGHT": "number",
    "DIMENSIONS.PIXEL_COUNT": "number", "DURATION": "number",
}
_FIELD_NAMES = {spelling.casefold(): part
                for field in _FIELD_TYPES for part in field.split(".")
                for spelling in spellings(part, ATTRIBUTES)[0]}
_IMAGE_FIELDS = {"DIMENSIONS.WIDTH", "DIMENSIONS.HEIGHT", "DIMENSIONS.PIXEL_COUNT"}
_VIDEO_FIELDS = {"DURATION"}
_REFERENCE = re.compile(r"%([^\W\d_]\w*(?:\.[^\W\d_]\w*)*)\Z")


def _name(attribute: Attribute) -> str:
    return _NAMES.get(attribute.name.casefold(), attribute.name.upper())


def _field_name(value: str) -> str:
    return ".".join(_FIELD_NAMES.get(part.casefold(), part.upper()) for part in value.split("."))


def _scalar(raw: object, quoted: bool = False) -> object:
    if quoted or type(raw) not in (str, int, float):
        return raw
    text = str(raw)
    from .command_words import boolean_value
    if text.casefold() not in {"oui", "non"} and (boolean := boolean_value(text)) is not None:
        return boolean
    try:
        number = Decimal(text)
        return number if number.is_finite() else raw
    except InvalidOperation:
        return raw


@dataclass(frozen=True)
class Test:
    field: str | None
    value: object | None
    operator: str
    expected: object
    line: int
    quoted: bool = False


@dataclass(frozen=True)
class Group:
    kind: str
    children: tuple[Predicate, ...]


Predicate = Test | Group


def _nested_field(root: Attribute, subject: str) -> tuple[str, Attribute]:
    """Résout .CHAMPS et son unique chemin d'attributs jusqu'à l'opérateur."""
    if root.value is not None or len(root.children) != 1:
        raise FaujaError(root.line, 1, "CHAMPS exige un seul champ")
    node = root.children[0]
    path = []
    while True:
        path.append(_field_name(node.name))
        if node.value is not None and not node.children:
            field = ".".join(path)
            if field not in _FIELD_TYPES:
                raise FaujaError(node.line, 1, f"champ inconnu : {field}")
            _check_field_subject(field, subject, node.line)
            return field, Attribute("EQUALS", node.value, node.line, quoted=node.quoted)
        if node.value is not None or len(node.children) != 1:
            raise FaujaError(node.line, 1, "champ exige un seul opérateur ou sous-attribut")
        child = node.children[0]
        if _name(child) in _OPERATORS:
            field = ".".join(path)
            if field not in _FIELD_TYPES:
                raise FaujaError(node.line, 1, f"champ inconnu : {field}")
            _check_field_subject(field, subject, node.line)
            if (child.value is None or child.children) and not (
                    child.children and _name(child) in {"STARTSWITH", "ENDSWITH", "CONTAINS"}):
                raise FaujaError(child.line, 1, "opérateur exige une valeur")
            return field, child
        node = child


def _dimension_fields(root: Attribute) -> tuple[Attribute, ...]:
    """Split a multi-component DIMENSIONS selector into single field paths."""
    if len(root.children) != 1:
        return ()
    dimensions = root.children[0]
    if _name(dimensions) != "DIMENSIONS" or len(dimensions.children) < 2:
        return ()
    if dimensions.value is not None:
        raise FaujaError(dimensions.line, 1, "DIMENSIONS exige un bloc")
    return tuple(Attribute("FIELDS", None, root.line,
                           [Attribute(dimensions.name, None, dimensions.line, [child])])
                 for child in dimensions.children)


def _check_field_subject(field: str, subject: str, line: int) -> None:
    if field in _IMAGE_FIELDS and subject != "image":
        raise FaujaError(line, 1, "DIMENSIONS réservé à IMAGE")
    if field in _VIDEO_FIELDS and subject != "video":
        raise FaujaError(line, 1, "DUREE réservée à VIDEO")


def compile_predicate(root: Attribute, subject: str, *,
                      allow_unresolved: bool = True) -> Predicate:
    """Valide et compile un bloc de prédicat sans évaluer de référence."""
    if root.value is not None or len(root.children) != 1:
        raise FaujaError(root.line, 1, "une seule condition TEST ou groupe attendue")

    def compile_node(node: Attribute) -> Predicate:
        kind = _name(node)
        if kind in {"ALL", "ANY", "NOT"}:
            if node.value is not None or not node.children:
                raise FaujaError(node.line, 1, "groupe de conditions non vide attendu")
            if kind == "NOT" and len(node.children) != 1:
                raise FaujaError(node.line, 1, "NOT exige exactement une condition")
            return Group(kind, tuple(compile_node(child) for child in node.children))
        if kind != "TEST":
            raise FaujaError(node.line, 1, f"condition inconnue : {node.name}")
        if node.value is not None:
            raise FaujaError(node.line, 1, "TEST exige un bloc")
        parts: dict[str, Attribute] = {}
        for child in node.children:
            name = _name(child)
            if name in parts:
                raise FaujaError(child.line, 1, f"attribut répété : {name}")
            if name != "FIELDS" and (child.children or child.value is None) and not (
                    child.children and name in {"STARTSWITH", "ENDSWITH", "CONTAINS"}):
                raise FaujaError(child.line, 1, f".{name} exige une valeur")
            parts[name] = child
        selectors = [name for name in ("FIELD", "FIELDS", "VALUE") if name in parts]
        operators = [name for name in parts if name in _OPERATORS]
        if len(selectors) != 1:
            raise FaujaError(node.line, 1, "TEST exige un seul CHAMPS, FIELD ou VALUE")
        if selectors[0] == "FIELDS":
            if operators:
                raise FaujaError(node.line, 1, "opérateur déjà inclus dans CHAMPS")
            components = _dimension_fields(parts["FIELDS"])
            if components:
                return Group("ALL", tuple(compile_node(Attribute("TEST", None, node.line, [field]))
                                          for field in components))
            field, expected_attr = _nested_field(parts["FIELDS"], subject)
            operator = _name(expected_attr)
        else:
            if len(operators) != 1:
                raise FaujaError(node.line, 1, "TEST exige un seul opérateur")
            operator = operators[0]
            expected_attr = parts[operator]
        if set(parts) - set(selectors) - set(operators):
            raise FaujaError(node.line, 1, "attribut de TEST inconnu")
        selector = selectors[0]
        if (subject in {"file", "image", "video"}) != (selector in {"FIELD", "FIELDS"}):
            raise FaujaError(parts[selector].line, 1, "sélecteur incompatible avec la condition")
        if selector == "FIELD":
            field = _field_name(str(parts["FIELD"].value))
        elif selector == "VALUE":
            field = None
        if field is not None and field not in _FIELD_TYPES:
            raise FaujaError(parts[selector].line, 1, f"champ inconnu : {field}")
        if field is not None:
            _check_field_subject(field, subject, parts[selector].line)
        value = parts["VALUE"].value if selector == "VALUE" else None
        if selector == "VALUE" and isinstance(value, str) and value.startswith("%"):
            if not parts["VALUE"].quoted and not _REFERENCE.fullmatch(value):
                raise FaujaError(parts["VALUE"].line, 1, "référence de variable invalide")
            if not parts["VALUE"].quoted and not allow_unresolved:
                raise FaujaError(parts["VALUE"].line, 1, f"variable inconnue : {value[1:]}")
        kind = FIELDS[field.split(".")[-1]] if field else None
        if not expected_attr.children and (is_expression(expected_attr.value, expected_attr.quoted)
                                           or kind == "DATE" and operator in EQUALITY):
            if not kind:
                actual = _scalar(value, parts["VALUE"].quoted)
                if operator in _NUMERIC or isinstance(actual, Decimal):
                    kind = "NUMBER"
                elif isinstance(actual, bool):
                    kind = "BOOLEAN"
                elif not parts["VALUE"].quoted and str(actual).startswith("%"):
                    kind = scalar_kind(expected_attr.value)
                else:
                    kind = "STRING"
            try:
                if not compatible_child(kind, operator):
                    raise ValueError(f"opérateur {operator} incompatible avec {kind}")
                expected = compile_value(expected_attr.value, kind, ordered=operator == "EQUALS",
                                         quoted=expected_attr.quoted)
            except ValueError as error:
                raise FaujaError(expected_attr.line, 1, str(error)) from error
            return Test(field, value, operator, expected, node.line,
                        parts["VALUE"].quoted if selector == "VALUE" else False)
        expected = _scalar(expected_attr.value, expected_attr.quoted)
        if expected_attr.children:
            from .regex_search import text_pattern

            expected = text_pattern(expected_attr)
        if operator in _NUMERIC:
            if (field is not None and _FIELD_TYPES[field] != "number") or isinstance(expected, bool) or not isinstance(expected, Decimal):
                raise FaujaError(expected_attr.line, 1, "comparaison numérique invalide")
        if field is not None and _FIELD_TYPES[field] == "number" and (
                operator in _TEXT or isinstance(expected, bool) or not isinstance(expected, Decimal)):
            raise FaujaError(expected_attr.line, 1, "champ numérique : valeur ou opérateur incompatible")
        if field is not None and _FIELD_TYPES[field] == "text" and not isinstance(expected, (str, tuple)):
            raise FaujaError(expected_attr.line, 1, "champ texte : valeur incompatible")
        if operator in _TEXT and isinstance(expected, (Decimal, bool)):
            raise FaujaError(expected_attr.line, 1, "opérateur texte incompatible avec la valeur")
        if operator == "MATCHES":
            try:
                re.compile(str(expected))
            except re.error as error:
                raise FaujaError(expected_attr.line, 1, f"expression régulière invalide : {error}") from error
        return Test(field, value, operator, expected, node.line,
                    parts["VALUE"].quoted if selector == "VALUE" else False)

    return compile_node(root.children[0])


def compile_direct_conditions(nodes: list[Attribute], line: int, subject: str) -> Predicate:
    """Compile le prédicat placé directement sous un verbe comme SI."""
    return compile_predicate(Attribute("", None, line, nodes), subject)


def compile_field_condition(item: Attribute, subject: str) -> Predicate:
    """Compile un critère structuré placé directement dans .FICHIER."""
    field = Attribute("FIELDS", None, item.line, [item])
    test = Attribute("TEST", None, item.line, [field])
    return compile_predicate(Attribute("WHERE", None, item.line, [test]), subject)


def evaluate(predicate: Predicate, subject: object, variables: dict[str, object] | None = None,
             *, _known_file: bool = False) -> bool:
    """Évalue un prédicat ; les erreurs de type et de référence restent visibles."""
    if isinstance(predicate, Group):
        if predicate.kind == "ALL":
            return all(evaluate(child, subject, variables, _known_file=_known_file) for child in predicate.children)
        if predicate.kind == "ANY":
            return any(evaluate(child, subject, variables, _known_file=_known_file) for child in predicate.children)
        return not evaluate(predicate.children[0], subject, variables, _known_file=_known_file)
    try:
        value = _field_value(subject, predicate.field, known_file=_known_file) if predicate.field else predicate.value
    except (OSError, ValueError) as error:
        raise FaujaError(predicate.line, 1, str(error)) from error
    if predicate.field is None and isinstance(value, str) and value.startswith("%") and not predicate.quoted:
        reference = _REFERENCE.fullmatch(value)
        name = reference.group(1).upper() if reference else ""
        if variables is None or name not in variables:
            raise FaujaError(predicate.line, 1, f"variable inconnue : {value[1:]}")
        value = variables[name]
    else:
        value = _scalar(value, predicate.quoted) if predicate.field is None else value
    expected = predicate.expected
    if isinstance(expected, Condition):
        try:
            if predicate.operator in EQUALITY:
                if predicate.field == "EXT":
                    value = value.casefold()
                return expected.matches(value) != (predicate.operator == "NOT_EQUALS")
            return expected.matches(value, lambda actual, term: _compare(predicate, actual, term))
        except ValueError as error:
            raise FaujaError(predicate.line, 1, str(error)) from error
    return _compare(predicate, value, expected)


def _compare(predicate, value, expected):
    op = predicate.operator
    if op in _NUMERIC:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise FaujaError(predicate.line, 1, "comparaison numérique sur une valeur non numérique")
        actual = Decimal(str(value))
        if not actual.is_finite():
            raise FaujaError(predicate.line, 1, "comparaison numérique non finie")
        return {"GREATER_THAN": actual > expected, "GREATER_OR_EQUAL": actual >= expected,
                "LESS_THAN": actual < expected, "LESS_OR_EQUAL": actual <= expected}[op]
    if op in _TEXT:
        if not isinstance(value, str):
            raise FaujaError(predicate.line, 1, "opérateur texte sur une valeur non textuelle")
        if isinstance(expected, tuple):
            from sqlite3 import Error as SQLiteError
            from .regex_search import matches_filter

            try:
                return matches_filter(expected, value, op)
            except (OSError, ValueError, SQLiteError) as error:
                raise FaujaError(predicate.line, 1, str(error)) from error
        text = str(expected)
        return {"STARTSWITH": lambda: value.startswith(text),
                "ENDSWITH": lambda: value.endswith(text),
                "CONTAINS": lambda: text in value,
                "MATCHES": lambda: re.search(text, value) is not None}[op]()
    if isinstance(value, bool) != isinstance(expected, bool) and (isinstance(value, bool) or isinstance(expected, bool)):
        raise FaujaError(predicate.line, 1, "types incompatibles dans la comparaison")
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool) and isinstance(expected, Decimal):
        value = Decimal(str(value))
    elif type(value) is not type(expected):
        raise FaujaError(predicate.line, 1, "types incompatibles dans la comparaison")
    if predicate.field == "EXT":
        value, expected = value.casefold(), expected.casefold()
    return value == expected if op == "EQUALS" else value != expected


def _field_value(subject: object, field: str, *, known_file: bool = False) -> object:
    if not isinstance(subject, (str, Path)):
        raise ValueError("SELECT attend une liste de chemins de fichiers")
    path = subject if isinstance(subject, Path) else Path(subject)
    if not known_file and not path.is_file():
        raise ValueError(f"chemin de fichier introuvable : {path}")
    if field == "NAME":
        return path.name
    if field == "EXT":
        return path.suffix.lstrip(".")
    if field == "FILENAME":
        return path.stem
    if field == "FILEPATH":
        return str(path)
    if field == "SIZE":
        return path.stat().st_size
    if field == "CREATED_AT":
        metadata = path.stat()
        created = getattr(metadata, "st_birthtime", None)
        if created is None and os.name == "nt":
            created = metadata.st_ctime
        if created is None:
            raise ValueError("date de création indisponible sur cette plateforme")
        return datetime.fromtimestamp(created).isoformat(timespec="seconds")
    if field.startswith("DIMENSIONS."):
        from .media_metadata import image_dimensions

        width, height = image_dimensions(path)
        return {"DIMENSIONS.WIDTH": width, "DIMENSIONS.HEIGHT": height,
                "DIMENSIONS.PIXEL_COUNT": width * height}[field]
    if field == "DURATION":
        from .media_metadata import video_duration

        return video_duration(path)
    media_type = mimetypes.guess_type(path.name)[0] or ""
    kind = "IMAGE" if media_type.startswith("image/") else "VIDEO" if media_type.startswith("video/") else "FICHIER"
    return {"TYPE": kind, "NAME": path.name, "EXT": path.suffix.lstrip("."),
            "FILENAME": path.stem, "FILEPATH": str(path)}[field]
