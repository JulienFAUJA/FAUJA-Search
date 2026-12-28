# SPDX-License-Identifier: MPL-2.0
"""Assemble des fichiers WAV PCM sans dépendance de terminal."""

import ast
from contextlib import ExitStack
from pathlib import Path
import wave


def wav_source_paths(sources):
    if isinstance(sources, str):
        try:
            sources = ast.literal_eval(sources)
        except (ValueError, SyntaxError):
            sources = None
    if not isinstance(sources, (list, tuple)) or len(sources) < 2 or not all(
            isinstance(source, str) and source.strip() for source in sources):
        raise ValueError("Indiquez au moins deux chemins WAV entre guillemets.")
    return sources


def wav_destination(destination):
    if not isinstance(destination, (str, Path)) or not str(destination).strip():
        raise ValueError("Indiquez la destination WAV.")
    path = Path(destination).expanduser()
    if path.suffix.casefold() != ".wav":
        raise ValueError("Indiquez une destination .wav.")
    return path


def concatenate_wav(sources, destination, *, base_dir=None, check_cancelled=lambda: None):
    from softhub_sdk.artifacts import publish_staged_file

    sources = wav_source_paths(sources)
    base = Path.cwd() if base_dir is None else Path(base_dir).expanduser().resolve()
    target = (base / wav_destination(destination)).absolute()
    if not target.parent.is_dir():
        raise ValueError("Indiquez une destination .wav dans un dossier existant.")
    if target.exists() or target.is_symlink():
        raise ValueError(f"La destination existe déjà · {target}")

    def write(staged):
        with ExitStack() as output:
            expected = None
            for source in sources:
                check_cancelled()
                path = base / Path(source).expanduser()
                if path.suffix.casefold() != ".wav":
                    raise ValueError(f"Un fichier WAV est attendu · {path}")
                try:
                    reader = wave.open(str(path), "rb")
                except (EOFError, wave.Error) as error:
                    raise ValueError(f"WAV PCM illisible · {path}") from error
                with reader:
                    parameters = reader.getparams()[:3]
                    if expected is None:
                        expected = parameters
                        writer = output.enter_context(wave.open(str(staged), "wb"))
                        writer.setparams((*expected, 0, "NONE", "PCM"))
                    elif parameters != expected:
                        raise ValueError(
                            f"Format PCM différent · {path} · Fréquence, canaux et résolution doivent correspondre."
                        )
                    frame_bytes = expected[0] * expected[1]
                    frames = 0
                    while block := reader.readframes(16384):
                        check_cancelled()
                        if len(block) % frame_bytes:
                            raise ValueError(f"WAV tronqué · {path}")
                        writer.writeframesraw(block)
                        frames += len(block) // frame_bytes
                    if frames != reader.getnframes():
                        raise ValueError(f"WAV tronqué · {path}")

    try:
        return publish_staged_file(target, write, check_cancelled=check_cancelled, overwrite=False)
    except (wave.Error, OverflowError) as error:
        raise ValueError(f"Le fichier WAV n’a pas pu être produit · {error}") from error
