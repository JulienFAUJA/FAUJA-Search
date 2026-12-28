# SPDX-License-Identifier: MPL-2.0
"""Opérations de valeur et d'attente sans dépendance Qt."""

from __future__ import annotations

import ast
import math
from threading import Event
from time import sleep

from .core import ExecutionCancelled


def length_of(value: object, *, quoted: bool = False) -> int:
    """Compte les caractères d'un texte ou les éléments d'une liste."""
    if isinstance(value, str) and not quoted and value.lstrip().startswith("["):
        try:
            value = ast.literal_eval(value)
        except (SyntaxError, ValueError, TypeError) as error:
            raise ValueError(".VALUE exige un texte ou une liste valide") from error
    if not isinstance(value, (str, list)):
        raise ValueError(".VALUE exige un texte ou une liste")
    return len(value)


def duration_seconds(value: object) -> float:
    """Accepte une durée finie de zéro à une journée."""
    if isinstance(value, bool):
        raise ValueError(".DURATION exige des secondes entre 0 et 86400")
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(".DURATION exige des secondes entre 0 et 86400") from error
    if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
        raise ValueError(".DURATION exige des secondes entre 0 et 86400")
    return seconds


def wait_seconds(value: object, cancel_event: Event | None = None) -> float:
    seconds = duration_seconds(value)
    if cancel_event is None:
        sleep(seconds)
    elif cancel_event.wait(seconds):
        raise ExecutionCancelled("Exécution annulée")
    return seconds
