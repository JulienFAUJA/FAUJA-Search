# SPDX-License-Identifier: MPL-2.0
"""Graphies relevées dans les registres FR/EN du FAUJA initial.

Les noms canoniques restent anglais. Les alias français et anglais désignent
la même définition ; aucune traduction n'est déduite automatiquement.
"""

from __future__ import annotations

from .network_catalog import ALIASES, SIGNATURES
from .keyword_locales import VERB_NAMES, ATTRIBUTE_NAMES, with_names

# Le registre Nodes/lang couvre les dix verbes publics récents. Le registre
# Languages/lang_FR et NodeRegister couvrent les verbes historiques restants.
VERBS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "MICRO": ((), ("MICRO",)),
    "EXTRAIRE": (("EXTRACT",), ("EXTRAIRE",)),
    "CONVERTIR_VOIX": ((), ("CONVERTIR_VOIX",)),
    "EXTRAIRE_VOIX": ((), ("EXTRAIRE_VOIX",)),
    "CLONER": ((), ("CLONER",)),
    "AMELIORER_VOIX": ((), ("AMELIORER_VOIX",)),
    "AMELIORER_VOIX_AUTO": ((), ("AMELIORER_VOIX_AUTO",)),
    "LECTURE": ((), ("LECTURE",)),
    "COMPARER_VOIX": ((), ("COMPARER_VOIX",)),
    "EXPORTER_VOIX": ((), ("EXPORTER_VOIX",)),
    "LIST_AUDIO_PHRASES": ((), ("LISTER",)),
    "REGEX": ((), ("REGEX",)),
    "SOFTHUB.RUN": ((), ("SOFTHUB.LANCER",)),
    "SOFTHUB.LIST": ((), ("SOFTHUB.LISTER",)),
    "SOFTHUB.COMMAND": ((), ("SOFTHUB.COMMANDE",)),
    "MODUX.COMMAND": ((), ("MODUX.COMMANDE",)),
    "SEARCH": (("FIND",), ("CHERCHER", "RECHERCHER", "TROUVER")),
    "SET": (("DEFINE",), ("DEFINIR", "CREER_VERBE")),
    "CONFIGURE": ((), ("CONFIGURER",)),
    "IMPORT": ((), ("IMPORTER",)),
    "DISPLAY": (("SHOW",), ("AFFICHER",)),
    "MIGRATE_SCRIPT": ((), ("MIGRER",)),
    "TEST_SCRIPT": ((), ("TESTER",)),
    "PROFILE_SCRIPT": ((), ("ANALYSER_PERFORMANCES",)),
    "OPTIMIZE_SCRIPT": ((), ("OPTIMISER",)),
    "CERTIFY_SCRIPT": ((), ("CERTIFIER",)),
    "UPPER": ((), ("MAJUSCULE",)),
    "CHATGPT": ((), ()),
    "LOWER": ((), ("MINUSCULE",)),
    "CAPITALIZE": ((), ("CAPITALISER",)),
    "WORDCOUNT": ((), ("NOMBRE_MOTS",)),
    "IDENTIFIER": ((), ()),
    "REGLE": (("RULE",), ()),
    "DEDUIRE": (("INFER",), ()),
    "EXPLIQUER": (("EXPLAIN",), ()),
    "DECISION": ((), ()),
    "ARBITRAGE": ((), ()),
    "ASSOCIATION": ((), ()),
    "QUAND": ((), ()),
    "CONNAISSANCES": ((), ()),
    "MOTEUR_REGLES": ((), ()),
    "IMAGE": ((), ()),
    "PYTHON": ((), ()),
    "VIDEO": ((), ()),
    "DOCUMENT": ((), ()),
    "FILE": ((), ("FICHIER",)),
    "SELECT": ((), ("SELECTIONNER",)),
    "IF": ((), ("SI",)),
    "RETURN": ((), ("RETOUR", "RETOURNER")),
    "TEXT": ((), ("TEXTE",)),
    "CONCATENATE": ((), ("CONCATENER",)),
    "CONCATENATE_WAV": ((), ("CONCATENER_WAV",)),
    "SUM": ((), ("SOMMER", "SOMME")),
    "AVG": ((), ("MOYENNER", "MOYENNE")),
    "MIN": ((), ("MIN", "MINIMUM")),
    "MAX": ((), ("MAX", "MAXIMUM")),
    "ZIP": ((), ("ZIPPER", "ARCHIVER")),
    "UNZIP": ((), ("DEZIPPER", "DESARCHIVER")),
    "COMPRESS": ((), ("COMPRESSER",)),
    "DECOMPRESS": ((), ("DECOMPRESSER",)),
    "LEN": (("LENGTH", "COUNT"), ("LEN", "LONGUEUR", "COMPTER")),
    "WRITE": ((), ("ECRIRE",)),
    "CREATE": ((), ("CREER",)),
    "MOVE": ((), ("DEPLACER",)),
    "DELETE": ((), ("SUPPRIMER",)),
    "WAIT": ((), ("ATTENDRE",)),
    "TIMER": ((), ("CHRONOMETRER",)),
    "FIN_TIMER": (("END_TIMER",), ("FIN_CHRONOMETRE",)),
    "LOOP": ((), ("BOUCLE",)),
    "OPEN": ((), ("OUVRIR",)),
    "READ": ((), ("LIRE",)),
    "LOADIMAGE": (("LOAD",), ("CHARGER",)),
    "MODIFY": ((), ("MODIFIER",)),
    "EXECUTE": ((), ("EXECUTER",)),
    "CONTENT": ((), ("CONTENU",)),
    "CONVERT": ((), ("CONVERTIR",)),
    **{name: ((), (ALIASES[name],) if name in ALIASES else ()) for name in SIGNATURES},
}


ATTRIBUTES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "AUDIO": ((), ("AUDIO",)),
    "VOIX": ((), ("VOIX",)),
    "TEXTE_A_LIRE": ((), ("TEXTE_A_LIRE",)),
    "ARRIERE_PLAN": (("BACKGROUND",), ("ARRIERE_PLAN",)),
    "IDENTIFIER": ((), ("IDENTIFIER",)),
    "COUVERTURE": ((), ("COUVERTURE",)),
    "ETAT": ((), ("ETAT",)),
    "LISTER_PHRASES": ((), ("LISTER_PHRASES",)),
    "PHRASES": ((), ("PHRASES",)),
    "EXAGGERATION": ((), ("EXAGGERATION",)),
    "CFG_WEIGHT": ((), ("CFG_WEIGHT",)),
    "LIMIT": ((), ("LIMITE",)),
    "SORTIE": ((), ("SORTIE",)),
    "ECHANTILLON": ((), ("ECHANTILLON",)),
    "NOM_VOIX": ((), ("NOM_VOIX",)),
    "EXTRAITS": ((), ("EXTRAITS",)),
    "ORIGINAL": ((), ("ORIGINAL",)),
    "ESSAIS": ((), ("ESSAIS",)),
    "REGEX": ((), ("REGEX",)),
    "PATTERN": ((), ("MOTIF",)),
    "FOLDER": ((), ("DOSSIER",)),
    "SITE": ((), ("SITE",)),
    "OBJECT": ((), ("OBJET",)),
    "TARGET": ((), ("CIBLE",)),
    "TEXT": ((), ("TEXTE", "TEXTE_ATTR")),
    "FILE": ((), ("FICHIER",)),
    "EXT": (("EXTENSION",), ()),
    "FILEPATH": ((), ("CHEMIN_FICHIER",)),
    "FILENAME": ((), ("NOM_FICHIER",)),
    "DESTINATION": ((), ()),
    "NUDENET": ((), ()),
    "INTERVAL": ((), ("INTERVALLE",)),
    "BLUR_MATCHES": (("BLUR",), ("BROUILLER", "FLOU")),
    "ECRIRE_SQLITE": ((), ("ECRIRE_SQLITE",)),
    "GARDER_PCAP": ((), ("GARDER_PCAP",)),
    "ENVIRONMENT": ((), ("ENVIRONNEMENT",)),
    "RETURN": ((), ("RETOUR", "RETOURNER")),
    "MODE": ((), ()),
    "AS": ((), ("DANS",)),
    "FILTER": ((), ("FILTRE",)),
    "WHERE": ((), ("CRITERES",)),
    "ALL": ((), ("TOUTES",)),
    "ANY": ((), ("AU_MOINS_UNE",)),
    "NOT": ((), ("NON",)),
    "TEST": ((), ("CONDITION",)),
    "FIELD": ((), ("CHAMP",)),
    "FIELDS": ((), ("CHAMPS",)),
    "DIMENSIONS": ((), ()),
    "WIDTH": ((), ("LARGEUR",)),
    "HEIGHT": ((), ("HAUTEUR",)),
    "PIXEL_COUNT": ((), ("NOMBRE_PIXELS",)),
    "DURATION": ((), ("DUREE",)),
    "UNIT": ((), ("UNITE",)),
    "CREATED_AT": ((), ("DATE_CREATION",)),
    "SOURCE": ((), ("SOURCE",)),
    "SCRIPT": ((), ()),
    "TYPE_SOURCE": ((), ("TYPE_SOURCE",)),
    "SIGNATURE": ((), ("EMPREINTE",)),
    "REFERENCE": ((), ()),
    "VISIBLE_TIMESTAMP": ((), ()),
    "INDEX": ((), ()),
    "SAVE": ((), ("ENREGISTRER", "SAUVER")),
    "RECURSIVE": ((), ("RECURSIF",)),
    "FAST": ((), ("RAPIDE",)),
    "PORTRAIT": ((), ()),
    "PRECHARGER": (("PRELOAD",), ()),
    "THEN": ((), ("ALORS",)),
    "ELSE": ((), ("SINON",)),
    "EQUALS": ((), ("EGAL_A",)),
    "NOT_EQUALS": ((), ("DIFFERENT_DE",)),
    "GREATER_THAN": ((), ("SUPERIEUR_A",)),
    "GREATER_OR_EQUAL": ((), ("SUPERIEUR_OU_EGAL",)),
    "LESS_THAN": ((), ("INFERIEUR_A",)),
    "LESS_OR_EQUAL": ((), ("INFERIEUR_OU_EGAL",)),
    "STARTSWITH": ((), ("COMMENCE_PAR",)),
    "ENDSWITH": ((), ("TERMINE_PAR", "FINIT_PAR")),
    "CONTAINS": ((), ("CONTIENT",)),
    "COUNT": ((), ("COMPTE", "NOMBRE")),
    "MATCHES": ((), ("CORRESPOND",)),
    "LEN": (("LENGTH",), ("LONGUEUR",)),
    "TYPE": ((), ()),
    "NAME": ((), ("NOM",)),
    "METHOD": ((), ("METHODE",)),
    "CODE": ((), ()),
    "ARG": ((), ()),
    "ARG_TYPE": ((), ()),
    "RETURN_TYPE": ((), ("TYPE_RETOUR",)),
    "DOCSTRING": ((), ()),
    "BASED_ON": (("BASEDON",), ("BASE_SUR",)),
    "SUMMARY": (("DESCRIPTION",), ("RESUME",)),
    "HIDDEN": (("HIDDEN_ATTRIBUTES",), ("ATTRIBUTS_CACHES", "CACHES")),
    "FILLABLE": (("FILLABLE_ATTRIBUTES",), ("ATTRIBUTS_REMPLISSABLES", "REMPLISSABLES")),
    "ALIASES_FR": ((), ()),
    "ALIASES_EN": ((), ()),
    "FILE_TYPE": ((), ("TYPE_FICHIER",)),
    "LOCATION": ((), ("EMPLACEMENT",)),
    "BETWEEN": ((), ("ENTRE",)),
    "LIST": ((), ("LISTE",)),
    "ELEMENT_NAME": ((), ("NOM_ELEMENT",)),
    "LOOP_START": ((), ("DEBUT_BOUCLE",)),
    "LOOP_END": ((), ("FIN_BOUCLE",)),
    "ARGS": ((), ("ARGUMENTS",)),
    "BODY": ((), ("CORPS",)),
    "DEFAULT": ((), ("DEFAUT",)),
    "MODULE": ((), ("FICHIER_MODULE",)),
    "FUNCTION": ((), ("FONCTION",)),
    "CLASS": ((), ("CLASSE",)),
    "METHODS": ((), ("METHODES",)),
    "PARAMETERS": (("PARAMS",), ("PARAMETRES",)),
    "ACTION": ((), ()),
    "FIND": ((), ("CHERCHER_TEXTE",)),
    "RADIUS": ((), ("RAYON",)),
    "ANGLE": ((), ()),
    "ANNOTATION": ((), ()),
    "BLUR": ((), ("FLOU",)),
    "RESIZE": ((), ("REDIMENSIONNER",)),
    "LANDMARKS": ((), ("LANDMARK",)),
    "GRAYSCALE": ((), ("NIVEAUX_GRIS",)),
    "EDGE": ((), ("CONTOURS",)),
    "ROTATE": ((), ("TOURNER",)),
    "ANNOTATE": ((), ("ANNOTER",)),
    "APPEND": ((), ("AJOUTER",)),
    "REPLACE": ((), ("REMPLACER",)),
    "EXTRACT_AUDIO": ((), ("EXTRAIRE_AUDIO",)),
    "CONVERT": ((), ("CONVERTIR",)),
    "SET": ((), ("DEFINIR",)),
    "ENCODING": ((), ("ENCODAGE",)),
    "COLOR": ((), ("COULEUR",)),
    "SIZE": ((), ("TAILLE",)),
    "FORMAT": ((), ()),
    "VALUE": ((), ("VALEUR",)),
    "VARIABLE": ((), ()),
    "COLUMNS": ((), ("COLONNES",)),
    "ROWS": ((), ("LIGNES",)),
    "SPACING": ((), ("ESPACEMENT",)),
    "ORIENTATION": ((), ()),
    "TEXT1": ((), ("TEXTE1",)),
    "TEXT2": ((), ("TEXTE2",)),
    "TEXT3": ((), ("TEXTE3",)),
    "GESTION_GUILLEMETS": ((), ()),
    "SEPARATEUR": ((), ()),
}


for _field in ("OWNER LIFETIME CONTEXT VERSION_RULE VERSION_SOFTWARE SI ET ET_NON OU CONTINU PUIS PENDANT "
               "DANS ACTIF ALORS DECLENCHEMENT EVALUATION COMPILATION CACHE OPTIMISATION TRAITEMENT PERFORMANCES "
               "RACCOURCIS MUTUALISATION DECISION_MAKER MOTEUR QUESTION TRANSMETTRE RESULTAT DEFAUT CRITERE "
               "SI_AMBIGUITE CANDIDAT CORPS ANGLE_GENOU_GAUCHE").split():
    ATTRIBUTES.setdefault(_field, ((), ()))
ATTRIBUTES.update({"FAITS": (("FACTS",), ()), "TEMPS": (("TIME",), ()), "PISTE": (("TRACK",), ()),
                   "RAPPORT": (("REPORT",), ())})

for _summary, _signature in SIGNATURES.values():
    for _token in _signature.split():
        ATTRIBUTES.setdefault(_token.partition("=")[0].removesuffix("*"), ((), ()))

# Les deux générations n'utilisent pas toujours le même identifiant interne.
# Les graphies correspondantes restent rattachées à l'identité actuelle.
HISTORICAL_CANONICALS = {
    "LOAD": "LOADIMAGE",
    "HIDDEN_ATTRIBUTES": "HIDDEN",
    "FILLABLE_ATTRIBUTES": "FILLABLE",
    "BASEDON": "BASED_ON",
}


from .map_commands import register_words
register_words(VERBS, ATTRIBUTES)


def spellings(canonical: str, vocabulary: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    english, french = vocabulary[canonical]
    names = (canonical, *english)
    languages = ("EN",) * len(names)
    if not french:
        languages = ("und",) + languages[1:]
    elif canonical in french:
        languages = ("und",) + languages[1:]
    for name in french:
        if name.casefold() not in {existing.casefold() for existing in names}:
            names += (name,)
            languages += ("FR",)
    translations = VERB_NAMES if vocabulary is VERBS else ATTRIBUTE_NAMES
    return with_names(names, languages, translations.get(canonical, ()))
