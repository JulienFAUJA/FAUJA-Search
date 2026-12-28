# SPDX-License-Identifier: MPL-2.0
"""Réductions numériques du langage FAUJA, indépendantes de l'interface."""

from __future__ import annotations

import ast
import math


NUMERIC_VERBS = frozenset({"SUM", "AVG", "MIN", "MAX"})


def numeric_list(raw: object) -> list[int | float]:
    """N'accepte que des listes de nombres finis, pas les booléens."""
    if isinstance(raw, str):
        try:
            raw = ast.literal_eval(raw)
        except (SyntaxError, ValueError, TypeError) as error:
            raise ValueError(".LIST exige une liste de nombres") from error
    if not isinstance(raw, list):
        raise ValueError(".LIST exige une liste de nombres")
    if any(type(value) not in {int, float} or
           (type(value) is float and not math.isfinite(value)) for value in raw):
        raise ValueError(".LIST accepte uniquement des nombres finis")
    return raw


def calculate(verb: str, raw: object) -> int | float:
    values = numeric_list(raw)
    if verb == "SUM":
        try:
            return math.fsum(values) if any(type(value) is float for value in values) else sum(values)
        except OverflowError as error:
            raise ValueError("résultat numérique hors limites") from error
    if not values:
        raise ValueError(f"{verb} exige une liste non vide")
    if verb == "AVG":
        try:
            return math.fsum(values) / len(values)
        except OverflowError as error:
            raise ValueError("résultat numérique hors limites") from error
    if verb == "MIN":
        return min(values)
    if verb == "MAX":
        return max(values)
    raise ValueError(f"calcul inconnu : {verb}")
