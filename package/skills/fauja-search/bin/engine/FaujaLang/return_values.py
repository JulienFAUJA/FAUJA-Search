# SPDX-License-Identifier: MPL-2.0
"""Variables et modes de retour locaux à une exécution de script."""

from __future__ import annotations

from dataclasses import replace
import re

from .core import Attribute, FaujaError, NO_ACTIVE_RESULT
from .choice_locales import canonical_choice
from .keyword_locales import ATTRIBUTE_NAMES
from .types import DimensionsValue
from .vocabulary import ATTRIBUTES, spellings


_NAME = re.compile(r"[^\W\d_]\w*\Z")
_VERB_NAME = re.compile(r"[^\W\d_]\w*(?:\.[^\W\d_]\w*)*\Z")

ACTIVE_RESULT_MODE = "CONSOLE_ACTIF"
ACTIVE_RESULT_REQUIRED = "CONSOLE_ACTIF exige une sélection dans la console ou l’éditeur"
FILE_SELECTION_OPERATIONS = frozenset({"SEARCH", "IMAGE", "VIDEO", "DOCUMENT", "SELECT", "PYTHON"})
_RETURN_ATTRIBUTE_NAMES = frozenset(spellings("RETURN", ATTRIBUTES)[0])
ACTIVE_RESULT_FIELD_TYPES = {
    "FILEPATH": "FILEPATH",
    "FILENAME": "STRING",
    "EXT": "EXT",
    "DATE_CREATED": "DATE",
    "DATE_MODIFIED": "DATE",
    "TYPE": "FILEKIND",
    "SIZE": "TAILLE",
    "DIMENSIONS": "DIMENSIONS",
    "WIDTH": "INTEGER",
    "HEIGHT": "INTEGER",
}
_FIELD_NAMES = {
    name.upper(): field
    for field in ACTIVE_RESULT_FIELD_TYPES.keys() & ATTRIBUTES.keys()
    for name in spellings(field, ATTRIBUTES)[0]
}
_FIELD_NAMES.update({
    "CHEMIN": "FILEPATH",
    "NOM": "FILENAME",
    "CREATED_AT": "DATE_CREATED",
    "DATE_CREATION": "DATE_CREATED",
    "DATE DE CRÉATION": "DATE_CREATED",
    "MODIFIED_AT": "DATE_MODIFIED",
    "DATE_MODIFICATION": "DATE_MODIFIED",
    "DATE DE MODIFICATION": "DATE_MODIFIED",
})


_SELECTION_NAMES = {
    key: dict(ATTRIBUTE_NAMES[key]) for key in ACTIVE_RESULT_FIELD_TYPES if key in ATTRIBUTE_NAMES
}
_SELECTION_NAMES.update({
    "DATE_CREATED": dict(ATTRIBUTE_NAMES["CREATED_AT"]),
    "DATE_MODIFIED": {"FR": "DATE_MODIFICATION", "EN": "DATE_MODIFIED", "ES": "FECHA_MODIFICACIÓN",
                      "JA": "更新日時", "NL": "WIJZIGINGSDATUM", "SV": "ÄNDRINGSDATUM"},
})
_FIELD_NAMES.update((name, key) for key, names in _SELECTION_NAMES.items() for name in names.values())


def active_result_field_options(_prefix, context):
    """Suggest one spelling per built-in field. Providers may supply additional fields."""
    language = context.get("language", "FR")
    return tuple(_SELECTION_NAMES.get(key, {}).get(language, key) for key in ACTIVE_RESULT_FIELD_TYPES)


def selected_field_name(value, language):
    key = _field_name(value)
    names = _SELECTION_NAMES.get(key)
    return (key, names[language]) if names else None


def _field_name(name: str) -> str:
    key = name.strip().upper()
    return _FIELD_NAMES.get(key, key)


def active_return_instruction(instructions, catalog):
    """Repère un accès interactif, y compris dans un corps de fonction."""
    def nested(items):
        for attribute in items:
            yield from attribute.instructions
            yield from nested(attribute.children)

    def selects_file(verb, attributes):
        if verb is None:
            # A SET earlier in this script can define the alias at runtime.
            return any(attr.name in _RETURN_ATTRIBUTE_NAMES and any(
                child.name == "MODE" and child.value == ACTIVE_RESULT_MODE
                for child in attr.children
            ) for attr in attributes)
        if (verb.based_on or verb.canonical) not in FILE_SELECTION_OPERATIONS:
            return False
        returned = next((attr for attr in attributes
                         if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                         and definition.canonical == "RETURN"), None)
        try:
            return _return_block_options(returned, catalog, verb).get("MODE") == ACTIVE_RESULT_MODE
        except FaujaError:
            return False

    for item in instructions:
        verb = catalog.resolve_verb(item.verb)
        if (verb and (verb.based_on or verb.canonical) == "RETURN") or selects_file(verb, item.attributes):
            return item
        if verb and verb.canonical == "SET":
            base = None
            hidden = ()
            for attribute in item.attributes:
                definition = catalog.resolve_attribute(verb, (), attribute.name)
                if definition and definition.canonical == "BASED_ON" and attribute.value:
                    base = catalog.resolve_verb(attribute.value)
                if definition and definition.canonical == "HIDDEN":
                    hidden = attribute.children
            if (base and (base.based_on or base.canonical) == "RETURN") or selects_file(base, hidden):
                return item
        candidate = active_return_instruction(nested(item.attributes), catalog)
        if candidate is not None:
            return candidate
    return None


def active_return_options(attributes, catalog, verb, line: int) -> tuple[str, str | None]:
    """Résout le champ de la sélection et le nom facultatif du retour."""
    options = {path[0]: value for path, value in verb.presets if len(path) == 1}
    for attribute in attributes:
        definition = catalog.resolve_attribute(verb, (), attribute.name)
        if definition is not None:
            options[definition.canonical] = canonical_choice(definition, attribute.value)
    if options.get("MODE") != ACTIVE_RESULT_MODE:
        raise FaujaError(line, 1, "RETURN exige .MODE: CONSOLE_ACTIF")
    return _selection_options(options, line)


def _selection_options(options, line: int) -> tuple[str, str | None]:
    field = options.get("FIELD", "FILEPATH")
    if not isinstance(field, str) or not field.strip():
        raise FaujaError(line, 1, ".FIELD/.CHAMP exige le nom d’un champ")
    name = options.get("AS")
    if "AS" in options and (not name or _NAME.fullmatch(name) is None):
        raise FaujaError(line, 1, f"nom de variable invalide : {name or ''}")
    return _field_name(field), name


def active_result_value(fields, field: str, line: int):
    values = {_field_name(name): value for name, value in fields.items()}
    value = values.get(field)
    dimensions = values.get("DIMENSIONS")
    if value is None and isinstance(dimensions, DimensionsValue):
        if field == "WIDTH":
            value = dimensions.width
        elif field == "HEIGHT":
            value = dimensions.height
    if value is None:
        raise FaujaError(line, 1, f"champ indisponible pour le résultat sélectionné : {field}")
    return value


def _return_block_options(attribute: Attribute | None, catalog, verb) -> dict:
    options = {path[1]: value for path, value in verb.presets
               if len(path) == 2 and path[0] == "RETURN"}
    if attribute is not None:
        if attribute.value is not None:
            raise FaujaError(attribute.line, 1, ".RETURN exige un bloc .MODE/.AS")
        for child in attribute.children:
            definition = catalog.resolve_attribute(verb, ("RETURN",), child.name)
            if definition is None:
                raise FaujaError(child.line, 1, f"attribut incompatible : {child.name}")
            options[definition.canonical] = canonical_choice(definition, child.value)
    return options


def active_file_field(attribute: Attribute | None, catalog, verb, line: int) -> str:
    field, _ = _selection_options(_return_block_options(attribute, catalog, verb),
                                  attribute.line if attribute else line)
    return field


def return_options(attribute: Attribute | None, catalog, verb, line: int = 1) -> tuple[str, str | None]:
    """Lit le bloc .RETURN sans résoudre .AS comme une référence de variable."""
    options = _return_block_options(attribute, catalog, verb)
    error_line = attribute.line if attribute is not None else line
    if "MODE" in options and options["MODE"] is None:
        raise FaujaError(error_line, 1, ".MODE exige une valeur")
    mode = {"STOCKER": "STORE", "RETOURNER_ET_STOCKER": "RETURN_STORE"}.get(
        options.get("MODE"), options.get("MODE") or "NORMAL")
    name = options.get("AS")
    if mode == ACTIVE_RESULT_MODE:
        if (verb.based_on or verb.canonical) not in FILE_SELECTION_OPERATIONS:
            raise FaujaError(error_line, 1, "CONSOLE_ACTIF exige une recherche ou un filtre de fichiers")
        _, name = _selection_options(options, error_line)
    elif "FIELD" in options:
        raise FaujaError(error_line, 1, ".FIELD/.CHAMP exige .MODE: CONSOLE_ACTIF")
    if mode in {"STORE", "RETURN_STORE"}:
        if not name:
            raise FaujaError(error_line, 1, f".RETURN en mode {mode} exige .AS")
        if _NAME.fullmatch(name) is None:
            raise FaujaError(error_line, 1, f"nom de variable invalide : {name}")
    return mode, name


def resolve_attributes(attributes: list[Attribute], variables: dict[str, object],
                       returned: Attribute | None, verb_results: dict[str, object]) -> list[Attribute]:
    """Résout les références de variables et de résultat, sans muter l'AST."""
    def resolve(attribute: Attribute) -> Attribute:
        if attribute is returned:
            return attribute
        value = attribute.value
        if isinstance(value, str) and not attribute.quoted and value.startswith("%"):
            name = value[1:]
            if _VERB_NAME.fullmatch(name) is None:
                raise FaujaError(attribute.line, 1, f"référence de variable invalide : {value}")
            if name.upper() in variables:
                value = variables[name.upper()]
            elif name.upper() in verb_results:
                value = verb_results[name.upper()]
                if value is None:
                    raise FaujaError(attribute.line, 1, f"le verbe {name} n'a produit aucun résultat")
            else:
                raise FaujaError(attribute.line, 1,
                                 f"variable inconnue ou verbe non exécuté : {name}")
            # A resolved string is data, even when it contains operator names.
            if isinstance(value, str) and attribute.name in {"EXT", "EXTENSION", "FILENAME", "NOM_FICHIER",
                                                            "FILEPATH", "CHEMIN_FICHIER", "NAME", "NOM"}:
                return replace(attribute, value=str(value), quoted=True,
                               children=[resolve(child) for child in attribute.children])
        return replace(attribute, value=value,
                       children=[resolve(child) for child in attribute.children])

    return [resolve(attribute) for attribute in attributes]


def apply_return(mode: str, name: str | None, value: object,
                 variables: dict[str, object]) -> object:
    if mode in {"STORE", "RETURN_STORE"}:
        variables[name.upper()] = value
    return None if mode == "STORE" else value
