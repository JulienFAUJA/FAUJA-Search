# SPDX-License-Identifier: MPL-2.0
"""Validate the options shared by the FAUJA and Modux reading commands."""

from dataclasses import dataclass
import json

from .command_words import MissingCommandField, lex_words, parse_words


READING_MODES = ("JOUER", "PREPARER", "AUTO", "BANQUE")
READING_SETTINGS = {"exaggeration": (0.2, 2.0), "cfg_weight": (0.0, 1.0)}
MODUX_PREPARE_FLAGS = frozenset({"preparer", "préparer"})
_MODUX_FLAGS = MODUX_PREPARE_FLAGS | {"auto", "banque"}


@dataclass(frozen=True)
class ReadingRequest:
    mode: str
    voice: str | None
    document: str | None
    settings: dict
    limit: int | None
    selector: str | None = None
    phrases: tuple[str, ...] | None = None
    coverage: str | None = None


def prepare_modux_reading(source):
    """Read the native Modux flags and validate them with the script modes."""
    from .value_expressions import ExpressionSource, compile_value

    flags = set()
    fields = {}
    parsed = parse_words("fauja " + source, allow_contexts=True)
    for argument in parsed.arguments:
        name = ".".join(argument.path).casefold()
        if name in _MODUX_FLAGS:
            if name in MODUX_PREPARE_FLAGS:
                name = "preparer"
            if name in flags or argument.value is not None:
                label = "AUTO" if name == "auto" else name
                raise ValueError(f"Le flag {label} s’ajoute une seule fois, sans valeur.")
            flags.add(name)
            continue
        if name == "limite":
            if "LIMIT" in fields or type(argument.value) is not int or argument.value < 1:
                raise ValueError("Indique un nombre entier positif avec limite=, une seule fois.")
            fields["LIMIT"] = argument.value
            continue
        if name not in READING_SETTINGS and name not in {"voix", "texte_a_lire", "lister_phrases", "couverture"}:
            raise ValueError(f"Paramètre inconnu · {name}")
        key = name.upper()
        if key in fields:
            raise ValueError(f"Paramètre répété · {name}")
        value = argument.value
        if isinstance(value, ExpressionSource):
            if key != "LISTER_PHRASES":
                raise ValueError(f"{name} n’accepte pas de condition")
            compile_value(value, "STRING")
        if name not in READING_SETTINGS:
            if value is None or isinstance(value, str) and not value.strip():
                raise MissingCommandField(name, source)
            if not isinstance(value, str):
                raise ValueError(f'Une valeur est attendue pour {name}="…".')
        fields[key] = value
    prepare, auto, bank = (name in flags for name in ("preparer", "auto", "banque"))
    if auto and (not prepare or bank):
        raise ValueError("Utilise LECTURE preparer AUTO avec un fichier texte.")
    if bank and not prepare:
        raise ValueError("Saisis LECTURE preparer banque, avec voix= si nécessaire.")
    fields["MODE"] = "BANQUE" if bank else "AUTO" if auto else "PREPARER" if prepare else "JOUER"
    if fields["MODE"] == "JOUER":
        fields.setdefault("VOIX", "PAR_DEFAUT")
    return prepare_reading(fields, source=source)


def portable_reading_command(source):
    """Represent native Modux flags using the existing exportable LECTURE fields."""
    head = source.split(maxsplit=1)
    if not head or head[0].casefold() != "lecture":
        return source
    tokens = lex_words(source)
    if not any(previous.kind != "=" and token.kind == "word" and token.value.casefold() in _MODUX_FLAGS
               for previous, token in zip(tokens, tokens[1:])):
        return source
    from .commands import _quoted_word

    request = prepare_modux_reading(source)
    words = ["LECTURE", f"MODE={_quoted_word(request.mode)}"]
    if request.voice is not None:
        words.append(f"VOIX={_quoted_word(request.voice)}")
    if request.document is not None:
        words.append(f"TEXTE_A_LIRE={_quoted_word(request.document)}")
    words.extend(f"{name.upper()}={json.dumps(value)}" for name, value in request.settings.items())
    if request.coverage:
        words.append(f"COUVERTURE={_quoted_word(request.coverage)}")
    if request.limit is not None:
        words.append(f"LIMIT={request.limit}")
    return " ".join(words)


def prepare_reading(fields, *, script=False, source=""):
    mode = fields.get("MODE", "JOUER")
    if not isinstance(mode, str) or mode not in READING_MODES:
        raise ValueError(f"MODE doit être {', '.join(READING_MODES)}.")
    voice = fields.get("VOIX")
    document = fields.get("TEXTE_A_LIRE")
    selector = fields.get("LISTER_PHRASES")
    phrases = fields.get("PHRASES")
    coverage = fields.get("COUVERTURE")
    if coverage is not None and (mode != "BANQUE" or not isinstance(coverage,str) or not coverage.strip()):
        raise ValueError("COUVERTURE attend un périmètre en mode BANQUE.")
    limit = fields.get("LIMIT")
    if script and isinstance(limit, str):
        try:
            limit = json.loads(limit)
        except ValueError:
            pass
    if "LIMIT" in fields and (type(limit) is not int or limit < 1):
        raise ValueError("Indique un nombre entier positif avec limite=.")
    settings = {name: fields[name.upper()] for name in READING_SETTINGS if name.upper() in fields}
    if selector is not None or phrases is not None:
        if mode != "JOUER" or document is not None or (selector is not None and phrases is not None):
            raise ValueError("Choisis une seule source en mode JOUER.")
        if selector is not None and (not isinstance(selector, str) or not selector.strip()):
            raise MissingCommandField("lister_phrases", source)
        if phrases is not None and (not isinstance(phrases, list) or
                                    any(not isinstance(phrase, str) or not phrase.strip() for phrase in phrases)):
            raise ValueError("PHRASES attend une liste de textes.")
    if mode == "BANQUE":
        if settings:
            raise ValueError("La banque de phrases utilise les réglages Chatterbox par défaut.")
        if "TEXTE_A_LIRE" in fields:
            raise ValueError("La banque se prépare sans texte_a_lire.")
        if "VOIX" in fields and (not isinstance(voice, str) or not voice.strip()):
            raise MissingCommandField("voix", source)
        return ReadingRequest(mode, voice, None, settings, limit, coverage=coverage.strip().upper() if coverage else None)
    if limit is not None:
        raise ValueError("limite= s’utilise avec le mode BANQUE.")

    required = [("voix", voice)]
    if selector is None and phrases is None:
        required.append(("texte_a_lire", document))
    for name, value in required:
        if not isinstance(value, str) or not value.strip():
            raise MissingCommandField(name, source)
    for name, (low, high) in READING_SETTINGS.items():
        if name not in settings:
            if mode == "AUTO":
                raise MissingCommandField(name, source)
            continue
        value = settings[name]
        if script and isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        if mode == "AUTO":
            if not isinstance(value, list) or not value or any(
                type(item) not in (int, float) or not low <= item <= high for item in value
            ):
                raise ValueError(f"{name}= exige une liste de nombres entre {low:g} et {high:g}.")
            settings[name] = tuple(dict.fromkeys(value))
        elif type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"Indique un nombre entre {low:g} et {high:g} pour {name}=.")
        else:
            settings[name] = value
    return ReadingRequest(mode, voice, document, settings, None, selector,
                          tuple(phrases) if phrases is not None else None)
