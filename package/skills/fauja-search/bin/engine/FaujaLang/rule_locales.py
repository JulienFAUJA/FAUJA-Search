# SPDX-License-Identifier: MPL-2.0
"""Localized rule syntax, restricted to names declared in each context."""
from __future__ import annotations

from .keyword_locales import ATTRIBUTE_NAMES

_CODES = ("FR", "EN", "ES", "JA", "NL", "SV")


def _words(row):
    return dict(zip(_CODES, row.split(), strict=True))


# Only these paths are structural. A fact name or a software alias is user data.
_NESTED = {
    ("CONNAISSANCES", "SOURCE"): {
        "LOGICIEL": _words("LOGICIEL SOFTWARE APLICACIÓN ソフトウェア SOFTWARE PROGRAM"),
        "ALIAS": _words("ALIAS ALIAS ALIAS 別名 ALIAS ALIAS"),
    },
    ("ASSOCIATION", "CRITERE"): {
        "MEME_INSTANT": _words("MEME_INSTANT SAME_TIME MISMO_INSTANTE 同じ時刻 ZELFDE_MOMENT SAMMA_TIDPUNKT"),
    },
}
_WORDS = {
    "ON_DEMAND": _words("A_LA_DEMANDE ON_DEMAND BAJO_DEMANDA 必要時 OP_AANVRAAG PÅ_BEGÄRAN"),
    "EXCLUSIVE": _words("EXCLUSIVE EXCLUSIVE EXCLUSIVA 排他的 EXCLUSIEF EXKLUSIV"),
    "MULTIPLE": _words("MULTIPLE MULTIPLE MÚLTIPLE 複数 MEERVOUDIG FLERA"),
    "VRAI": _words("VRAI TRUE VERDADERO 真 WAAR SANT"),
    "FAUX": _words("FAUX FALSE FALSO 偽 ONWAAR FALSKT"),
    **{key: dict(ATTRIBUTE_NAMES[key]) for key in ("SCRIPT", "SESSION", "SI_AMBIGUITE", "DECISION_MAKER")},
}
_OPTIONS = {
    ("MOTEUR_REGLES", "EVALUATION"): ("ON_DEMAND",),
    ("DECISION", "TYPE"): ("EXCLUSIVE", "MULTIPLE"),
    ("ARBITRAGE", "MOTEUR"): ("DECISION_MAKER",),
    ("ARBITRAGE", "MODE"): ("SI_AMBIGUITE",),
}
_FLAGS = ("VRAI", "FAUX")


def nested_name(verb, parent, keyword, language=None):
    for canonical, words in _NESTED.get((verb, parent), {}).items():
        if keyword == canonical or keyword in words.values():
            return words[language] if language else canonical
    return None if language else keyword


def rule_option(verb, path, value, language=None):
    if not isinstance(value, str):
        return None
    if path == ("LIFETIME",):
        keys = ("SCRIPT", "SESSION")
    elif ((path == ("CRITERE", "MEME_INSTANT") and verb == "ASSOCIATION")
          or (verb in {"DEDUIRE", "EXPLIQUER", "REGLE", "RULE", "INFER", "EXPLAIN"} and "." in path[-1])):
        keys = _FLAGS
    elif len(path) == 1:
        keys = _OPTIONS.get((verb, path[0]), ())
    else:
        return None
    for name in keys:
        words = _WORDS[name]
        if value.upper() == name or value.upper() in words.values():
            return name, words[language] if language else name
    return None
