# SPDX-License-Identifier: MPL-2.0
"""Définitions de langage utilisées par la validation et la complétion."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from typing import Callable, Iterable, Literal

from .operations import EFFECTS, NETWORK_PERMISSION, language_type
from .english import FIELDS, SUMMARIES
from .types import is_assignable, normalize_type, result_type
from .vocabulary import ATTRIBUTES, VERBS, spellings
from .voice_reading import READING_MODES
from .voice_catalog import voice_options
from . import winclean_vocabulary


def key(name: str) -> str:
    return name.strip().casefold()


KeywordStability = Literal["stable", "experimental", "deprecated"]
KEYWORD_STABILITIES = frozenset({"stable", "experimental", "deprecated"})


@dataclass(frozen=True)
class AttributeDef:
    canonical: str
    names: tuple[str, ...]
    summary: str = ""
    children: tuple[AttributeDef, ...] = ()
    choices: tuple[str, ...] = ()
    repeatable: bool = False
    required: bool = False
    shared_with: tuple[str, ...] = ()
    shared_under: tuple[str, ...] = ()
    value_provider: Callable[[str, dict], Iterable[str]] | None = None
    languages: tuple[str, ...] = ()
    recursive: bool = False
    group: str = ""
    value_type: str = "ANY"
    localized_summaries: tuple[tuple[str, str], ...] = ()
    literal_schema: str | None = None  # Detached published field schema encoded as JSON.
    translated_names: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class VerbDef:
    canonical: str
    names: tuple[str, ...]
    origin: str
    summary: str = ""
    attributes: tuple[AttributeDef, ...] = ()
    app: str = "fauja"
    executable: bool = False
    based_on: str | None = None
    hidden: tuple[tuple[str, ...], ...] = ()
    fillable: tuple[str, ...] | None = None
    presets: tuple[tuple[tuple[str, ...], str], ...] = ()
    languages: tuple[str, ...] = ()
    stability: KeywordStability = "experimental"
    capability_id: str | None = None
    provider_app: str | None = None
    provider_command: str | None = None
    permissions: tuple[str, ...] = ()
    effects: tuple[str, ...] = ()
    external_parameters: tuple[tuple[str, str], ...] = ()
    external_long_running: bool = True
    external_contract_version: int | None = None
    result_type: str = "ANY"
    contract_fingerprint: str | None = None
    locked_parameters: tuple[str, ...] = ()
    localized_summaries: tuple[tuple[str, str], ...] = ()
    translated_names: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        if self.stability not in KEYWORD_STABILITIES:
            raise ValueError(f"statut de stabilité inconnu : {self.stability}")


@dataclass(frozen=True)
class FunctionParameter:
    name: str
    type_name: str = "ANY"
    default: str | None = None
    has_default: bool = False


@dataclass(frozen=True)
class UserFunction:
    name: str
    parameters: tuple[FunctionParameter, ...]
    body: tuple[object, ...]
    line: int
    return_type: str = "ANY"


def _regex_pattern_options(prefix, context):
    from .regex_search import pattern_options

    return pattern_options(prefix, context)


def _regex_pattern_types(prefix, context):
    from .regex_search import pattern_types

    return pattern_types(prefix, context)


@lru_cache(maxsize=1)
def _builtin_verbs() -> tuple[VerbDef, ...]:
    from .nudenet_search import CLASSES, class_options, interval_options
    from .rule_catalog import rule_verbs
    from .map_commands import definitions as map_verbs
    from .network_catalog import network_verbs
    from .return_values import ACTIVE_RESULT_MODE, active_result_field_options

    default_help = {
        "EXT": "Extension de fichier à retenir", "FILEPATH": "Chemin de fichier",
        "FILENAME": "Nom du fichier", "TEST": "Condition à évaluer",
        "ALL": "Toutes les conditions doivent être vraies",
        "ANY": "Au moins une condition doit être vraie", "NOT": "Inverser la condition",
        "ELSE": "Sous-script choisi si la condition est fausse",
        "TYPE": "Type de la déclaration ou du contenu", "NAME": "Nom à utiliser dans le script",
        "BASED_ON": "Verbe de base de l’alias", "SUMMARY": "Description affichée dans les suggestions",
        "ALIASES_FR": "Graphies françaises de l’alias", "ALIASES_EN": "Graphies anglaises de l’alias",
        "HIDDEN": "Valeurs fixées par la déclaration", "FILLABLE": "Attributs modifiables à l’appel",
        "ARGS": "Arguments de la déclaration", "PARAMETERS": "Paramètres de la fonction",
        "BODY": "Instructions exécutées à chaque appel", "FUNCTION": "Nom de la fonction à importer",
        "CLASS": "Classe Python à instancier", "METHODS": "Méthodes à rendre disponibles",
        "LIST": "Liste ordonnée de valeurs", "ORIENTATION": "Orientation réservée à l’assemblage d’images",
        "TEXT1": "Premier texte", "TEXT2": "Deuxième texte", "TEXT3": "Troisième texte",
        "GESTION_GUILLEMETS": "Gestion des guillemets du résultat",
        "SEPARATEUR": "Texte à insérer entre les éléments", "LOOP_END": "Fin de boucle",
        "ACTION": "Action à appliquer", "ENCODING": "Encodage du texte à lire", "MODE": "Mode de traitement",
    }

    def attr(canonical: str, summary: str = "", **kwargs) -> AttributeDef:
        summary = summary or default_help.get(canonical, "")
        names, languages = spellings(canonical, ATTRIBUTES)
        label = "NUDENET_CLASS" if kwargs.get("value_type") == "NUDENET_CLASS" else canonical
        localized = (("FR", summary), ("EN", FIELDS[label])) if label in FIELDS else ()
        return AttributeDef(canonical, names, summary, languages=languages,
                            localized_summaries=localized, **kwargs)

    def verb(canonical: str, summary: str, attributes: tuple[AttributeDef, ...],
             *, executable: bool = False,
             stability: KeywordStability = "experimental") -> VerbDef:
        if canonical in {"SEARCH", "CONCATENATE", "SUM", "AVG", "MIN", "MAX",
                         "ZIP", "UNZIP", "LEN", "WRITE", "CREATE", "MOVE",
                         "DELETE", "WAIT"}:
            stability = "stable"
        names, languages = spellings(canonical, VERBS)
        return VerbDef(canonical, names, "builtin", summary, attributes,
                       executable=executable, languages=languages, stability=stability,
                       result_type=language_type(canonical))

    from .operations import SCRIPT_TOOLS
    pattern = attr("PATTERN", "Nom d’un motif ou expression régulière", value_provider=_regex_pattern_options)
    text_regex = attr("REGEX", children=(pattern,))
    operators = tuple(attr(name, children=(text_regex,) if name in {
        "STARTSWITH", "ENDSWITH", "CONTAINS"} else ()) for name in (
        "EQUALS", "NOT_EQUALS", "GREATER_THAN", "GREATER_OR_EQUAL",
        "LESS_THAN", "LESS_OR_EQUAL", "STARTSWITH", "ENDSWITH",
        "CONTAINS", "MATCHES"))
    def typed_operators(type_name: str) -> tuple[AttributeDef, ...]:
        return tuple(replace(operator, value_type=type_name) for operator in operators)

    dimensions = attr("DIMENSIONS", group="IMAGE", value_type="DIMENSIONS", children=tuple(
        attr(name, children=typed_operators("INTEGER"), value_type="INTEGER")
        for name in ("WIDTH", "HEIGHT", "PIXEL_COUNT")))
    common_fields = (
        attr("TYPE", group="OBJECT", children=typed_operators("FILEKIND"), value_type="FILEKIND"),
        attr("NAME", group="OBJECT", children=typed_operators("STRING"), value_type="STRING"),
        attr("FILENAME", group="FILE", children=typed_operators("STRING"), value_type="STRING"),
        attr("EXT", group="FILE", children=typed_operators("EXT"), value_type="EXT"),
        attr("FILEPATH", group="FILE", children=typed_operators("FILEPATH"), value_type="FILEPATH"),
        attr("SIZE", group="FILE", children=typed_operators("TAILLE"), value_type="TAILLE"),
        attr("CREATED_AT", group="FILE", children=typed_operators("DATE"), value_type="DATE"),
    )
    duration = attr("DURATION", group="VIDEO", children=typed_operators("NUMBER"), value_type="NUMBER")

    def predicates_for(extra=()):
        fields = attr("FIELDS", children=(*common_fields, *extra))
        test = attr("TEST", children=(attr("FIELD"), fields, attr("VALUE"), *operators),
                    repeatable=True)
        return (test, *(attr(name, repeatable=True, recursive=True)
                        for name in ("ALL", "ANY", "NOT")))

    predicates = predicates_for()
    where = attr("WHERE", "Conditions sur les fichiers", children=predicates)
    image_where = attr("WHERE", "Conditions sur les images", children=predicates_for((dimensions,)))
    video_where = attr("WHERE", "Conditions sur les vidéos", children=predicates_for((duration,)))
    text = attr("TEXT", "Texte à transformer", required=True, value_type="STRING")
    display_text = attr("TEXT", "Texte à afficher", value_type="STRING")
    file_fields = (
        attr("EXT", value_type="EXT"),
        attr("FILEPATH", value_type="FILEPATH"),
        attr("FILENAME", value_type="STRING"),
    )
    file_children = (
        *file_fields,
        attr("TYPE", children=typed_operators("FILEKIND"), value_type="FILEKIND"),
        attr("NAME", children=typed_operators("STRING"), value_type="STRING"),
        attr("SIZE", children=typed_operators("TAILLE"), value_type="TAILLE"),
        attr("CREATED_AT", children=typed_operators("DATE"), value_type="DATE"),
    )
    file = attr("FILE", "Critères de fichier", children=file_children, required=True)
    image_file = attr("FILE", "Critères d'image", children=(*file_children, dimensions), required=True)
    video_file = attr("FILE", "Critères de vidéo", children=(*file_children, duration))
    detection_classes = attr(
        "CLASS", "Classes par image ou par vidéo entière. ET exige toutes les classes, OU au moins une, "
        "XOR exactement une. SANS exclut. Une liste vaut OU.",
        value_type="NUDENET_CLASS", choices=CLASSES, value_provider=class_options)
    video_detection = attr(
        "NUDENET", "Cumuler les classes détectées sur toute la vidéo, même à des instants différents",
        children=(detection_classes,
                  attr("INTERVAL", "Secondes entre deux analyses (2 par défaut). NORMAL analyse chaque image.",
                       value_type="NUDENET_INTERVAL", value_provider=interval_options)))
    destination = attr("DESTINATION", "Dossier racine", value_type="FOLDERPATH")
    ret_fields = (attr("MODE", choices=("NORMAL", "STORE", "RETURN_STORE",
                                        "STOCKER", "RETOURNER_ET_STOCKER")), attr("AS"))
    ret = attr("RETURN", "Restitution du résultat", children=ret_fields)
    result_field = attr("FIELD", "Champ à lire, FILEPATH par défaut",
                        value_provider=active_result_field_options)
    file_modes = replace(ret_fields[0], choices=(*ret_fields[0].choices, ACTIVE_RESULT_MODE))
    file_return = replace(ret, children=(file_modes, ret_fields[1], result_field))
    text_attrs = (text, ret)
    set_attrs = (
        attr("TYPE", choices=("ALIAS", "FUNCTION", "FONCTION")), attr("NAME"), attr("BASED_ON"), attr("SUMMARY"),
        attr("ALIASES_FR"), attr("ALIASES_EN"), attr("HIDDEN"), attr("FILLABLE"),
        attr("ARGS"), attr("PARAMETERS"), attr("RETURN_TYPE", "Type du résultat de la fonction", value_type="STRING"),
        attr("BODY"),
    )
    search_attrs = (file, destination, where, file_return)
    code_name = attr("NAME", value_type="STRING")
    docstring = attr("DOCSTRING", value_type="STRING")
    argument = attr("ARG", repeatable=True, children=(
        code_name, attr("ARG_TYPE", value_type="STRING")))
    function_fields = (code_name, docstring, attr("RETURN_TYPE", value_type="STRING"), argument)
    code = attr("CODE", "Déclarations Python analysées par AST", value_type="OBJECT", children=(
        attr("TYPE", required=True, value_type="STRING",
             choices=("FONCTION", "CLASSE", "MODULE", "FUNCTION", "CLASS")),
        *function_fields, attr("METHOD", repeatable=True, children=function_fields)))
    regex_pattern = replace(pattern, required=True, children=(
        attr("NAME", "Motif prédéfini ou enregistré", value_type="STRING", value_provider=_regex_pattern_options),
        attr("TYPE", "Expression régulière du bloc", value_type="STRING", value_provider=_regex_pattern_types),
        attr("STARTSWITH", value_type="STRING"), attr("CONTAINS", value_type="STRING"),
        attr("ENDSWITH", value_type="STRING"), attr("SAVE", value_type="STRING"),
    ))
    regex_source = attr("SOURCE", "Fichier, dossier ou page web à lire", children=(
        attr("FILE", "Fichier texte à lire", value_type="FILEPATH"),
        attr("FOLDER", "Dossier des fichiers texte", value_type="FOLDERPATH"),
        attr("RECURSIVE", "Inclure les fichiers des sous-dossiers", choices=("VRAI", "FAUX", "TRUE", "FALSE")),
        attr("SITE", "Adresse HTTP ou HTTPS de la page", value_type="STRING"),
    ))
    open_attrs = (attr("FILEPATH", "Chemin du fichier ciblé", required=True,
                       value_type="FILEPATH"), attr("ACTION"))
    edit_actions = (
        attr("BLUR", "Flou gaussien", children=(attr("RADIUS", "Rayon du flou"),), repeatable=True),
        attr("RESIZE", "Redimensionner : largeur,hauteur", repeatable=True),
        attr("CONVERT", "Convertir l'espace colorimétrique : RGB2GRAY ou GRAY2RGB", repeatable=True),
        attr("LANDMARKS", "Calque de landmarks fourni par BodyPoseReco", repeatable=True),
        attr("REPLACE", "Remplacer le texte cherché", repeatable=True,
             children=(attr("FIND"), attr("TEXT"))),
        *(attr(name, repeatable=True) for name in ("GRAYSCALE", "EDGE", "ROTATE", "ANNOTATE",
                                                   "SET", "APPEND", "EXTRACT_AUDIO")),
    )
    edit_attrs = (
        attr("TYPE", "Type du fichier", required=True, choices=("TEXT", "IMAGE", "VIDEO")),
        attr("FILEPATH", "Chemin de sortie", required=True, value_type="FILEPATH"),
        attr("SOURCE", "Fichier source facultatif pour une copie", value_type="FILEPATH"),
        attr("ACTION", "Actions ordonnées : .BLUR, .RESIZE, .CONVERT, .LANDMARKS…",
             children=edit_actions),
        attr("TEXT", "Texte à écrire ou à insérer"), attr("FIND", "Texte recherché pour REPLACE"),
        attr("WIDTH", "Largeur en pixels"), attr("HEIGHT", "Hauteur en pixels"),
        attr("COLOR", "Couleur de fond"), attr("RADIUS", "Rayon du flou"),
        attr("ANGLE", "Angle en degrés"), attr("ANNOTATION", "Objet JSON d'annotation FiP"), ret,
    )
    concatenate_attrs = (
        attr("TYPE", choices=("IMAGE", "TEXT")), attr("LIST"),
        attr("ORIENTATION", choices=("LANDSCAPE", "HORIZONTAL", "PORTRAIT", "VERTICAL")),
        ret, attr("TEXT1"), attr("TEXT2"), attr("TEXT3"),
        attr("GESTION_GUILLEMETS", choices=("LAISSER", "SUPPRIMER", "ENGLOBER_RESULTAT_ENTRE")),
        attr("SEPARATEUR"),
    )
    definitions = (
        verb("SOFTHUB.RUN", "Verbe de lancement de logiciel appartenant à SoftHUB",
             (attr("TARGET", "Logiciel cible à lancer", required=True),),
             executable=True),
        verb("SOFTHUB.LIST", "Lister une catégorie de ressources SoftHUB",
             (attr("OBJECT", "Catégorie à lister", required=True,
                   choices=("LOGICIELS", "WIDGETS", "ZONES", "COMMANDES", "ACTIONS", "LOGS")),
              attr("TARGET", "Logiciel ou * pour les actions"),
              attr("FILTER", "Mots-clés des actions")),
             executable=True),
        verb("SOFTHUB.COMMAND", "Exécuter une action publiée et exportée depuis Modux",
             (attr("SOURCE", "Commande exportée depuis Modux", required=True, value_type="STRING"),
              attr("SIGNATURE", "Empreinte des signatures exportée par Modux", required=True, value_type="STRING"),
              ret), executable=True),
        verb("MODUX.COMMAND", "Rejouer une commande locale exportée depuis Modux",
             (attr("SOURCE", "Commande ou pipe exporté depuis Modux", required=True, value_type="STRING"),
              attr("FOLDER", "Dossier de travail de la commande", value_type="FOLDERPATH"), ret), executable=True),
        *(verb(key, summary, (
            attr("FILEPATH", "Script FAUJA local", required=True, value_type="FILEPATH"),
            *((attr("SOURCE", "Règle prémisse", required=True, value_type="STRING"),
               attr("TARGET", "Règle conséquence", required=True, value_type="STRING"))
              if key == "CERTIFY_SCRIPT" else ()), ret), executable=True)
          for key, summary in SCRIPT_TOOLS.items()),
        verb("UPPER", "Mettre en majuscules", text_attrs, executable=True, stability="stable"),
        verb("CHATGPT", "Consulter ChatGPT avec le texte fourni",
             (*text_attrs, attr("MODE", "Reprendre la dernière conversation de cette session",
                                choices=("SUIVI",), value_type="STRING")), executable=True),
        verb("LOWER", "Mettre en minuscules", text_attrs, executable=True, stability="stable"),
        verb("CAPITALIZE", "Mettre la première lettre en majuscule", text_attrs,
             executable=True, stability="stable"),
        verb("WORDCOUNT", "Compter les mots", text_attrs, executable=True, stability="stable"),
        replace(verb("IDENTIFIER", "Identifier un élément avec une fonction autorisée",
                     (attr("TYPE", "Type à identifier", required=True, choices=("VISAGE",)),
                      attr("REFERENCE", "Média ou embedding de référence ; contexte indenté", required=True,
                           children=(attr("FILE", "Image, vidéo ou embedding .ref de référence",
                                          required=True, value_type="FILEPATH"),
                                     attr("VISIBLE_TIMESTAMP", "Instant HH:MM:SS dans la vidéo de référence"),
                                     attr("INDEX", "Visage de référence à sélectionner, à partir de 1"),
                                     attr("SAVE", "Enregistrer explicitement l'embedding dans un fichier .ref",
                                          value_type="FILEPATH"))),
                      attr("SOURCE", "Médias à parcourir : dossier, vidéo locale, URL vidéo, YouTube ou page web"),
                      attr("PORTRAIT", "SFace rapide pour une photo avec une seule personne", choices=("OUI", "NON")),
                      attr("PRECHARGER", "Préparer SFace sans analyser de photo", choices=("OUI",)),
                      attr("RECURSIVE", "Inclure les sous-dossiers de SOURCE (NON par défaut)",
                           choices=("OUI", "NON", "YES", "NO")),
                      attr("FAST", "Photos avec SFace (OUI) ou les 100 meilleurs fichiers du dossier préparé (INDEX)",
                           choices=("OUI", "NON", "YES", "NO", "INDEX")), ret),
                     executable=True),
                capability_id="sdk.reco.faces", provider_app="reco",
                provider_command="reco.faces", external_contract_version=1),
        verb("DISPLAY", "Afficher un texte ou le contenu d'un fichier texte",
             (display_text, ret, attr("FILEPATH", "Chemin du fichier texte", value_type="FILEPATH")),
             executable=True, stability="stable"),
        verb("SEARCH", "Chercher des fichiers",
             (replace(file, required=False), code, destination,
              attr("NUDENET", "Analyser les images de DESTINATION et de ses sous-dossiers avec NudeNet en local",
                   children=(
                       detection_classes,
                       attr("BLUR_MATCHES", "Brouiller les zones retenues sur des copies", value_type="BOOLEAN"),
                   )),
              where, file_return), executable=True),
        verb("REGEX", "Chercher des motifs dans du texte", (regex_pattern, regex_source, ret),
             executable=True),
        verb("IMAGE", "Chercher des images", (image_file, destination, image_where, file_return, *file_fields), executable=True),
        verb("PYTHON", "Filtrer des images avec une fonction Python locale (garder par défaut)",
             (attr("SCRIPT", "Script Python local de confiance (.py)", required=True, value_type="FILEPATH"),
              attr("SOURCE", "Liste de chemins fournie par la recherche", required=True, value_type="ARRAY"),
              attr("FUNCTION", "Fonction recevant une image Pillow et renvoyant un booléen", value_type="STRING"),
              attr("ENVIRONMENT", "Dossier du venv Python avec Pillow", value_type="FOLDERPATH"),
              file_return), executable=True),
        verb("VIDEO", "Chercher des vidéos", (video_file, destination, video_detection, video_where,
                                              file_return, *file_fields), executable=True),
        verb("DOCUMENT", "Chercher des documents", (*search_attrs, *file_fields), executable=True),
        verb("SELECT", "Filtrer une liste de fichiers",
             (attr("SOURCE", "Liste de fichiers à filtrer", required=True, value_type="ARRAY"), where, file_return),
             executable=True),
        verb("IF", "Choisir un sous-script",
             (*predicates, attr("THEN", "Bloc exécuté si la condition est vraie", required=True),
              attr("ELSE")),
             executable=True),
        verb("SET", "Définir un alias", set_attrs, executable=True, stability="stable"),
        verb("CONFIGURE", "Choisir le venv Python utilisé par les imports suivants",
             (attr("ENVIRONMENT", "Dossier racine du venv Python", required=True,
                   value_type="FOLDERPATH"),), executable=True),
        verb("IMPORT", "Importer des fonctions et classes Python locales",
             (attr("MODULE", "Module Python local à importer", required=True), attr("FUNCTION"), attr("NAME"),
              attr("CLASS"), attr("METHODS", children=(attr("FUNCTION"), attr("PARAMETERS", recursive=True))),
              attr("PARAMETERS", recursive=True)), executable=True),
        verb("FILE", "Décrire un fichier", file_fields),
        verb("RETURN", "Lire une propriété du résultat sélectionné",
             (attr("MODE", "Attend la sélection d’un résultat dans la console ou l’éditeur",
                   choices=(ACTIVE_RESULT_MODE,), required=True),
              result_field,
              attr("AS", "Nom facultatif de la variable")),
             executable=True),
        verb("TEXT", "Définir un texte", (text, ret)),
        verb("CONCATENATE", "Concaténer des textes", concatenate_attrs, executable=True),
        verb("CONCATENATE_WAV", "Assembler des fichiers WAV PCM",
             (attr("SOURCE", "Liste ordonnée de chemins WAV", required=True, value_type="ARRAY",
                   literal_schema=json.dumps({"type": "array", "items": {"type": "string", "x-softhub-type": "path"}})),
              attr("DESTINATION", "Nouveau fichier WAV", required=True, value_type="FILEPATH"), ret),
             executable=True),
        *(verb(name, summary, (attr("LIST", "Liste de nombres", required=True, value_type="ARRAY"), ret), executable=True)
          for name, summary in (("SUM", "Somme de nombres"), ("AVG", "Moyenne de nombres"),
                                ("MIN", "Plus petit nombre"), ("MAX", "Plus grand nombre"))),
        *(verb(name, summary, (attr("SOURCE", "Fichier ou fichiers source", required=True),
                               attr("DESTINATION", "Chemin de sortie", required=True), ret), executable=True)
          for name, summary in (("ZIP", "Créer une archive ZIP"), ("UNZIP", "Extraire une archive ZIP"),
                                ("COMPRESS", "Compresser un fichier en gzip"),
                                ("DECOMPRESS", "Décompresser un fichier gzip"))),
        verb("LEN", "Longueur d'un texte ou d'une liste",
             (attr("VALUE", "Texte ou liste à mesurer", required=True), ret), executable=True),
        verb("WRITE", "Créer un fichier texte UTF-8 sans écrasement",
             (attr("FILEPATH", "Nouveau fichier", required=True, value_type="FILEPATH"),
              attr("TEXT", "Texte à écrire", required=True, value_type="STRING"), ret), executable=True),
        VerbDef("TRIER_EXTRAITS", ("TRIER_EXTRAITS",), "native",
                summary="Ouvrir le tri individuel des extraits d’une vidéo",
                attributes=(AttributeDef("URL", ("URL",), "URL de la vidéo", required=True,
                                         value_type="STRING", languages=("FR",)),),
                languages=("FR",)),
        verb("CONVERTIR_VOIX", "Synthétiser ou convertir une source pour les voix choisies",
             (AttributeDef("SOURCE", (*spellings("SOURCE", ATTRIBUTES)[0], "AUDIO"),
                           "Microphone, WAV, texte ou fichier texte à convertir",
                           languages=("FR", *spellings("SOURCE", ATTRIBUTES)[1][1:], "FR"),
                           required=True, value_type="STRING"),
              attr("TYPE_SOURCE", "Type facultatif de source", value_type="STRING",
                   choices=("micro", "wav", "string", "txt")),
              attr("VOIX", "Voix séparées par des virgules ou TOUTES_LES_VOIX", required=True,
                   value_type="STRING", value_provider=voice_options),
              attr("SORTIE", "Nouveau WAV ou dossier du lot", required=True, value_type="FILEPATH"), ret),
             executable=True),
        *(verb(name, summary,
               (attr("AUDIO", source, required=True, value_type="FILEPATH"),
                attr("VOIX", "Nom de la voix", required=True, value_type="STRING", value_provider=voice_options),
                attr("SORTIE", "Nouveau WAV", required=True, value_type="FILEPATH"), ret),
               executable=True)
          for name, summary, source in (
              ("EXTRAIRE_VOIX", "Extraire les passages d’une voix", "Fichier WAV ou MP3 à analyser"),
          )),
        verb("CLONER", "Créer une voix à partir d’un échantillon WAV",
             (attr("ECHANTILLON", "WAV de référence", required=True, value_type="FILEPATH"),
              attr("NOM_VOIX", "Nom de la voix à enregistrer", required=True, value_type="STRING"), ret),
             executable=True),
        *(verb(name, summary,
               (attr("VOIX", "Voix de départ", required=True, value_type="STRING", value_provider=voice_options),
                attr(source, "Audio candidat", required=True, value_type=source_type),
                attr("NOM_VOIX", "Nouveau nom si un candidat est meilleur", required=True, value_type="STRING"),
                attr("ORIGINAL", "Référence MP3 ou WAV si elle n’est pas liée", value_type="FILEPATH"),
                attr("ESSAIS", "Nombre positif d’essais", value_type="INTEGER"), ret), executable=True)
          for name, summary, source, source_type in (
              ("AMELIORER_VOIX", "Comparer des extraits de voix", "EXTRAITS", "FILEPATH"),
              ("AMELIORER_VOIX_AUTO", "Comparer les audios d’un dossier", "FOLDER", "FOLDERPATH"),
          )),
        verb("COMPARER_VOIX", "Lister les phrases restant à préparer pour une voix",
             (attr("SOURCE", "Voix ou périmètre", required=True, value_type="STRING"),
              attr("TARGET", "Voix à compléter", required=True, value_type="STRING"), ret), executable=True),
        verb("EXPORTER_VOIX", "Exporter une banque vocale portable",
             (attr("VOIX", "Voix à exporter", required=True, value_type="STRING"),
              attr("DESTINATION", "Fichier mvpack", required=True, value_type="PATH"), ret), executable=True),
        verb("LIST_AUDIO_PHRASES", "Lister les phrases du catalogue audio",
             (attr("TYPE", "Type de contenu", required=True, choices=("PHRASES_AUDIO","VOIX"), value_type="STRING"),
              attr("VOIX", "Filtrer par voix", value_type="STRING"),
              attr("ETAT", "État technique des phrases", value_type="STRING"),
              attr("LISTER_PHRASES", "Toutes, titre, phrase exacte ou motif avec astérisque", value_type="STRING"), ret),
             executable=True),
        verb("LECTURE", "Lire un texte ou préparer ses fichiers WAV",
             (attr("VOIX", "Nom de la voix", value_type="STRING", value_provider=voice_options),
              attr("TEXTE_A_LIRE", "Fichier texte ou dossier pour PREPARER", value_type="PATH"),
              attr("LISTER_PHRASES", "Toutes, titre, phrase exacte ou motif avec astérisque", value_type="STRING"),
              attr("COUVERTURE", "MODUX, INTEGRALE, TOUTES_LES_VOIX ou une voix", value_type="STRING"),
              attr("PHRASES", "Liste de textes transmise par LISTER", value_type="ARRAY"),
              attr("MODE", "Action de lecture", choices=READING_MODES, value_type="STRING"),
              attr("EXAGGERATION", "Nombre ou liste de nombres en mode AUTO"),
              attr("CFG_WEIGHT", "Nombre ou liste de nombres en mode AUTO"),
              attr("LIMIT", "Nombre maximal de phrases en mode BANQUE", value_type="INTEGER"), ret),
             executable=True),
        verb("CREATE", "Créer un fichier texte ou image avec .TYPE et paramètres spécialisés",
             edit_attrs, executable=True),
        verb("MOVE", "Déplacer un fichier ou un dossier sans écrasement",
             (attr("SOURCE", "Chemin existant", required=True, value_type="PATH"),
              attr("DESTINATION", "Nouveau chemin", required=True,
                   value_type="PATH"), ret), executable=True),
        verb("DELETE", "Supprimer un fichier ordinaire",
             (attr("FILEPATH", "Fichier à supprimer", required=True,
                   value_type="FILEPATH"), ret), executable=True),
        verb("WAIT", "Attendre une durée en secondes, avec annulation",
             (attr("DURATION", "Secondes à attendre", required=True, value_type="NUMBER"), ret), executable=True),
        verb("TIMER", "Démarrer une mesure de durée",
             (attr("NAME", "Variable qui recevra la durée", required=True),), executable=True),
        verb("FIN_TIMER", "Arrêter la mesure nommée et remplacer sa variable par la durée",
             (attr("NAME", "Référence à la variable de durée", required=True),), executable=True),
        verb("LOOP", "Répéter un bloc",
             (attr("LIST", "Liste des éléments à parcourir", required=True),
              attr("ELEMENT_NAME", "Nom donné à l'élément courant", required=True),
              attr("LOOP_START", "Bloc répété pour chaque élément", required=True),
              attr("LOOP_END"))),
        verb("OPEN", "Ouvrir un fichier", open_attrs),
        verb("READ", "Lire un fichier texte",
             (attr("FILEPATH", "Chemin du fichier texte", required=True,
                   value_type="FILEPATH"), attr("ENCODING"), ret),
             executable=True),
        verb("LOADIMAGE", "Charger une image", (*open_attrs, attr("MODE"))),
        verb("MODIFY", "Modifier un texte ou une image et enregistrer le résultat",
             edit_attrs, executable=True),
        verb("EXECUTE", "Exécuter un fichier", open_attrs),
        verb("CONTENT", "Contenu de fichier", ()),
        verb("CONVERT", "Mot-clé historique sans implémentation", (), stability="deprecated"),
        *network_verbs(ret),
        *map_verbs(ret),
        *rule_verbs(ret),
        verb("MICRO", "Enregistrer le micro, éventuellement cloner et lire une phrase",
             (attr("DURATION", "1 à 120 secondes"), attr("NOM_VOIX", "Voix locale à créer ou remplacer"),
              attr("TEXTE_A_LIRE", "Phrase à lire après le clonage"), ret), executable=True),
        verb("EXTRAIRE", "Extraire des visages ou détourer une personne",
             (attr("TYPE", "Sujet", required=True, choices=("VISAGES", "PERSONNE", "FACES", "PERSON")),
              attr("SOURCE", "Photo locale", required=True, value_type="FILEPATH"),
              attr("INDEX", "Personne de gauche à droite, à partir de 1"),
              attr("IDENTIFIER", "Interroger Reco", choices=("OUI", "NON")),
              attr("FOLDER", "Dossier des fonds"), attr("ARRIERE_PLAN", "Image de fond"), ret),
             executable=True),
    )
    from .keyword_locales import localize_builtins
    return localize_builtins(tuple(replace(
        item,
        effects=EFFECTS.get(item.canonical, item.effects),
        permissions=("network.external",) if item.canonical in NETWORK_PERMISSION else item.permissions,
        localized_summaries=(("FR", item.summary), ("EN", SUMMARIES[item.canonical]))
                            if item.canonical in SUMMARIES else item.localized_summaries or (("FR", item.summary),),
    ) for item in definitions))


def _signature_attributes(fields, required=(), depth=0, *, winclean=False):
    """Project only language metadata; preserve full schemas in the snapshot."""
    if depth > 32 or not isinstance(fields, dict):
        raise ValueError("attributs de signature invalides ou trop imbriqués")
    if (not isinstance(required, (tuple, list))
            or not all(isinstance(name, str) and name in fields for name in required)):
        raise ValueError("paramètres obligatoires de signature invalides")
    names = set()
    result = []
    for name, field in fields.items():
        if not isinstance(name, str) or not name.isidentifier() or key(name) in names:
            raise ValueError(f"nom de paramètre invalide ou ambigu : {name}")
        names.add(key(name))
        schema = field if isinstance(field, dict) else {"type": field}
        variants = schema.get("anyOf")
        if isinstance(variants, list):
            non_null = [item for item in variants if isinstance(item, dict) and item.get("type") != "null"]
            if len(non_null) != 1:
                raise ValueError(f"union de types non prise en charge : {name}")
            schema = {**schema, **non_null[0]}
        declared = schema.get("x-softhub-type") or schema.get("type")
        value_type = normalize_type(declared)
        literal_schema = None
        if value_type == "ARRAY" and isinstance(schema.get("items"), dict):
            item = schema["items"]
            item_type = normalize_type(item.get("x-softhub-type") or item.get("type"))
            value_type = f"ARRAY[{item_type}]"
            if item.get("type") == "object" and item.get("x-softhub-type"):
                literal_schema = json.dumps(field, ensure_ascii=False, allow_nan=False)
        choices = schema.get("enum", schema.get("values", ()))
        # Rich enum values stay in the original schema. Current command choices
        # represent text only; do not stringify objects into executable values.
        choices = tuple(choices) if isinstance(choices, (list, tuple)) and all(isinstance(value, str) for value in choices) else ()
        if value_type == "BOOLEAN":
            choices = ("true", "false")
        spellings, languages = (name.upper(),), ()
        if winclean:
            spellings, languages = winclean_vocabulary.spellings(name, winclean_vocabulary.FIELDS.get(name, name.upper()))
            if isinstance(field, dict) and ("type" in field or "anyOf" in field):
                literal_schema = json.dumps(field, ensure_ascii=False, allow_nan=False)
            if name == "scope" and not choices:
                choices = tuple(winclean_vocabulary.CHOICES["scope"])
        result.append(AttributeDef(
            name.upper(), spellings, summary=schema.get("description", ""),
            children=_signature_attributes(schema.get("properties", {}), schema.get("required", ()), depth + 1,
                                           winclean=winclean),
            choices=choices, required=name in required, value_type=value_type, languages=languages,
            recursive=bool(schema.get("recursive", False)), repeatable=bool(schema.get("repeatable", False)),
            literal_schema=literal_schema))
    return tuple(result)


class Catalog:
    """Registre de session, sans import de code métier d'autres logiciels."""

    def __init__(self, verbs: Iterable[VerbDef] = (), attributes: Iterable[AttributeDef] = ()):
        self._revision = 0
        self._schema_identity = object()
        self._spellings_cache = None
        self._attribute_cache = {}
        self._verbs: dict[str, VerbDef] = {}
        self._names: dict[tuple[str, str], str] = {}
        self._shared: list[AttributeDef] = []
        self._command_signatures = {}
        self.python_imports: dict[str, tuple[str, str]] = {}
        self.python_parameters: dict[str, tuple[tuple[str, str, bool], ...]] = {}
        self.user_functions: dict[str, UserFunction] = {}
        self.personal_builtins = {}
        self.extensions = None
        for verb in (*_builtin_verbs(), *tuple(verbs)):
            self.register_verb(verb)
        for attribute in attributes:
            self.register_attribute(attribute)

    @property
    def revision(self) -> int:
        """Révision du schéma, stable jusqu'à une inscription réussie."""
        return self._revision

    @property
    def schema_identity(self):
        """Identité opaque commune aux copies d'un schéma inchangé."""
        return self._schema_identity

    def _schema_changed(self):
        self._attribute_cache = {}
        self._revision += 1
        self._schema_identity = object()
        self._spellings_cache = None

    def register_verb(self, verb: VerbDef, *, replace: bool = False) -> None:
        identity = key(verb.canonical)
        previous = self._verbs.get(identity)
        if previous is not None and not replace:
            raise ValueError(f"verbe {verb.canonical} déjà défini")
        names = {(key(verb.app), key(name)) for name in verb.names}
        if len(names) != len(verb.names) or any(self._names.get(name, identity) != identity for name in names):
            raise ValueError(f"nom de verbe ambigu ou déjà défini : {verb.names}")
        if previous is not None:
            for name in previous.names:
                del self._names[(key(previous.app), key(name))]
        self._verbs[identity] = verb
        for name in names:
            self._names[name] = identity
        self._schema_changed()

    def register_attribute(self, attribute: AttributeDef) -> None:
        self._shared.append(attribute)
        try:
            for verb in self._verbs.values():
                if verb.canonical in attribute.shared_with or verb.based_on in attribute.shared_with:
                    self._compute_attributes(verb, attribute.shared_under)
        except ValueError:
            self._shared.pop()
            raise
        self._schema_changed()

    def copy(self) -> Catalog:
        # Les définitions sont immuables ; seuls les registres doivent être
        # détachés. Ne pas reconstruire tout le catalogue à chaque frappe.
        duplicate = object.__new__(Catalog)
        duplicate._attribute_cache = self._attribute_cache
        duplicate._verbs = self._verbs.copy()
        duplicate._names = self._names.copy()
        duplicate._shared = self._shared.copy()
        duplicate._command_signatures = self._command_signatures.copy()
        duplicate.python_imports = self.python_imports.copy()
        duplicate.python_parameters = self.python_parameters.copy()
        duplicate.user_functions = self.user_functions.copy()
        duplicate.personal_builtins = self.personal_builtins.copy()
        duplicate.extensions = self.extensions
        duplicate._revision = self._revision
        duplicate._schema_identity = self._schema_identity
        duplicate._spellings_cache = self._spellings_cache
        return duplicate

    def command_signature(self, command: str):
        """Detached published snapshot, including constraints not checked here."""
        return deepcopy(self._command_signatures.get(key(command)))

    def load_signatures(self, signatures: Iterable) -> None:
        """Atomically project published data into parsing/completion definitions.

        This is nominal language projection, not SDK schema validation or an
        availability check. Provider modules are never imported. Replacing a
        published signature requires a new catalogue rather than stale caches.
        """
        from .subscripts import CommandSignature

        working = self.copy()
        for published in signatures:
            if not isinstance(published, CommandSignature):
                raise ValueError("signature de commande attendue")
            signature = deepcopy(published)
            fingerprint = signature.fingerprint
            identity = key(signature.command)
            previous = working._command_signatures.get(identity)
            if previous is not None:
                if previous.fingerprint != fingerprint:
                    raise ValueError(f"signature modifiée : {signature.command}")
                continue
            composition = "subscript" in signature.definition or "alias" in signature.definition
            public_name = signature.definition.get("sdk_command", signature.command)
            if composition:
                app, name = "fauja", signature.command
                canonical = signature.command.upper()
            else:
                if (not isinstance(public_name, str) or "." not in public_name
                        or not all(part.isidentifier() for part in public_name.split("."))):
                    raise ValueError("identité de commande invalide")
                app, name = public_name.split(".", 1)
                owner = signature.provenance.get("app")
                if owner is not None and key(owner) != key(app):
                    raise ValueError("propriétaire de commande incompatible")
                canonical = public_name.upper()
            if not all(part.isidentifier() for part in name.split(".")):
                raise ValueError("nom de commande invalide")
            fields = signature.attribute_fields
            winclean = not composition and app == winclean_vocabulary.APP
            attributes = _signature_attributes(fields, signature.required, winclean=winclean)
            names, languages, summaries = (name.upper(),), (), ()
            if winclean and name in winclean_vocabulary.COMMANDS:
                french, english_summary = winclean_vocabulary.COMMANDS[name]
                names, languages = winclean_vocabulary.spellings(name, french)
                summaries = (("FR", signature.definition.get("description", "")), ("EN", english_summary))
            capability = signature.command
            if signature.provenance.get("format") == "softhub.commands":
                capability = "sdk." + public_name
            working.register_verb(VerbDef(
                canonical, names, "user" if composition else "software",
                languages=languages, localized_summaries=summaries,
                summary=signature.definition.get("description", "Alias SoftHUB" if "alias" in signature.definition
                                                 else "Assemblage SoftHUB" if composition else ""),
                attributes=attributes, app=app, executable=not composition,
                capability_id=None if composition else capability,
                permissions=tuple(signature.permissions), effects=tuple(signature.effects),
                external_contract_version=signature.definition.get("contract_version"),
                contract_fingerprint=fingerprint,
                locked_parameters=tuple(signature.definition.get("locked_parameters", ()))))
            working._command_signatures[identity] = signature
        working._register_cyphergonomic_folder_actions()
        # No partial mutation, including schema identity or completion caches.
        for field in ("_verbs", "_names", "_command_signatures", "_revision",
                      "_schema_identity", "_spellings_cache", "_attribute_cache"):
            setattr(self, field, getattr(working, field))

    def _register_cyphergonomic_folder_actions(self) -> None:
        media = self.resolve_verb("MEDIAS", "cyphergonomic")
        if media is None or media.capability_id != "sdk.cyphergonomic.medias":
            return
        fields = {attribute.canonical: attribute for attribute in media.attributes}
        if not {"DOSSIER", "SUR_PLACE", "MODE"} <= fields.keys():
            return
        folder = replace(fields["DOSSIER"], value_type="FOLDERPATH")
        for name, mode, action in (
            ("OBFUSQUER", "obfuscate", "Obfusquer"),
            ("DESOBFUSQUER", "deobfuscate", "Désobfusquer"),
        ):
            if mode not in fields["MODE"].choices or self.resolve_verb(name, media.app) is not None:
                continue
            names = (name, action.upper()) if name != action.upper() else (name,)
            self.register_verb(replace(
                media, canonical=f"CYPHERGONOMIC.{name}", names=names, attributes=(folder,),
                summary=f"{action} sur place les images et vidéos d’un dossier et de ses sous-dossiers",
                presets=((("MODE",), mode),), locked_parameters=("MODE", "SUR_PLACE"),
            ))

    def load_capabilities(self, capabilities: dict) -> None:
        """Importe des signatures SoftHUB comme données, sans code métier."""
        # Le catalogue SoftHUB peut publier la route historique et sa route SDK.
        # Une seule graphie FAUJA pointe vers la route SDK, qui porte le contrat.
        for identity, entry in sorted(capabilities.items(), key=lambda item: not item[0].startswith("sdk.")):
            if not isinstance(entry, dict) or "." not in identity:
                continue
            public_name = entry.get("sdk_command", identity)
            if not isinstance(public_name, str) or "." not in public_name:
                continue
            app, name = public_name.split(".", 1)
            if app == "fauja" or entry.get("app", app) != app or not name.isidentifier():
                continue
            if key(public_name) in self._verbs:
                continue
            fields = entry.get("parameters", {})
            if not isinstance(fields, dict):
                fields = {}
            attributes = []
            for field_name, definition in fields.items():
                if not field_name.isidentifier():
                    continue
                choices = definition.get("values", ()) if isinstance(definition, dict) else ()
                if isinstance(definition, dict) and definition.get("type") in {"boolean", "bool"}:
                    choices = ("true", "false")
                if isinstance(definition, dict):
                    declared = definition.get("x-softhub-type") or definition.get("type")
                else:
                    declared = definition
                value_type = normalize_type(declared if isinstance(declared, str) else None)
                attributes.append(AttributeDef(field_name.upper(), (field_name.upper(),),
                                               choices=tuple(map(str, choices)),
                                               value_type=value_type,
                                               required=field_name in entry.get("input_schema", {}).get("required", ())))
            self.register_verb(VerbDef(public_name.upper(), (name.upper(),), "software",
                                       entry.get("description", ""), tuple(attributes), app=app,
                                       executable=True,
                                       stability=entry.get("stability") or "experimental",
                                       capability_id=identity,
                                       permissions=tuple(entry.get("permissions", ())),
                                       effects=tuple(entry.get("effects", ())),
                                       external_parameters=tuple(sorted((str(k), str(v)) for k, v in fields.items())),
                                       external_long_running=bool(entry.get("long_running", True)),
                                       external_contract_version=entry.get("contract_version")))

    def verbs(self, app: str | None = None) -> tuple[VerbDef, ...]:
        return tuple(verb for verb in self._verbs.values() if app is None or key(verb.app) == key(app))

    def all_spellings(self) -> tuple[str, ...]:
        """Graphies des verbes et attributs, y compris enfants et attributs partagés."""
        if self._spellings_cache is not None:
            return self._spellings_cache
        def attribute_names(attributes):
            for attribute in attributes:
                yield from attribute.names
                yield from attribute_names(attribute.children)

        names = (name for verb in self.verbs()
                 for name in (*verb.names, *attribute_names(verb.attributes)))
        seen: set[str] = set()
        result: list[str] = []
        for name in (*names, *attribute_names(self._shared)):
            if key(name) not in seen:
                seen.add(key(name))
                result.append(name)
        self._spellings_cache = tuple(result)
        return self._spellings_cache

    def apps(self) -> tuple[str, ...]:
        return tuple(sorted({verb.app for verb in self._verbs.values()}))

    def resolve_verb(self, name: str, app: str = "fauja") -> VerbDef | None:
        identity = self._names.get((key(app), key(name)))
        if identity is not None:
            return self._verbs.get(identity)
        if "." in name and app == "fauja":
            owner, local_name = name.split(".", 1)
            identity = self._names.get((key(owner), key(local_name)))
            return self._verbs.get(identity) if identity else None
        return None

    def resolve_attribute(self, verb: VerbDef, parent: tuple[str, ...], name: str) -> AttributeDef | None:
        return self._attribute_index(verb, parent)[1].get(key(name))

    def accepts_value(self, verb: VerbDef, parent: tuple[str, ...],
                      attribute_name: str, actual_type: str) -> bool:
        """Check a value against the resolved attribute, including nested ones."""
        definition = self.resolve_attribute(verb, parent, attribute_name)
        return (definition is not None
                and is_assignable(actual_type, definition.value_type))

    @staticmethod
    def value_options(attribute: AttributeDef, prefix: str, context: dict) -> tuple[str, ...]:
        options = attribute.value_provider(prefix, context) if attribute.value_provider else attribute.choices
        return tuple(str(value) for value in options if key(str(value)).startswith(key(prefix)))

    def suggested_values(self, verb, field, prefix, context, language):
        """Keep all valid spellings at parse time, and offer the preferred ones first."""
        if field.canonical == "TYPE" and verb.canonical == "EXTRAIRE":
            from .languages import SUBJECTS
            values = [names.get(language, names["EN"]) for names in SUBJECTS.values()]
            return tuple(x for x in values if key(x).startswith(key(prefix)))
        if field.canonical == "TYPE" and self.extensions and verb.canonical == "SEARCH":
            values = self.extensions.variant_options(verb.canonical, language, prefix)
            if values or not prefix:
                return values
        if verb.origin == "builtin" and field.value_type == "NUDENET_CLASS" and prefix:
            from .nudenet_search import class_options
            return class_options(prefix, context, language)
        if verb.origin == "builtin" and field.choices and (
                field.value_type == "NUDENET_CLASS" or not field.value_provider):
            from .choice_locales import translated_options
            return tuple(value for value in translated_options(field, language) if key(value).startswith(key(prefix)))
        if verb.origin == "builtin" and field.value_provider and (
                field.canonical == "FIELD" or field.value_type == "NUDENET_INTERVAL"):
            context = {**context, "language": language}
        return self.value_options(field, prefix, context)

    def option_summary(self, verb, field, choice, language):
        if field.canonical == "TYPE" and self.extensions and verb.canonical == "SEARCH":
            text = self.extensions.variant_text(verb.canonical, choice, language)
            if text:
                return text.description or text.help
        return ""

    def attributes(self, verb: VerbDef, parent: tuple[str, ...] = ()) -> tuple[AttributeDef, ...]:
        return self._attribute_index(verb, parent)[0]

    def _attribute_index(self, verb, parent):
        # Share immutable definitions across unchanged snapshots. Never memoize
        # provider results, unregistered projections or unbounded parent paths.
        cache = self._attribute_cache
        lookup = (id(verb), tuple(parent))
        if lookup in cache:
            return cache[lookup]
        fields = self._compute_attributes(verb, tuple(parent))
        index = fields, {key(name): attr for attr in fields for name in attr.names}
        if (fields and len(parent) <= 16 and len(cache) < 1024
                and self._verbs.get(key(verb.canonical)) is verb):
            cache[lookup] = index
        return index

    def _compute_attributes(self, verb, parent):
        own = verb.attributes
        for segment in parent:
            found = next((attr for attr in own if attr.canonical == segment), None)
            if found is None:
                return ()
            own = found.children
            if found.recursive:
                own = tuple(attr for attr in verb.attributes
                            if attr.canonical in {"TEST", "ALL", "ANY", "NOT"})
                if not own:
                    own = next((attr.children for attr in verb.attributes
                                if attr.canonical == "WHERE"), ())
        shared = [attr for attr in self._shared
                  if (verb.canonical in attr.shared_with or verb.based_on in attr.shared_with)
                  and (not attr.shared_under or parent == attr.shared_under)]
        candidates = {attr.canonical: attr for attr in (*own, *shared)}
        allowed = tuple(attr for attr in candidates.values()
                        if self._alias_allows(verb, parent + (attr.canonical,)))
        used_names: dict[str, str] = {}
        for attr in allowed:
            for spelling in attr.names:
                old = used_names.setdefault(key(spelling), attr.canonical)
                if old != attr.canonical:
                    raise ValueError(f"nom d'attribut ambigu : {spelling}")
        return allowed

    @staticmethod
    def _alias_allows(verb: VerbDef, path: tuple[str, ...]) -> bool:
        if path in verb.hidden:
            return False
        if verb.fillable is not None and path[0] not in verb.fillable:
            return False
        return True

    def define_alias(self, name: str, based_on: str, *, aliases_fr: tuple[str, ...] = (),
                     aliases_en: tuple[str, ...] = (), hidden: dict[tuple[str, ...], str] | None = None,
                     fillable: tuple[str, ...] | None = None, summary: str = "") -> VerbDef:
        base = self.resolve_verb(based_on)
        if base is None or base.canonical == "SET":
            raise ValueError(f"verbe de base inconnu ou interdit : {based_on}")
        presets = hidden or {}
        for path in presets:
            parent: tuple[str, ...] = ()
            for segment in path:
                attr = self.resolve_attribute(base, parent, segment)
                if attr is None:
                    raise ValueError(f"attribut figé incompatible : {'.'.join(path)}")
                parent += (attr.canonical,)
        if fillable is not None:
            for item in fillable:
                if self.resolve_attribute(base, (), item) is None:
                    raise ValueError(f"attribut remplissable incompatible : {item}")
        canonical_presets: dict[tuple[str, ...], str] = {}
        for path in presets:
            canonical_path: tuple[str, ...] = ()
            for part in path:
                canonical_path += (self.resolve_attribute(base, canonical_path, part).canonical,)
            canonical_presets[canonical_path] = presets[path]
        hidden_paths = tuple(dict.fromkeys((*base.hidden, *canonical_presets)))
        fillable_canonicals = (tuple(self.resolve_attribute(base, (), item).canonical for item in fillable)
                               if fillable is not None else None)
        if fillable_canonicals is None:
            fillable_canonicals = base.fillable
        for required in (attr for attr in self.attributes(base) if attr.required):
            if not any(path[0] == required.canonical for path in hidden_paths) and fillable_canonicals is not None \
                    and required.canonical not in fillable_canonicals:
                raise ValueError(f"attribut requis inaccessible : {required.canonical}")
        canonical = name.strip().upper()
        if not canonical.isidentifier():
            raise ValueError("nom d'alias invalide")
        names = (canonical, *aliases_fr, *aliases_en)
        alias = replace(base, canonical=canonical, names=names, origin="user", summary=summary or base.summary,
                        translated_names=(),
                        localized_summaries=() if summary else base.localized_summaries,
                        based_on=base.based_on or base.canonical, hidden=hidden_paths,
                        fillable=fillable_canonicals,
                        presets=(*base.presets, *canonical_presets.items()),
                        languages=("und", *("FR" for _ in aliases_fr), *("EN" for _ in aliases_en)))
        self.register_verb(alias)
        return alias

    def define_function(self, definition: UserFunction) -> VerbDef:
        canonical = definition.name.strip().upper()
        if not canonical.isidentifier():
            raise ValueError("nom de fonction invalide")
        existing = self.resolve_verb(canonical)
        if existing is not None:
            if (existing.origin == "user-function"
                    and self.user_functions.get(canonical) == definition):
                return existing
            raise ValueError(f"nom de fonction déjà utilisé : {canonical}")
        attributes = tuple(AttributeDef(parameter.name.upper(), (parameter.name.upper(),),
                                        required=not parameter.has_default,
                                        value_type=normalize_type(parameter.type_name))
                           for parameter in definition.parameters)
        return_names, return_languages = spellings("RETURN", ATTRIBUTES)
        mode_names, mode_languages = spellings("MODE", ATTRIBUTES)
        as_names, as_languages = spellings("AS", ATTRIBUTES)
        return_attribute = AttributeDef(
            "RETURN", return_names, "Mode de retour de l'appel",
            (AttributeDef("MODE", mode_names, choices=("NORMAL", "STORE", "RETURN_STORE",
                                                        "STOCKER", "RETOURNER_ET_STOCKER"),
                          languages=mode_languages),
             AttributeDef("AS", as_names, languages=as_languages)),
            languages=return_languages)
        function_verb = VerbDef(canonical, (canonical,), "user-function",
                                "Fonction FAUJA définie dans le script",
                                (*attributes, return_attribute), executable=True,
                                based_on="USER_FUNCTION", result_type=result_type(definition.return_type),
                                stability="experimental")
        self.register_verb(function_verb)
        self.user_functions[canonical] = definition
        return function_verb

    def define_python_import(self, module: str, function: str, name: str,
                             parameters: tuple[tuple[str, str, bool], ...] = (),
                             *, class_name: str | None = None) -> VerbDef:
        """Expose une fonction Python et sa signature comme attributs FAUJA."""
        canonical = name.strip().upper()
        if not canonical.isidentifier():
            raise ValueError("nom d'import invalide")
        target = f"{class_name}.{function}" if class_name else function
        existing = self.resolve_verb(canonical)
        if existing is not None:
            if existing.origin == "python-import" and self.python_imports.get(canonical) == (module, target):
                if self.python_parameters.get(canonical) == parameters:
                    return existing
                raise ValueError(f"signature d'import différente pour le verbe : {canonical}")
            raise ValueError(f"nom de verbe déjà utilisé : {canonical}")
        arguments = tuple(AttributeDef(alias.upper(), (alias.upper(),), f"Paramètre Python {pyname}", required=required)
                          for alias, pyname, required in parameters)
        imported = VerbDef(canonical, (canonical,), "python-import", "Fonction Python importée",
                           arguments, executable=True, based_on="PYTHON_CALL",
                           stability="experimental")
        self.register_verb(imported)
        self.python_imports[canonical] = (module, target)
        self.python_parameters[canonical] = parameters
        return imported
