# SPDX-License-Identifier: MPL-2.0
"""Discover the cloned voice names shared by scripts and Modux."""

from .environment import load_environment


def cloned_voice_names(directory=None):
    if directory is None:
        from .voice_paths import voice_folder
        directory = voice_folder(load_environment().root("snippets"))
    return tuple(sorted(path.stem.removeprefix("voice_")
                        for path in directory.glob("voice_*.pt") if path.is_file()))


def voice_options(_prefix, context):
    names = cloned_voice_names()
    return (*names, "TOUTES_LES_VOIX") if context.get("conversion_voice") else names
