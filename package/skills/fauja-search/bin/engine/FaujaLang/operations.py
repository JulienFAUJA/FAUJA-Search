# SPDX-License-Identifier: MPL-2.0
"""Local projections shared by scripts, short commands, Modux and Android.

Wire types are kept separate from language types (e.g. FILEPATH travels as string).
"""
from dataclasses import dataclass

from .local_network_results import ROWS as NETWORK_RESULTS


@dataclass(frozen=True)
class Port:
    output: str
    input: str | None = None
    parameter: str | None = None
    alternatives: tuple[str, ...] = ()

    @property
    def inputs(self):
        return (self.input, *self.alternatives) if self.input else ()


SCRIPT_TOOLS = {
    "MIGRATE_SCRIPT": "Proposer la migration d'un script sans modifier le fichier",
    "TEST_SCRIPT": "Générer et vérifier les cas de validation sans exécuter les actions",
    "PROFILE_SCRIPT": "Exécuter réellement le script et mesurer les instructions, effets inclus",
    "OPTIMIZE_SCRIPT": "Mutualiser les calculs purs après preuve Lean",
    "CERTIFY_SCRIPT": "Vérifier avec Lean si la règle SOURCE implique la règle TARGET",
}


PORTS = {
    'DISPLAY': Port('string', 'string', 'TEXT', ('integer', 'number')),
    **{name: Port('number') for name in ('SUM', 'AVG', 'MIN', 'MAX')},
    **{name: Port('array[string]') for name in ('SEARCH', 'IMAGE', 'VIDEO', 'DOCUMENT')},
    'PYTHON': Port('array[string]', 'array[string]', 'SOURCE'),
    'UPPER': Port('string', 'string', 'TEXT'),
    'LOWER': Port('string', 'string', 'TEXT'),
    'CAPITALIZE': Port('string', 'string', 'TEXT'),
    'CHATGPT': Port('string', 'string', 'TEXT'),
    'WORDCOUNT': Port('integer', 'string', 'TEXT'),
    'LEN': Port('integer', 'string', 'VALUE', ('array[string]',)),
    'READ': Port('string'),
    'CONCATENATE': Port('string'),
    'COMPARER_VOIX': Port('array[string]'),
    'EXPORTER_VOIX': Port('string'),
    'LIST_AUDIO_PHRASES': Port('array[string]'),
    'LECTURE': Port('string', 'array[string]', 'PHRASES'),
}


WIRE_TYPES = {
    **dict.fromkeys(('UPPER', 'LOWER', 'CAPITALIZE', 'READ', 'CONCATENATE',
                     'CHATGPT', 'DISPLAY', 'WRITE', 'MOVE', 'DELETE', 'ZIP', 'COMPRESS',
                     'DECOMPRESS', 'CREATE', 'MODIFY', 'CLONER', 'AMELIORER_VOIX', 'AMELIORER_VOIX_AUTO'), 'string'),
    **dict.fromkeys(('SEARCH', 'IMAGE', 'VIDEO', 'DOCUMENT', 'SELECT', 'UNZIP'), 'array[string]'),
    **dict.fromkeys(('WORDCOUNT', 'LEN'), 'integer'),
    **dict.fromkeys(('SUM', 'AVG', 'MIN', 'MAX', 'WAIT'), 'number'),
    'REGEX': 'any', 'LECTURE': 'any',
    'LIST_AUDIO_PHRASES': 'array[string]',
    'COMPARER_VOIX': 'array[string]', 'EXPORTER_VOIX': 'string',
    'CONVERTIR_VOIX': 'any', 'EXTRAIRE_VOIX': 'filepath',
    'CONCATENATE_WAV': 'string',
    **dict.fromkeys(NETWORK_RESULTS, 'object'),
}


def language_type(operation):
    if operation == "PYTHON":
        return "ARRAY"
    if operation in SCRIPT_TOOLS:
        return "STRING"
    if operation in {"CONCATENATE_WAV", "WRITE", "DELETE"}:
        return "FILEPATH"
    if operation == "MOVE":
        return "PATH"
    return WIRE_TYPES.get(operation, "ANY").split("[")[0].upper()


MOBILE_OPERATIONS = frozenset({"UPPER", "LOWER", "CAPITALIZE", "WORDCOUNT", "DISPLAY"})
NETWORK_PERMISSION = frozenset({"CHATGPT", "REGEX", "RESEAU.PING"})
MUTATIONS = frozenset({"WRITE", "MOVE", "DELETE", "CREATE", "MODIFY", "ZIP", "UNZIP",
                       "COMPRESS", "DECOMPRESS", "CONCATENATE_WAV"})
EFFECTS = {
    "MICRO": ("Enregistrer le microphone et, sur demande, remplacer une voix locale et lire un texte",),
    "EXTRAIRE": ("Lire une photo et créer des images temporaires, avec accès Reco pour les visages",),
    **{key: (summary,) for key, summary in SCRIPT_TOOLS.items()},
    "CREATE": ("Créer un fichier",),
    "MODIFY": ("Enregistrer un fichier modifié",),
    "ZIP": ("Créer une archive ZIP",),
    "UNZIP": ("Extraire dans un nouveau dossier",),
    "COMPRESS": ("Créer un fichier gzip",),
    "DECOMPRESS": ("Décompresser vers un nouveau fichier",),
    "IMPORT": ("Charger du code Python local avec les droits du compte",),
    "PYTHON": ("Exécuter le filtre Python local avec les droits du compte",),
    "READ": ("Lire un fichier texte",),
    "CONCATENATE_WAV": ("Assembler des WAV PCM sans écraser la destination",),
    "WRITE": ("Créer un fichier sans écraser la cible",),
    "MOVE": ("Déplacer un fichier ou dossier sans écraser la destination",),
    "DELETE": ("Supprimer un fichier ordinaire",),
    "SEARCH": ("Parcourir les fichiers du dossier choisi",),
    "REGEX": ("Lire un fichier, un dossier ou une page web",
              "Enregistrer un motif si SAUVER est renseigné"),
    "IMAGE": ("Parcourir les images du dossier choisi",),
    "VIDEO": ("Parcourir les vidéos du dossier choisi",),
    "DOCUMENT": ("Parcourir les documents du dossier choisi",),
    "WAIT": ("Attendre la durée demandée",),
    "CHATGPT": ("Envoyer le texte à l’API OpenAI",),
    "LECTURE": ("Lire un document avec la voix choisie", "Préparer les WAV sur demande"),
    "CONVERTIR_VOIX": ("Créer un nouveau WAV par voix choisie",),
    "EXTRAIRE_VOIX": ("Créer un nouveau WAV avec les passages retenus",),
    "CLONER": ("Créer ou remplacer une voix nommée dans le profil local",),
    "AMELIORER_VOIX": ("Publier sous un nouveau nom une voix mieux classée",),
    "AMELIORER_VOIX_AUTO": ("Publier sous un nouveau nom une voix mieux classée",),
    "SOFTHUB.RUN": ("Demander le lancement d'un logiciel à SoftHUB",),
}
