# SPDX-License-Identifier: MPL-2.0
"""Recherche de mots par distance physique entre les touches du clavier."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
import sys
from typing import Iterable
from unicodedata import combining, normalize


MAX_LETTERS = 50
RADIUS = 20.0
_BASIC_KEYS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
_AZERTY_ROWS = (("AZERTYUIOP", 1.0), ("QSDFGHJKLM", 1.5), ("WXCVBN", 2.0))
_ROWS = {
    "azerty": _AZERTY_ROWS,
    "azerty-standard": _AZERTY_ROWS,
    "qwerty": (("QWERTYUIOP", 1.0), ("ASDFGHJKL", 1.5), ("ZXCVBNM", 2.0)),
}


def _base_key(letter: str) -> str:
    key = letter.upper()
    if key.isascii():
        return key
    parts = normalize("NFD", key)
    if len(parts) > 1 and all(combining(mark) for mark in parts[1:]):
        return parts[0]
    return key


def supports_keyboard_word(word: str) -> bool:
    return 0 < len(word) <= MAX_LETTERS and all(_base_key(letter) in _BASIC_KEYS for letter in word)


def _current_layout() -> str:
    """Lire la disposition du clavier de la fenêtre active sous Windows."""
    if sys.platform != "win32":
        raise ValueError("détection du clavier actuel disponible seulement sous Windows")
    from ctypes import POINTER, windll
    from ctypes.wintypes import DWORD, HKL, HWND

    user32 = windll.user32
    foreground = user32.GetForegroundWindow
    foreground.restype = HWND
    window_thread = user32.GetWindowThreadProcessId
    window_thread.argtypes = (HWND, POINTER(DWORD))
    window_thread.restype = DWORD
    keyboard_layout = user32.GetKeyboardLayout
    keyboard_layout.argtypes = (DWORD,)
    keyboard_layout.restype = HKL
    active = keyboard_layout(window_thread(foreground(), None)) or 0
    handle = active & 0xFFFFFFFF
    language = handle & 0xFFFF
    layout_id = handle >> 16
    if language == 0x040C:
        if layout_id in {0, 0x040C}:
            return "azerty"
        if _is_standard_azerty(user32, active):
            return "azerty-standard"
    if language in {0x0409, 0x0809} and layout_id in {0, language}:
        return "qwerty"
    raise ValueError(f"disposition active non prise en charge : {handle:#010x}")


def _is_standard_azerty(user32, layout) -> bool:
    from ctypes import POINTER, c_int, create_unicode_buffer
    from ctypes.wintypes import BYTE, HKL, LPWSTR, UINT

    map_key = user32.MapVirtualKeyExW
    map_key.argtypes = (UINT, UINT, HKL)
    map_key.restype = UINT
    translate = user32.ToUnicodeEx
    translate.argtypes = (UINT, UINT, POINTER(BYTE), LPWSTR, c_int, UINT, HKL)
    translate.restype = c_int
    key_state = (BYTE * 256)()
    text = create_unicode_buffer(4)
    for scan_code, expected in ((0x02, "à"), (0x03, "é"), (0x04, "è"), (0x05, "ê")):
        key = map_key(scan_code, 3, layout)  # MAPVK_VSC_TO_VK_EX.
        # Bit 2 prevents changing the active dead-key state.
        if not key or translate(key, scan_code, key_state, text, len(text), 4, layout) != 1 or text[0] != expected:
            return False
    return True


def resolve_layout(name: str) -> str:
    """Résoudre le profil physique à employer pour une recherche."""
    resolved = _current_layout() if name.lower() == "current" else name.lower()
    if resolved not in _ROWS:
        raise ValueError(f"disposition inconnue : {name}")
    return resolved


@dataclass(frozen=True)
class KeyboardGeometry:
    """Coordonnées des touches, avec Échap à l'origine et norme uniforme."""

    positions: dict[str, tuple[float, float]]
    radius: float = RADIUS

    @classmethod
    def from_layout(cls, name: str) -> "KeyboardGeometry":
        name = resolve_layout(name)
        rows = _ROWS[name]
        positions = {letter: (start + column, float(row + 1))
                     for row, (letters, start) in enumerate(rows)
                     for column, letter in enumerate(letters)}
        positions.update({digit: (float(column + 2), 0.0)
                          for column, digit in enumerate("1234567890")})
        positions["_"] = (12.0, 0.0) if name == "qwerty" else positions["8"]
        if name == "azerty":
            positions.update({letter: positions[digit] for letter, digit in zip("ÉÈÇÀ", "2790")})
            positions["Ù"] = (11.5, 2.0)
        elif name == "azerty-standard":
            positions.update({letter: positions[key] for letter, key in zip("ÀÉÈÊÇÙ", "1234CY")})
        return cls(positions)

    @classmethod
    def azerty(cls) -> "KeyboardGeometry":
        return cls.from_layout("azerty")

    def vector(self, letter: str) -> tuple[float, float, float]:
        key = letter.upper()
        try:
            x, y = self.positions[key if key in self.positions else _base_key(letter)]
        except KeyError as error:
            raise ValueError(f"touche inconnue : {letter}") from error
        remainder = self.radius * self.radius - x * x - y * y
        if remainder <= 0:
            raise ValueError("rayon insuffisant pour la géométrie du clavier")
        return x, y, sqrt(remainder)

    def embed(self, word: str) -> list[float]:
        if not word or len(word) > MAX_LETTERS:
            raise ValueError(f"un mot doit contenir entre 1 et {MAX_LETTERS} lettres")
        vector = [coordinate for letter in word for coordinate in self.vector(letter)]
        vector.extend([0.0] * (3 * (MAX_LETTERS - len(word))))
        return vector


def _text_only(word):
    return len(word) <= MAX_LETTERS and word.isidentifier() and not supports_keyboard_word(word)


class EuclideanWriting:
    """Index L2 des touches connues et recherche textuelle des autres écritures."""

    dimension = MAX_LETTERS * 3

    def __init__(self, words: Iterable[str] | None = None, *, layout: str = "azerty",
                 prefixes: bool = False):
        from softhub_sdk.faiss_index import FaissIdIndex

        if words is None:
            from .catalog import Catalog
            words = Catalog().all_spellings()
        self.keyboard = KeyboardGeometry.from_layout(layout)
        self.words = tuple(dict.fromkeys(part for word in words for part in word.split(".")))
        if not self.words:
            raise ValueError("le vocabulaire est vide")
        rows, vectors, text_words = [], [], []
        self._exact = {}
        for index, word in enumerate(self.words):
            # For physical prefix searches keep the same tie order as the compact
            # completion index. Whole words and IME input prefer the exact spelling.
            textual = _text_only(word)
            if not prefixes or textual:
                self._exact.setdefault(word.casefold(), index)
            # Invalid punctuation and oversized input still require validation.
            if textual:
                text_words.append(index)
                continue
            for length in (range(1, len(word) + 1) if prefixes else (len(word),)):
                vectors.append(self.keyboard.embed(word[:length]))
                rows.append(index)
        self._text_words = tuple(text_words)
        self.row_words = tuple(rows)
        self.index = FaissIdIndex(self.dimension, "l2")
        if vectors:
            self.index.replace(vectors, range(len(vectors)))
        self.prefixes = prefixes

    def suggest(self, typed: str, *, limit: int = 5) -> list[dict]:
        """Renvoyer les mots les plus proches et leur distance euclidienne."""
        if not isinstance(typed, str):
            raise ValueError("la frappe doit être un mot")
        if not typed or limit <= 0:
            return []
        key = typed.casefold()
        exact = self._exact.get(key)
        matches = [exact] if exact is not None else []
        if self.prefixes:
            matches.extend(index for index in self._text_words
                           if index != exact and self.words[index].casefold().startswith(key))
        suggestions = [{"word": self.words[index], "distance": 0.0} for index in matches[:limit]]
        if len(suggestions) == limit or _text_only(typed):
            return suggestions
        query = self.keyboard.embed(typed)
        if not self.row_words:
            return suggestions
        hits = self.index.search(query, self.index.count if self.prefixes else limit)
        seen = set(matches)
        for hit in hits:
            word_index = self.row_words[hit.row_id]
            if word_index in seen:
                continue
            seen.add(word_index)
            suggestions.append({"word": self.words[word_index],
                                "distance": sqrt(max(0.0, hit.distance))})
            if len(suggestions) == limit:
                break
        return suggestions
