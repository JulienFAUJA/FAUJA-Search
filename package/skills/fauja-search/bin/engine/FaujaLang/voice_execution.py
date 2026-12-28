# SPDX-License-Identifier: MPL-2.0
"""Own the local voice profile for the duration of a script execution."""

from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import cache


_open_profile: ContextVar[Callable | None] = ContextVar("script_voice_profile", default=None)


@contextmanager
def script_voice_scope(provide=None):
    if _open_profile.get() is not None:
        yield  # Nested functions and script branches use their caller's profile.
        return

    with ExitStack() as resources:
        @cache
        def open_profile():
            if provide is not None and (commands := provide()) is not None:
                return commands  # Borrowed from the UI, which owns its lifetime.
            from fauja.voice_commands import voice_profile

            return resources.enter_context(voice_profile())

        token = _open_profile.set(open_profile)
        try:
            yield
        finally:
            _open_profile.reset(token)


def script_voice_commands(configured):
    if configured is not None:
        return configured
    open_profile = _open_profile.get()
    assert open_profile is not None, "Missing script voice scope"
    return open_profile()
