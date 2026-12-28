# SPDX-License-Identifier: MPL-2.0
"""Pure, typed plans for the three desktop media chains."""
from dataclasses import dataclass
import re

from .command_words import lex_words


@dataclass(frozen=True)
class Stage:
    action: str
    value: str = ""
    index: int = 1
    folder: str = ""


def matches(source):
    return bool(re.match(r'^\s*(?:fauja\s+)?(?:micro\b|capturer\s+micro\s+dur[eé]e\s*=|extraire\s+(?:visages?|personne)\b)', source, re.I))


def _fields(tokens, aliases):
    values = {}
    while tokens:
        if len(tokens) < 3 or tokens[0].kind != 'word' or tokens[1].kind != '=' or tokens[2].kind not in ('word', 'string'):
            raise ValueError("Format attendu : NOM=valeur.")
        key = tokens[0].value.upper()
        name = aliases.get(key)
        if not name or name in values or not tokens[2].value.strip():
            raise ValueError(f"Champ invalide, vide ou répété · {key}")
        values[name] = tokens[2].value
        tokens = tokens[3:]
    return values


def compile_media(source):
    parts = [[]]
    for token in lex_words(source, pipes=True):
        if token.kind == '|':
            parts.append([])
        else:
            parts[-1].append(token)
    if any(not part or part[0].kind != 'word' for part in parts):
        raise ValueError("Une étape est attendue après chaque pipe.")
    first, *tail = parts
    if first[0].value.upper() == 'FAUJA':
        first = first[1:]
    words = [token.value.upper() for token in first[:2]]
    if words[:1] == ['MICRO'] or words == ['CAPTURER', 'MICRO']:
        fields = _fields(first[1 if words[0] == 'MICRO' else 2:], {'DUREE':'duration', 'DURÉE':'duration'})
        duration = fields.get('duration', '20').lower().removesuffix('s')
        if not re.fullmatch(r'[0-9]{1,3}', duration) or not 1 <= int(duration) <= 120:
            raise ValueError("Durée attendue de 1 à 120 secondes.")
        plan = [Stage('micro', duration)]
    elif len(words) == 2 and words[0] == 'EXTRAIRE' and words[1] in ('VISAGE', 'VISAGES', 'PERSONNE'):
        person = words[1] == 'PERSONNE'
        fields = _fields(first[2:], {'SOURCE':'source', **({'INDEX':'index', 'DOSSIER':'folder'} if person else {})})
        index = fields.get('index', '1')
        if not re.fullmatch('[1-8]', index):
            raise ValueError("INDEX de personne attendu de 1 à 8.")
        plan = [Stage('person' if person else 'faces', fields.get('source', 'CENTRE'), int(index), fields.get('folder', ''))]
    else:
        raise ValueError("Utilisez MICRO ou EXTRAIRE VISAGES / PERSONNE.")
    for part in tail:
        head, rest = part[0].value.upper(), part[1:]
        previous = plan[-1].action
        if previous == 'micro' and head == 'CLONER':
            if rest and rest[0].value.upper() == 'VOIX':
                rest = rest[1:]
            name = _fields(rest, {'NOM':'name', 'NOM_VOIX':'name'}).get('name', '').strip()
            if not re.fullmatch(r'\w{1,80}', name):
                raise ValueError("CLONER NOM_VOIX attend un nom alphanumérique ou avec underscore.")
            plan.append(Stage('clone', name.upper()))
        elif previous == 'clone' and head in ('LIRE', 'LECTURE', 'DIRE'):
            text = _fields(rest, {'TEXTE':'text', 'TEXTE_A_LIRE':'text'}).get('text')
            if not text:
                raise ValueError("LIRE attend TEXTE.")
            plan.append(Stage('read', text))
        elif previous == 'faces' and head == 'IDENTIFIER' and not rest:
            plan.append(Stage('identify'))
        elif previous == 'person' and head in ('ARRIERE_PLAN', 'ARRIÈRE_PLAN'):
            if rest and rest[0].kind == '=':
                fields = _fields(part, {head:'file'})
            else:
                fields = _fields(rest, {'DOSSIER':'folder', 'FICHIER':'file'})
            if not fields.get('file'):
                raise ValueError("Choisissez une image pour ARRIERE_PLAN.")
            plan.append(Stage('background', fields['file'], folder=fields.get('folder', '')))
        else:
            raise ValueError(f"Étape incompatible · {head}")
    return tuple(plan)


def script_plan(operation, fields):
    def quoted(value):
        if value is None:
            raise ValueError("Valeur manquante dans la commande multimédia.")
        return '"' + str(value).replace('"', '""') + '"'

    if operation == 'MICRO':
        source = 'MICRO DUREE=' + quoted(fields.get('DURATION', '20s'))
        if 'NOM_VOIX' in fields:
            source += ' | CLONER NOM_VOIX=' + quoted(fields['NOM_VOIX'])
        if 'TEXTE_A_LIRE' in fields:
            source += ' | LIRE TEXTE=' + quoted(fields['TEXTE_A_LIRE'])
    else:
        kind = str(fields.get('TYPE', '')).upper()
        from .languages import subject
        kind = (subject(kind, "FR") or (kind,))[0]
        if kind not in ('VISAGES', 'PERSONNE') or not fields.get('SOURCE'):
            raise ValueError("EXTRAIRE exige TYPE et SOURCE.")
        source = 'EXTRAIRE ' + kind + ' SOURCE=' + quoted(fields['SOURCE'])
        for field, name in [('INDEX','INDEX'), ('FOLDER','DOSSIER')]:
            if field in fields:
                source += ' ' + name + '=' + quoted(fields[field])
        identify = str(fields.get('IDENTIFIER', 'NON')).upper()
        if identify not in ('OUI', 'NON'):
            raise ValueError("IDENTIFIER attend OUI ou NON.")
        if identify == 'OUI':
            source += ' | IDENTIFIER'
        if 'ARRIERE_PLAN' in fields:
            source += ' | ARRIERE_PLAN=' + quoted(fields['ARRIERE_PLAN'])
    return compile_media(source)
