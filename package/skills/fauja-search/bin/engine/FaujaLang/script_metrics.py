# SPDX-License-Identifier: MPL-2.0
"""Mesures par exécution, indépendantes entre sessions et threads."""
from contextvars import ContextVar
from time import perf_counter_ns

active = ContextVar("fauja_profile", default=None)


def measured(instructions, origin):
    rows = active.get()
    if rows is None:
        return instructions
    return _iterate(instructions, origin, rows)


def _iterate(instructions, origin, rows):
    for item in instructions:
        row = {"ligne": item.line, "verbe": item.verb}
        if origin:
            row["fichier"] = origin(item.line).name
        rows.append(row)
        start = perf_counter_ns()
        try:
            yield item
        finally:
            row["ns"] = perf_counter_ns() - start
