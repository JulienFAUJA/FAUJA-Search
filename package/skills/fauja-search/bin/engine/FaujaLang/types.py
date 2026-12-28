# SPDX-License-Identifier: MPL-2.0
"""Nominal value types shared by FAUJA's language and interface layers.

These types describe what a value means. They do not inspect files or perform
conversions between a resource and its textual path.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Mapping


COMMON_FILE_EXTENSIONS = ("JPG", "PNG", "MP4", "AVI", "MP3", "MOV", "TXT", "JSON")


TYPE_PARENTS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "ANY": (),
    "STRING": (),
    "PATH": ("STRING",),
    "FILEPATH": ("PATH",),
    "FOLDERPATH": ("PATH",),
    "EXT": ("STRING",),
    "NUDENET_CLASS": ("STRING",),
    "FILEKIND": ("STRING",),
    "DATE": (),
    "TAILLE": (),
    "DIMENSIONS": (),
    "NUMBER": (),
    "INTEGER": ("NUMBER",),
    "BOOLEAN": (),
    "ARRAY": (),
    "OBJECT": (),
    "FICHIER": (),
    "DOSSIER": (),
    "MEDIA": ("FICHIER",),
    "IMAGE": ("MEDIA",),
    "VIDEO": ("MEDIA",),
    "AUDIO": ("MEDIA",),
    "PDF": ("FICHIER",),
})

_ALIASES = {
    "TEXT": "STRING", "TEXTE": "STRING", "STR": "STRING",
    "FOLDER": "DOSSIER", "FILE": "FICHIER", "SIZE": "TAILLE",
    "DATETIME": "DATE", "FILE_KIND": "FILEKIND",
    "INT": "INTEGER", "FLOAT": "NUMBER", "BOOL": "BOOLEAN",
    "LIST": "ARRAY", "LISTE": "ARRAY", "DICT": "OBJECT",
}


def normalize_type(type_name: str | None) -> str:
    """Normalize known aliases while preserving an unknown provider type."""
    if not type_name or not isinstance(type_name, str):
        return "ANY"
    name = type_name.strip().removesuffix("?").upper()
    return _ALIASES.get(name, name) if name else "ANY"


_RESULT_TYPES = {
    "STRING": (str,), "NUMBER": (int, float, Decimal), "INTEGER": (int,),
    "ARRAY": (list,), "BOOLEAN": (bool,), "OBJECT": (dict,),
}


def result_type(name: str) -> str:
    """Only assert concrete JSON values, never infer paths from strings."""
    if not isinstance(name, str) or not name.strip() or name.strip().endswith("?"):
        raise ValueError("Type de retour obligatoire après RETURN_TYPE")
    normalized = normalize_type({"NOMBRE": "NUMBER", "BOOLEEN": "BOOLEAN",
                                 "ENTIER": "INTEGER", "OBJET": "OBJECT"}.get(name.strip().upper(), name))
    if normalized != "ANY" and normalized not in _RESULT_TYPES:
        raise ValueError(f"Type de retour inconnu : {name}")
    return normalized


def check_result(value, expected: str):
    if expected != "ANY" and type(value) not in _RESULT_TYPES[expected]:
        raise ValueError(f"Retour incompatible avec {expected} ({type(value).__name__})")
    return value


def is_assignable(actual_type: str, expected_type: str) -> bool:
    """Whether a value can be used where an attribute expects a type."""
    actual = normalize_type(actual_type)
    expected = normalize_type(expected_type)
    if expected == "ANY" or actual == expected:
        return True
    if actual == "ANY":
        return False
    pending = list(TYPE_PARENTS.get(actual, ()))
    visited: set[str] = set()
    while pending:
        parent = pending.pop()
        if parent == expected:
            return True
        if parent not in visited:
            visited.add(parent)
            pending.extend(TYPE_PARENTS.get(parent, ()))
    return False


_SIZE_UNITS = {"octet": 1, "Ko": 1024, "Mo": 1024**2,
               "Go": 1024**3, "To": 1024**4}


@dataclass(frozen=True, slots=True)
class SizeValue:
    """Exact byte count and a preferred unit for display.

    FAUJA's current numeric SIZE fields accept the canonical byte count.
    """

    byte_count: int
    unit: str = "octet"

    def __post_init__(self) -> None:
        if isinstance(self.byte_count, bool) or not isinstance(self.byte_count, int):
            raise TypeError("la taille en octets doit être un entier")
        if self.byte_count < 0:
            raise ValueError("la taille ne peut pas être négative")
        if self.unit not in _SIZE_UNITS:
            raise ValueError(f"unité de taille inconnue : {self.unit}")

    @classmethod
    def from_quantity(cls, quantity: int, unit: str) -> SizeValue:
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise TypeError("la quantité doit être un entier")
        if unit not in _SIZE_UNITS:
            raise ValueError(f"unité de taille inconnue : {unit}")
        return cls(quantity * _SIZE_UNITS[unit], unit)

    def quantity_in(self, unit: str) -> Decimal:
        if unit not in _SIZE_UNITS:
            raise ValueError(f"unité de taille inconnue : {unit}")
        return Decimal(self.byte_count) / _SIZE_UNITS[unit]

    def script_text(self) -> str:
        return str(self.byte_count)


@dataclass(frozen=True, slots=True)
class DimensionsValue:
    """Positive image width and height in pixels."""

    width: int
    height: int

    def __post_init__(self) -> None:
        for name, value in (("largeur", self.width), ("hauteur", self.height)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} doit être un entier")
            if value <= 0:
                raise ValueError(f"{name} doit être positive")

    def script_components(self) -> dict[str, str]:
        return {"WIDTH": str(self.width), "HEIGHT": str(self.height)}

    def display_text(self) -> str:
        return f"{self.width} × {self.height} px"
