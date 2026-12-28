# SPDX-License-Identifier: MPL-2.0
"""Search projection v2. The return mode and the transport are independent."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Callable, Iterable

from .return_values import ACTIVE_RESULT_FIELD_TYPES
from .types import DimensionsValue, SizeValue

VERSION = 2
AGGREGATES = {
    "EXISTE": "BOOLEAN", "NB_OCCURRENCES": "INTEGER", "NB_FICHIERS": "INTEGER",
    "NB_LIGNES_CORRESPONDANTES": "INTEGER", "FICHIERS": "ARRAY[FILEPATH]",
}
LOCATION = {"SOURCE": "FILEPATH", "LIGNE": "INTEGER", "COLONNE": "INTEGER"}
TEXT = {**LOCATION, "POSITION": "INTEGER", "VALEUR": "STRING", "GROUPES": "OBJECT",
        "CONTEXTE": "STRING"}
SYMBOL = {
    **LOCATION, "NOM": "STRING", "NOM_QUALIFIE": "STRING", "TYPE": "STRING",
    "LIGNE_DEBUT": "INTEGER", "LIGNE_FIN": "INTEGER", "NB_LIGNES": "INTEGER",
    "SIGNATURE": "STRING", "CORPS": "STRING", "DOCSTRING": "STRING",
    "DECORATEURS": "ARRAY[STRING]", "CLASSE_PARENTE": "STRING",
    "PARAMETRES": "ARRAY[STRING]", "ARGUMENTS": "ARRAY[OBJECT]", "RETURN_TYPE": "STRING",
    "IMPORTS": "ARRAY[STRING]", "REFERENCES": "ARRAY[OBJECT]",
}
FILE = {"SOURCE": "FILEPATH", **ACTIVE_RESULT_FIELD_TYPES}
# The order and names of these bits are the public, versioned C ABI.
NATIVE_BITS = {name: 1 << bit for bit, name in enumerate((
    "EXISTE", "NB_OCCURRENCES", "NB_FICHIERS", "NB_LIGNES_CORRESPONDANTES",
    "FICHIERS", "SOURCE", "LIGNE", "COLONNE", "POSITION", "VALEUR",
))}
FILE_AGGREGATES = {k: v for k, v in AGGREGATES.items() if k != "NB_LIGNES_CORRESPONDANTES"}
PROVIDERS = {"regex": {**AGGREGATES, **TEXT}, "code": {**AGGREGATES, **SYMBOL},
             "python_pattern": {**AGGREGATES, **SYMBOL, "VALEUR": "STRING"},
             "records": {"EXISTE": "BOOLEAN", "NB_OCCURRENCES": "INTEGER", "VALEUR": "ANY"},
             "files": {**FILE_AGGREGATES, **FILE}}


def relative_name(path, root: Path) -> str:
    """Format enumerated paths, with the full directory boundary on the hot path.

    This is not an access check. The CLI resolves and checks its roots before a
    provider is called. Retain pathlib semantics for different drive casing etc.
    """
    prefix = os.fspath(root).rstrip(os.sep) + os.sep
    text = os.fspath(path)
    if text.startswith(prefix):
        return text[len(prefix):].replace(os.sep, "/")
    return Path(path).relative_to(root).as_posix()


@dataclass(frozen=True)
class SearchReturn:
    """Ordered fields or one reduction. No script keywords are introduced."""
    fields: str | tuple[str, ...]
    limit: int | None = None
    first: bool = False
    max_bytes: int | None = None
    max_tokens: int | None = None
    count_tokens: Callable[[str], int] | None = field(default=None, repr=False)
    groups: tuple[str | int, ...] = ()
    context: int = 0
    diagnostics: bool = False

    def __post_init__(self):
        raw = (self.fields,) if isinstance(self.fields, str) else self.fields
        if not isinstance(raw, (tuple, list)) or not raw or any(not isinstance(f, str) for f in raw):
            raise ValueError("Champs de retour attendus")
        fields = tuple(key for f in raw for key in (
            ("SOURCE", "LIGNE") if f.strip().upper() == "EMPLACEMENT" else (f.strip().upper(),)))
        if not all(fields) or len(set(fields)) != len(fields):
            raise ValueError("Champ de retour vide ou répété")
        if len(fields) > 1 and (set(fields) & AGGREGATES.keys() or "CONTEXTE" in fields):
            raise ValueError("Une agrégation ou un contexte s’utilise seul")
        object.__setattr__(self, "fields", fields)
        for value in (self.limit, self.max_bytes, self.max_tokens, self.context):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Limite entière positive ou nulle attendue")
        if type(self.first) is not bool or type(self.diagnostics) is not bool:
            raise ValueError("Option booléenne attendue")
        if self.first and self.limit is not None:
            raise ValueError("Première correspondance et limite incompatibles")
        if self.aggregate and self.aggregate != "FICHIERS" and (self.first or self.limit is not None):
            raise ValueError("Un booléen ou un compte ne se tronque pas")
        if self.max_tokens is not None and not callable(self.count_tokens):
            raise ValueError("Le budget de tokens exige un compteur explicite")
        if self.context is None or (self.context and "CONTEXTE" not in fields):
            raise ValueError("Rayon réservé au contexte")
        if not isinstance(self.groups, (list, tuple)) or any(
                type(g) not in (int, str) or (g < 0 if type(g) is int else not g) for g in self.groups):
            raise ValueError("Captures invalides")
        if self.groups and ("GROUPES" not in fields or len(set(map(str, self.groups))) != len(self.groups)):
            raise ValueError("Captures incompatibles ou répétées")
        object.__setattr__(self, "groups", tuple(self.groups))

    @property
    def aggregate(self):
        return self.fields[0] if self.fields[0] in AGGREGATES else None

    @property
    def row_limit(self):
        return 1 if self.first else self.limit

    def require(self, provider: str):
        missing = [key for key in self.fields if key not in PROVIDERS[provider]]
        if missing:
            raise ValueError(f"Retour indisponible pour {provider} : {', '.join(missing)}")

    def fits(self, payload: bytes | bytearray) -> bool:
        if self.max_bytes is not None and len(payload) > self.max_bytes:
            return False
        if self.max_tokens is not None:
            count = self.count_tokens(payload.decode("utf-8"))
            if type(count) is not int or count < 0:
                raise ValueError("Compteur de tokens invalide")
            return count <= self.max_tokens
        return True


def _json_value(value):
    if isinstance(value, SizeValue):
        return value.byte_count
    if isinstance(value, DimensionsValue):
        return [value.width, value.height]
    raise TypeError(f"Valeur non sérialisable : {type(value).__name__}")


def compact(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                      default=_json_value).encode("utf-8")


@dataclass(frozen=True)
class SearchResult:
    value: object
    returned: int
    total: int | None
    truncated: bool
    backend: str = field(compare=False, repr=False)
    skipped: tuple[str, ...] = ()

    def compact(self) -> bytes:
        return compact(self.value)

    def status(self, diagnostics=False):
        status = {"returned": self.returned, "truncated": self.truncated}
        if self.total is not None:
            status["total"] = self.total
        if self.skipped:
            status["skipped"] = list(self.skipped)
        if diagnostics:
            status["backend"] = self.backend
        return status


def scalar(value, spec, backend):
    if (spec.max_bytes is not None or spec.max_tokens is not None) and not spec.fits(compact(value)):
        raise ValueError("Budget insuffisant pour la valeur scalaire")
    return SearchResult(value, 1, 1, False, backend)


def collect(rows: Iterable, spec: SearchReturn, backend: str, *, render=None) -> SearchResult:
    """One look-ahead proves truncation. Never cut a Unicode character or a JSON record."""
    values = []
    bounded = spec.max_bytes is not None or spec.max_tokens is not None
    if bounded and not spec.fits(b"[]"):
        raise ValueError("Budget insuffisant pour une liste vide")
    prefix = bytearray(b"[") if spec.max_tokens is not None else None
    size = 2
    for row in rows:
        if spec.limit is not None and len(values) >= spec.limit:
            return SearchResult(values, len(values), None, True, backend)
        if render is not None:
            row = render(row)
        if bounded:
            part = compact(row)
            size += len(part) + bool(values)
            if spec.max_bytes is not None and size > spec.max_bytes:
                return SearchResult(values, len(values), None, True, backend)
            if prefix is not None:
                # Token boundaries can span separators. Measure the actual JSON
                # prefix including ']', without serialising prior records again.
                if values:
                    prefix.extend(b",")
                prefix.extend(part)
                prefix.extend(b"]")
                if not spec.fits(prefix):
                    return SearchResult(values, len(values), None, True, backend)
                prefix.pop()
        values.append(row)
        if spec.first:
            return SearchResult(values, 1, None, False, backend)
    return SearchResult(values, len(values), len(values), False, backend)
