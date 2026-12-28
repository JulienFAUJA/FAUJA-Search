# SPDX-License-Identifier: MPL-2.0
"""Languages shared by the interpreter, editors, setup and extension manifests."""

from __future__ import annotations

# ISO 639-1. The first two languages are the reference texts for contributors.
LANGUAGES = {
    "FR": "Français",
    "EN": "English",
    "JA": "日本語",
    "ES": "Español",
    "NL": "Nederlands",
    "SV": "Svenska",
}
PARTIAL_LANGUAGES = frozenset({"JA"})
REFERENCE_LANGUAGES = ("FR", "EN")
ADDITIONAL_LANGUAGES = tuple(code for code in LANGUAGES if code not in REFERENCE_LANGUAGES)


def language_label(code, partial):
    """Distinguish a language under community review from a missing menu resource."""
    name = LANGUAGES[code]
    return f"{name} · {partial}" if code in PARTIAL_LANGUAGES else name


def language_code(locale, default="EN"):
    """Match both saved codes and system locale names, e.g. es-MX and nl_BE."""
    code = str(locale).replace("-", "_").partition("_")[0].upper()
    return code if code in LANGUAGES else default


def check_language(code):
    code = str(code).upper()
    if code not in LANGUAGES:
        raise ValueError("Langues disponibles · " + ", ".join(LANGUAGES))
    return code


def localized(pairs, language, default=""):
    """Use a real translation if available. A fallback never fills a missing field."""
    data = dict(pairs)
    return data.get(language) or data.get("EN") or data.get("FR") or default


def reference_spellings(definition):
    """Spellings supported by existing reference publications and pretrained corpora."""
    return [name for i, name in enumerate(definition.names)
            if i >= len(definition.languages) or definition.languages[i] not in ADDITIONAL_LANGUAGES]


def display_spelling(definition, language):
    """Several languages may share a spelling even though the parser indexes it once."""
    for code, label in getattr(definition, "translated_names", ()):
        if code == language:
            return label
    for name, code in zip(definition.names, definition.languages):
        if code == language:
            return name
    if (language in REFERENCE_LANGUAGES and getattr(definition, "translated_names", ())
            and any(code in ADDITIONAL_LANGUAGES for code, _ in definition.translated_names)
            and definition.canonical in definition.names):
        return definition.canonical
    return None


SUBJECTS = {
    "PERSONNE": {"FR": "PERSONNE", "EN": "PERSON", "JA": "人物", "ES": "PERSONA", "NL": "PERSOON", "SV": "PERSON"},
    "VISAGES": {"FR": "VISAGES", "EN": "FACES", "JA": "顔", "ES": "ROSTROS", "NL": "GEZICHTEN", "SV": "ANSIKTEN"},
}


def subject(value, language):
    for key, names in SUBJECTS.items():
        if value.upper() in names.values():
            return key, names.get(language, names["EN"])
    return None
