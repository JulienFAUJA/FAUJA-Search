# SPDX-License-Identifier: MPL-2.0
"""Shared bounded boolean grammar. Consumers supply typed leaves and group nodes."""
import re


XOR_SHORTCUTS = ("XOR", "OUX", "XOU", "OUEX")
XOR_SUFFIXES = ("EX", "EXCLUSIF")
EXCLUSIVE_OR = re.compile(r"\bOU\s+EX(?:CLUSIF)?\b", re.IGNORECASE)
OPERATORS = {"DIFFERENT_DE": "SANS", "ET": "ET", "OU": "OU", "SANS": "SANS", "AND": "ET", "OR": "OU", "WITHOUT": "SANS",
              **dict.fromkeys(XOR_SHORTCUTS, "XOR")}


_WORDS = {
    "FR": ("ET", "OU", "XOR", "SANS"),
    "EN": ("AND", "OR", "XOR", "WITHOUT"),
    "ES": ("Y", "O", "XOR", "SIN"),
    "JA": ("かつ", "または", "XOR", "除外"),
    "NL": ("EN", "OF", "XOR", "ZONDER"),
    "SV": ("OCH", "ELLER", "XOR", "UTAN"),
}
for _localized in _WORDS.values():
    OPERATORS.update(zip(_localized, _WORDS["FR"], strict=True))


def localized_operator(word, language):
    index = _WORDS["FR"].index(OPERATORS[word.upper()])
    return _WORDS.get(language, _WORDS["EN"])[index]


def operator_choices(language, fragment="", *, unary=False):
    if language in _WORDS and language != "FR":
        return _WORDS[language][-1:] if unary else _WORDS[language]
    options = ("SANS", "DIFFERENT_DE")
    if not unary:
        options = ("ET", "OU", "XOR", *options)
        if fragment:
            options += (*XOR_SHORTCUTS[1:], "OU EXCLUSIF")
    return options


class BooleanParser:
    """Precedence from highest to lowest: unary SANS, ET / infix SANS, XOR, OU."""

    def __init__(self, terms, group, label, operand):
        self.terms = iter(terms)
        self.group = group
        self.label = label
        self.operand = operand
        self.token = next(self.terms, None)

    def take(self, expected):
        if self.token != expected:
            return False
        self.token = next(self.terms, None)
        return True

    def parse(self):
        result = self._union(0)
        if self.token is not None:
            raise ValueError(f"{self.label} : opérateur ET, OU, XOR ou SANS attendu avant {self.token}")
        return result

    def _union(self, depth):
        alternatives = [self._exclusive(depth)]
        while self.take("OU"):
            alternatives.append(self._exclusive(depth))
        return self.group("OU", alternatives)

    def _exclusive(self, depth):
        alternatives = [self._intersection(depth)]
        while self.take("XOR"):
            alternatives.append(self._intersection(depth))
        return self.group("XOR", alternatives)

    def _intersection(self, depth):
        required = [self._operand(depth)]
        while self.take("ET") or self.token == "SANS":
            required.append(self._operand(depth))
        return self.group("ET", required)

    def _operand(self, depth):
        excluded = self.take("SANS")
        if self.take("("):
            if depth >= 32:
                raise ValueError(f"{self.label} : trop de parenthèses imbriquées")
            value = self._union(depth + 1)
            if not self.take(")"):
                raise ValueError(f"{self.label} : parenthèse fermante attendue")
        else:
            if self.token in (None, "ET", "OU", "XOR", "SANS", ")"):
                raise ValueError(f"{self.label} : {self.operand} à cet endroit")
            value = self.token
            self.token = next(self.terms, None)
        return self.group("SANS", (value,)) if excluded else value
