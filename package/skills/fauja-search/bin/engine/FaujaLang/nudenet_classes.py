# SPDX-License-Identifier: MPL-2.0
"""Bounded NudeNet class expressions shared by FAUJA and Modux."""
from __future__ import annotations

from collections.abc import Set
from dataclasses import dataclass
import re

from .boolean_expression import (BooleanParser, EXCLUSIVE_OR, OPERATORS, XOR_SUFFIXES,
                                 operator_choices)
from .command_words import CommandSyntaxError, lex_words, read_value
from .vocabulary import ATTRIBUTES, spellings


# Labels of the bundled 320n model, also used for completion before installation.
CLASSES = (
    "FACE_FEMALE", "FACE_MALE", "BELLY_COVERED", "BELLY_EXPOSED",
    "ARMPITS_COVERED", "ARMPITS_EXPOSED", "FEET_COVERED", "FEET_EXPOSED",
    "BUTTOCKS_COVERED", "BUTTOCKS_EXPOSED", "ANUS_COVERED", "ANUS_EXPOSED",
    "FEMALE_BREAST_COVERED", "FEMALE_BREAST_EXPOSED", "MALE_BREAST_EXPOSED",
    "FEMALE_GENITALIA_COVERED", "FEMALE_GENITALIA_EXPOSED", "MALE_GENITALIA_EXPOSED",
)

_FRENCH = dict(zip(CLASSES, (
    "VISAGE_FEMININ", "VISAGE_MASCULIN", "VENTRE_COUVERT", "VENTRE_DECOUVERT",
    "AISSELLES_COUVERTES", "AISSELLES_DECOUVERTES", "PIEDS_COUVERTS", "PIEDS_DECOUVERTS",
    "FESSES_COUVERTES", "FESSES_DECOUVERTES", "ANUS_COUVERT", "ANUS_DECOUVERT",
    "POITRINE_FEMININE_COUVERTE", "POITRINE_FEMININE_DECOUVERTE", "POITRINE_MASCULINE_DECOUVERTE",
    "PARTIES_GENITALES_FEMININES_COUVERTES", "PARTIES_GENITALES_FEMININES_DECOUVERTES",
    "PARTIES_GENITALES_MASCULINES_DECOUVERTES",
), strict=True))
_LABELS = {
    "EN": dict(zip(CLASSES, CLASSES, strict=True)),
    "FR": _FRENCH,
    "ES": dict(zip(CLASSES, (
        "ROSTRO_FEMENINO", "ROSTRO_MASCULINO", "ABDOMEN_CUBIERTO", "ABDOMEN_DESCUBIERTO",
        "AXILAS_CUBIERTAS", "AXILAS_DESCUBIERTAS", "PIES_CUBIERTOS", "PIES_DESCUBIERTOS",
        "GLÚTEOS_CUBIERTOS", "GLÚTEOS_DESCUBIERTOS", "ANO_CUBIERTO", "ANO_DESCUBIERTO",
        "PECHO_FEMENINO_CUBIERTO", "PECHO_FEMENINO_DESCUBIERTO", "PECHO_MASCULINO_DESCUBIERTO",
        "GENITALES_FEMENINOS_CUBIERTOS", "GENITALES_FEMENINOS_DESCUBIERTOS", "GENITALES_MASCULINOS_DESCUBIERTOS",
    ), strict=True)),
    "JA": dict(zip(CLASSES, (
        "女性の顔", "男性の顔", "覆われた腹部", "露出した腹部",
        "覆われた脇", "露出した脇", "覆われた足", "露出した足",
        "覆われた臀部", "露出した臀部", "覆われた肛門", "露出した肛門",
        "覆われた女性の胸部", "露出した女性の胸部", "露出した男性の胸部",
        "覆われた女性器", "露出した女性器", "露出した男性器",
    ), strict=True)),
    "NL": dict(zip(CLASSES, (
        "VROUWELIJK_GEZICHT", "MANNELIJK_GEZICHT", "BEDEKTE_BUIK", "ONBEDEKTE_BUIK",
        "BEDEKTE_OKSELS", "ONBEDEKTE_OKSELS", "BEDEKTE_VOETEN", "ONBEDEKTE_VOETEN",
        "BEDEKTE_BILLEN", "ONBEDEKTE_BILLEN", "BEDEKTE_ANUS", "ONBEDEKTE_ANUS",
        "BEDEKTE_VROUWELIJKE_BORST", "ONBEDEKTE_VROUWELIJKE_BORST", "ONBEDEKTE_MANNELIJKE_BORST",
        "BEDEKTE_VROUWELIJKE_GESLACHTSDELEN", "ONBEDEKTE_VROUWELIJKE_GESLACHTSDELEN",
        "ONBEDEKTE_MANNELIJKE_GESLACHTSDELEN",
    ), strict=True)),
    "SV": dict(zip(CLASSES, (
        "KVINNLIGT_ANSIKTE", "MANLIGT_ANSIKTE", "TÄCKT_MAGE", "BLOTTAD_MAGE",
        "TÄCKTA_ARMHÅLOR", "BLOTTADE_ARMHÅLOR", "TÄCKTA_FÖTTER", "BLOTTADE_FÖTTER",
        "TÄCKTA_SKINKOR", "BLOTTADE_SKINKOR", "TÄCKT_ANUS", "BLOTTAD_ANUS",
        "TÄCKT_KVINNOBRÖST", "BLOTTAT_KVINNOBRÖST", "BLOTTAT_MANSBRÖST",
        "TÄCKT_KVINNLIGT_KÖNSORGAN", "BLOTTAT_KVINNLIGT_KÖNSORGAN", "BLOTTAT_MANLIGT_KÖNSORGAN",
    ), strict=True)),
}
_CANONICAL = {name: key for data in _LABELS.values() for key, name in data.items()}


def localized_class(label, language):
    key = _CANONICAL.get(label.upper(), label.upper())
    if key not in CLASSES:
        return label
    return _LABELS.get(language.upper(), _LABELS["EN"])[key]


def translate_classes(expression, language):
    # Called only on resolved class fields. Leave references and other text intact.
    from .boolean_expression import localized_operator

    def translate(match):
        term = match[0]
        if term.upper() in OPERATORS:
            return localized_operator(term, language)
        return localized_class(term, language)

    return re.sub(r"(?<![%\w])\w+", translate, EXCLUSIVE_OR.sub("XOR", expression))


_TERMS = re.compile(r"[()]|[^()\s]+")
_FILTER_BLOCKS = {name for field in ("FILE", "WHERE") for name in spellings(field, ATTRIBUTES)[0]}


def class_suggestions(prefix, language="FR"):
    """Return the editable word, valid continuations and whether the field may end."""
    terms = _TERMS.findall(re.sub(r"""[\[\],'"]""", " ", prefix))
    fragment = terms.pop() if terms and not prefix[-1].isspace() and terms[-1] not in "()" else ""
    previous = terms[-1].upper() if terms else "("
    if previous in XOR_SUFFIXES and len(terms) >= 2 and terms[-2].upper() == "OU":
        previous = "XOR"
    operand = previous == "(" or previous in OPERATORS
    if operand:
        used = {localized_class(term.upper(), "EN") for term in terms}
        choices = [localized_class(name, language) for name in CLASSES if name not in used]
        if (fragment and language in {"FR", "EN"}
                and not any(name.startswith(fragment.upper()) for name in choices)):
            other = "EN" if language == "FR" else "FR"
            choices.extend(localized_class(name, other) for name in CLASSES if name not in used)
        if OPERATORS.get(previous) != "SANS":
            choices[2:2] = operator_choices(language, unary=True)
        if previous == "OU" and language == "FR":
            choices.extend(XOR_SUFFIXES)
    else:
        choices = operator_choices(language, fragment)
    matches = tuple(name for name in choices if name.startswith(fragment.upper()))
    return fragment, matches, not operand and terms.count("(") == terms.count(")")


def read_class_value(tokens, index, source, *, partial=False):
    """Stop at the next parameter, preserving single values and legacy lists."""
    start = index
    if tokens[start].kind not in {"word", "string", "["}:
        return read_value(tokens, index, source, enum_constants=True)
    first_end = None
    operand = True
    while index < len(tokens):
        token = tokens[index]
        if token.kind == "[" and operand:
            try:
                value, index = read_value(tokens, index, source, enum_constants=True)
            except CommandSyntaxError:
                if partial:
                    return None, len(tokens)  # The user is still editing the list.
                raise
            operand = False
        elif token.kind in {"word", "string"}:
            # Keep the next block intact even when the previous operator lacks its operand.
            if index > start and (token.kind == "word" and token.value.upper() in _FILTER_BLOCKS
                                  or index + 1 < len(tokens) and tokens[index + 1].kind == "="):
                break
            terms = _TERMS.findall(token.value.upper())
            if not operand and (not terms or terms[0] not in OPERATORS and terms[0] != ")"):
                break
            value = token.value
            operand = bool(terms and (terms[-1] in OPERATORS or terms[-1] in XOR_SUFFIXES or terms[-1] == "("))
            index += 1
        else:
            break
        if first_end is None:
            first_end = index
    if index == first_end:
        return value, index
    return source[tokens[start].start:tokens[index - 1].end], index


@dataclass(frozen=True, slots=True)
class ClassFilter:
    """A leaf names a detection. A group applies to all detections of one image."""
    name: str
    children: tuple[ClassFilter, ...] = ()

    def matches(self, labels: Set[str]) -> bool:
        if self.name == "ET":
            return all(child.matches(labels) for child in self.children)
        if self.name == "OU":
            return any(child.matches(labels) for child in self.children)
        if self.name == "XOR":
            # One matching operand across the whole chain, including runs of three or more.
            return sum(child.matches(labels) for child in self.children) == 1
        if self.name == "SANS":
            return not self.children[0].matches(labels)
        return self.name in labels

    def included(self, negative=False):
        if not self.children and not negative:
            yield self.name
        for child in self.children:
            yield from child.included(not negative if self.name == "SANS" else negative)


def _class(label):
    label = localized_class(label, "EN")
    if label not in CLASSES:
        raise ValueError(f"Classe NudeNet inconnue : {label}. Classes disponibles : " +
                         ", ".join(f"{alias} ({key})" for key, alias in _FRENCH.items()))
    return ClassFilter(label)


def _group(operator, children):
    return children[0] if len(children) == 1 and operator != "SANS" else ClassFilter(operator, tuple(children))


def _one_of(values):
    if not isinstance(values, list) or not values or not all(isinstance(item, str) and item.strip() for item in values):
        raise ValueError(".CLASSE attend une classe NudeNet ou une liste non vide de classes")
    return _group("OU", [_class(item.strip().upper()) for item in values])


def _terms(source):
    """A bracketed list acts like a parenthesized inclusive OR."""
    tokens = lex_words(source)
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.kind == "[":
            values, index = read_value(tokens, index, source, enum_constants=True)
            yield _one_of(values)
            continue
        if token.kind not in {"word", "string"} or not token.value.strip():
            raise ValueError(".CLASSE : classe ou opérateur NudeNet attendu")
        if token.kind == "string" and "," in token.value:
            yield _one_of(token.value.split(","))
        else:
            for term in _TERMS.findall(token.value.upper()):
                yield (OPERATORS.get(term, term) if term in OPERATORS or term in "()" else _class(term))
        index += 1


def class_filter(raw) -> ClassFilter:
    """Lists and comma-separated names retain their original inclusive OR semantics."""
    if isinstance(raw, str):
        if "," in raw and not any(mark in raw for mark in ("[", '"', "'")):
            return _one_of(raw.split(","))
        return BooleanParser(_terms(EXCLUSIVE_OR.sub("XOR", raw)), _group, ".CLASSE",
                             "une classe NudeNet est attendue").parse()
    return _one_of(raw)
