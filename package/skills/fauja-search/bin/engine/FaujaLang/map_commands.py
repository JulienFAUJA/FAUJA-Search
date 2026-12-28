# SPDX-License-Identifier: MPL-2.0
"""Shared geographic command signatures and effect-free validation."""

import re

from .command_words import lex_words
from .structured import parse_stage
from .keyword_locales import ATTRIBUTE_NAMES, VERB_NAMES, CODES

SEARCH = ["LIEU", "DATA", "AVIONS", "METEO", "POLLUTION", "NAVIRES", "TRAFIC"]
COMMON = "SOURCE CARTE"
FIELDS = {
    "CHERCHER": " ".join(SEARCH)
    + " AUTOUR RAYON VILLE FORMAT PAGE DEPARTEMENT REGION ANNEE ACTUALISER CARTE",
    "SNCF": "LISTE STRUCTURE CHAMP JEU RECHERCHE VILLE LIGNE UIC NUMERO LIMITE SEGMENT MOTIF EXACT CARTE",
    "ITINERAIRE": "DE A VIA MODE PROXIMITE CARTE EVITER OPTIMISER ALTERNATIVES HEURE",
    "CARTE": "SOURCE MODE ALLER VUE ALTITUDE ORIENTATION RETOUR COUCHES AJOUTER NOM COUCHE MODELE HAUTEUR COULEUR MASQUER AFFICHER ISOLER RETIRER VIDER OPACITE CACHE PRECACHER RAYON PERMANENT SURVOLER VITESSE ACTUALISER",
    "IMPORTER": "GEOJSON MODELE NOM CARTE",
    "CHOISIR": "SOURCE NUMERO CARTE",
    "INSPECTER": "SOURCE DATA GEOJSON",
    "OUVRIR": "DATA CARTE",
    "TELECHARGER": "DATA SOURCE FICHIER",
    "EXPORTER": "SOURCE FORMAT FICHIER GEOJSON",
    "AUTOUR": "SOURCE DE RAYON CARTE",
    "PROXIMITE": "SOURCE TYPE RAYON CARTE COUCHE",
    "CROISER": "SOURCE AVEC RAYON ZONE CARTE",
    "COMPTER": "SOURCE PAR",
    "ISOCHRONE": "DE MODE DUREE CARTE",
    "PRECACHER": "SOURCE LIEU RAYON PERMANENT",
    "SUIVRE": "SOURCE VITESSE",
    "SURVOLER": "SOURCE VITESSE ALTITUDE",
}
NEST = {
    "LIEU": "TYPE NOM LATITUDE LONGITUDE AUTOUR RAYON",
    "DATA": "SUJET VILLE FORMAT DEPARTEMENT REGION ANNEE PAGE PRODUCTEUR LICENCE TAG",
    "PROXIMITE": "TYPE COUCHE RAYON",
    "CARTE": FIELDS["CARTE"],
    "DE": "NOM LATITUDE LONGITUDE",
    "A": "NOM LATITUDE LONGITUDE",
    "AUTOUR": "NOM LATITUDE LONGITUDE",
    "VIA": "NOM LATITUDE LONGITUDE",
    "EVITER": "OPTION",
    "AJOUTER": "NOM MODELE",
    "AVIONS": "AUTOUR RAYON FOURNISSEUR",
    "NAVIRES": "AUTOUR RAYON",
    "METEO": "LIEU",
    "POLLUTION": "LIEU",
    "TRAFIC": "AUTOUR RAYON",
}
ALIASES = {
    "ROUTE": "ITINERAIRE",
    "MAP": "CARTE",
    "SEARCH": "CHERCHER",
    "AROUND": "AUTOUR",
    "NEARBY": "PROXIMITE",
    "INTERSECT": "CROISER",
    "FLYOVER": "SURVOLER",
    "FOLLOW": "SUIVRE",
    "PRECACHE": "PRECACHER",
    "EXPORT": "EXPORTER",
    "IMPORT": "IMPORTER",
    "PLACE": "LIEU",
    "FROM": "DE",
    "TO": "A",
    "RADIUS": "RAYON",
    "SUBJECT": "SUJET",
    "CITY": "VILLE",
    "FILE": "FICHIER",
    "NAME": "NOM",
    "MODEL": "MODELE",
    "VIEW": "VUE",
}
SHARED = {"CHERCHER": SEARCH, "IMPORTER": ("GEOJSON",), "OUVRIR": ("DATA",), "COMPTER": ("PAR",)}
REPEATED = {"VIA", "PROXIMITE", "OPTION"}
DISTANCE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(km|m)", re.IGNORECASE)


_MAP_VERBS = {word: identity for name in FIELDS
              for identity in ("GEO." + name if name in SHARED else name,)
              for _, word in VERB_NAMES[identity]}
_MAP_FIELDS = {word: name for group in (*FIELDS.values(), *NEST.values()) for name in group.split()
               for _, word in ATTRIBUTE_NAMES[name]}
_MAP_START = re.compile(r"^\s*(?:fauja\s+)?(?:" +
                        "|".join(map(re.escape, (*FIELDS, *ALIASES, *_MAP_VERBS))) + r")(?=\[|\s|$)", re.I)


def canonical(name):
    name = name.upper()
    return ALIASES.get(name, _MAP_VERBS.get(name, _MAP_FIELDS.get(name, name)))


def geo_verb(name, attr_names):
    name = canonical(name)
    if name.startswith("GEO.") and name[4:] in FIELDS:
        return name[4:]
    if name not in FIELDS:
        return None
    if name in SHARED and not any(canonical(a) in SHARED[name] for a in attr_names):
        return None
    return name


def matches(text):
    if not isinstance(text, str):
        return False
    if not _MAP_START.match(text):
        return False
    tokens = lex_words(text, partial=True, pipes=True)
    words = [t.value for t in tokens if t.kind not in ("[", "]")]
    if words and words[0].upper() == "FAUJA":
        words.pop(0)
    return bool(words and geo_verb(words[0], words[1:2]))


def register_words(verbs, attributes):
    def aliases(name):
        return tuple(k for k, v in ALIASES.items() if v == name), ()

    for name in FIELDS:
        identity = "GEO." + name if name in SHARED else name
        verbs[identity] = aliases(identity)
    for fields in (*FIELDS.values(), *NEST.values()):
        for field in fields.split():
            attributes.setdefault(field, aliases(field))
    attributes.setdefault("REVENIR", ((), ()))


def definitions(ret):
    from dataclasses import replace
    from .catalog import AttributeDef, VerbDef
    from .vocabulary import ATTRIBUTES, spellings

    def names(name):
        return spellings(name, ATTRIBUTES)[0]

    def languages(name):
        _, codes = spellings(name, ATTRIBUTES)
        return ("FR", *[code if code in CODES else "EN" for code in codes[1:]])

    def attrs(fields, depth=0):
        return tuple(
            AttributeDef(
                k,
                names(k),
                "MapChecker · " + k.lower(),
                children=attrs(NEST[k], depth + 1) if k in NEST and depth < 3 else (),
                repeatable=k in REPEATED,
                languages=languages(k),
            )
            for k in fields.replace("RETOUR", "REVENIR").split()
        )

    for name, fields in FIELDS.items():
        identity = "GEO." + name if name in SHARED else name
        labels = (identity, *(k for k, v in ALIASES.items() if v == identity))
        options = attrs(fields)
        result = ret
        if name == "CARTE":
            # Navigation predates the shared result alias. Keep both spellings
            # for navigation and use RETOURNER for this verb's result field.
            options = tuple(replace(a, canonical="RETOUR", names=("REVENIR", "RETOUR"),
                                    languages=("FR", "FR")) if a.canonical == "REVENIR" else a
                            for a in options)
            result = replace(ret, names=("RETURN", "RETOURNER"), languages=("EN", "FR"))
        yield VerbDef(
            identity,
            labels,
            "builtin",
            "MapChecker · " + name.lower(),
            (*options, result),
            executable=True,
            languages=("FR",) + ("EN",) * (len(labels) - 1),
            localized_summaries=(
                ("FR", "MapChecker · " + name.lower()),
                ("EN", "MapChecker · " + labels[-1].lower()),
            ),
            permissions=("network.external",),
            effects=("MapChecker",),
        )


def options(verb, attrs, *, script=False):
    def read(items, allowed):
        result = {}
        for attr in items:
            key = "RETOUR" if attr.name == "REVENIR" else canonical(attr.name)
            if key not in allowed.split():
                raise ValueError(f"{verb} · attribut incompatible {key}")
            if key in result and key not in REPEATED:
                raise ValueError(f"attribut répété {key}")
            if attr.children:
                if key not in NEST or attr.value is not None:
                    raise ValueError(f"{key} attend une valeur simple")
                value = read(attr.children, NEST[key])
            else:
                value = attr.value
                if value is None or value == "":
                    raise ValueError(f"valeur attendue pour {key}")
                if (
                    script
                    and isinstance(value, str)
                    and not attr.quoted
                    and ("[" in value or "]" in value or re.match(r"^\.?\w+\s*=", value))
                ):
                    raise ValueError(f".{key} attend un contexte indenté avec .ATTRIBUT: valeur")
                if key == "RAYON" and not str(value).startswith("%"):
                    match = DISTANCE.fullmatch(str(value))
                    if not match or float(match[1].replace(",", ".")) <= 0:
                        raise ValueError("RAYON positif en m ou km attendu")
                if (
                    key in ("LATITUDE", "LONGITUDE")
                    and not str(value).startswith("%")
                    and not abs(float(value)) <= (90 if key == "LATITUDE" else 180)
                ):
                    raise ValueError(f"{key} hors limites")
            if key in REPEATED:
                result.setdefault(key, []).append(value)
            else:
                result[key] = value
        if ("LATITUDE" in result) != ("LONGITUDE" in result):
            raise ValueError("LATITUDE et LONGITUDE sont indissociables")
        return result

    args = read(attrs, FIELDS[verb])
    for key in {
        "ITINERAIRE": ("DE", "A"),
        "ISOCHRONE": ("DE", "DUREE"),
        "IMPORTER": ("GEOJSON",),
        "CROISER": ("AVEC",),
        "CHOISIR": ("NUMERO",),
    }.get(verb, ()):
        if key not in args:
            raise ValueError(f"{verb} exige {key}")
    if verb == "CHERCHER" and len(set(args).intersection(SEARCH)) != 1:
        raise ValueError("Un seul sujet géographique par recherche")
    if (
        verb == "CHERCHER"
        and isinstance(args.get("LIEU"), dict)
        and not {"LATITUDE", "TYPE", "NOM"}.intersection(args["LIEU"])
    ):
        raise ValueError("LIEU attend un nom, TYPE ou des coordonnées")
    if verb == "CHERCHER" and isinstance(args.get("LIEU"), str) and ("RAYON" in args or "AUTOUR" in args):
        raise ValueError("Utilisez LIEU[TYPE=… AUTOUR=… RAYON=…]")
    if (
        verb == "ITINERAIRE"
        and "MODE" in args
        and str(args["MODE"]).upper() == "DIRECT"
        and any(k in args for k in ("EVITER", "OPTIMISER", "ALTERNATIVES", "HEURE"))
    ):
        raise ValueError("Les options routières sont incompatibles avec le mode DIRECT")
    if (
        verb == "CARTE"
        and "OPACITE" in args
        and not re.fullmatch(r"(?:100|\d{1,2})%", str(args["OPACITE"]))
    ):
        raise ValueError("OPACITE attend un pourcentage de 0 à 100 %")
    if verb == "SNCF":
        meta = {"LISTE", "STRUCTURE"}.intersection(args)
        if len(meta) > 1:
            raise ValueError("Choisissez LISTE ou STRUCTURE")
        if "CHAMP" in args and "STRUCTURE" not in args:
            raise ValueError("CHAMP filtre la STRUCTURE d’un jeu SNCF")
        if meta or str(args.get("JEU", "")).upper() == "CATALOGUE":
            allowed = {"LISTE", "STRUCTURE", "CHAMP", "JEU", "RECHERCHE"}
            if set(args) - allowed or "LISTE" in args and "JEU" in args:
                raise ValueError("La consultation du catalogue ne lance aucun jeu de données")
            if "LISTE" in args and str(args["LISTE"]).upper() not in ("JEUX", "CATALOGUE", "OUI"):
                raise ValueError("Utilisez SNCF[LISTE=JEUX]")
            if "STRUCTURE" in args and "JEU" in args and str(args["STRUCTURE"]).upper() != "OUI":
                raise ValueError("Utilisez STRUCTURE=GARES ou JEU=GARES STRUCTURE=OUI")
        if "MOTIF" in args:
            if "SEGMENT" in args:
                raise ValueError("Choisissez SEGMENT ou MOTIF")
            if not re.fullmatch(r"[GDT](?:-?[GDT])*|[0-9]+", str(args["MOTIF"]).upper()):
                raise ValueError("MOTIF attend une suite de G, D et T ou son identifiant")
        if "EXACT" in args and ("MOTIF" not in args or str(args["EXACT"]).upper() not in ("OUI", "NON")):
            raise ValueError("EXACT attend OUI ou NON avec MOTIF")
        for key in ("NUMERO", "SEGMENT", "LIMITE"):
            if key in args and not re.fullmatch(r"[1-9]\d*", str(args[key])):
                raise ValueError(f"{key} attend un entier positif")
    if verb == "CARTE" and str(args.get("MODE", "3D")).upper() not in ("3D", "2D", "MAPCHECKER", "TEXTE"):
        raise ValueError("MODE attendu · 3D, 2D, TEXTE ou MAPCHECKER")
    if "ACTUALISER" in args and not re.fullmatch(
        r"(?:1[5-9]|[2-9]\d|[1-9]\d{2,3})s", str(args["ACTUALISER"])
    ):
        raise ValueError("ACTUALISER attend au moins 15s")
    if "VITESSE" in args and not re.fullmatch(
        r"[1-9]\d{0,2}(?:kmh|km/h)", str(args["VITESSE"]), re.IGNORECASE
    ):
        raise ValueError("VITESSE attend des km/h")
    if "ALTITUDE" in args and not re.fullmatch(r"\d+(?:\.\d+)?m", str(args["ALTITUDE"]), re.IGNORECASE):
        raise ValueError("ALTITUDE attend des mètres")
    if isinstance(args.get("CARTE"), dict):
        for key in ("VUE", "MODE", "ORIENTATION", "SURVOLER"):
            if key in args["CARTE"]:
                args["CARTE"][key] = str(args["CARTE"][key]).upper()
    if verb == "CARTE":
        for key in ("VUE", "MODE", "ORIENTATION", "SURVOLER"):
            if key in args:
                args[key] = str(args[key]).upper()
    return args


def compile_geo(text):
    from fauja.command_pipeline import spans

    stages = []
    output = None
    for start, end in spans(text):
        stage = parse_stage(text[start:end].strip())
        name = canonical(stage.verb).removeprefix("GEO.")
        if name not in FIELDS:
            raise ValueError(f"étape incompatible avec MapChecker · {name}")
        args = options(name, stage.attributes)
        if output:
            valid = {
                "catalogue": {"CHOISIR", "INSPECTER", "TELECHARGER", "COMPTER", "OUVRIR"},
                "itinéraire": {
                    "CARTE",
                    "PROXIMITE",
                    "EXPORTER",
                    "SURVOLER",
                    "SUIVRE",
                    "PRECACHER",
                    "COMPTER",
                    "AUTOUR",
                },
                "lieux": {"CARTE", "AUTOUR", "CROISER", "COMPTER", "EXPORTER", "PRECACHER", "INSPECTER"},
                "zone": {"CARTE", "EXPORTER"},
            }.get(output, ())
            if name not in valid or "SOURCE" in args:
                raise ValueError(f"Le pipe fournit déjà {output} · entrée incompatible avec {name}")
        if name == "SNCF" and ("LISTE" in args or "STRUCTURE" in args or str(args.get("JEU","")).upper() == "CATALOGUE"):
            output = "résultat"
        elif name == "CHERCHER" and "DATA" in args:
            output = "catalogue"
        elif name == "ITINERAIRE":
            output = "itinéraire"
        elif name == "ISOCHRONE":
            output = "zone"
        elif name in {"COMPTER", "INSPECTER", "TELECHARGER", "EXPORTER", "PRECACHER", "SURVOLER", "SUIVRE"}:
            output = "résultat"
        elif name not in {"CARTE", "PROXIMITE"} or output is None:
            output = "lieux"
        stages.append((name, args))
    return tuple(stages)
