# SPDX-License-Identifier: MPL-2.0
"""Signatures des commandes réseau, sans import des adaptateurs."""

from __future__ import annotations

from .core import FaujaError


YES_NO = "OUI|NON"
FAMILY = "FAMILLE=AUTO|IPV4|IPV6"
DISPLAY = "AFFICHER_DANS=CONSOLE|DEBUG_IDE|SPIC|SVLC"
ATTRIBUTE_SUMMARIES = {
    "IP": "Adresse IP ou nom du serveur FTP",
    "MODE": "FTPS explicite ou FTP sans chiffrement",
    "HOTE": "Nom ou adresse IP de la machine cible",
    "DELAI": "Délai maximal en secondes",
    "DUREE": "Durée maximale en secondes. Omission : arrêt manuel",
    "INTERVALLE": "Intervalle entre les sondes en secondes, 1 par défaut pour PING",
    "NOMBRE": "Nombre de sondes, 4 par défaut",
    "SAUTS_MAX": "Nombre maximal de sauts, 30 par défaut",
    "ESSAIS_PAR_SAUT": "Nombre de sondes par saut, 3 par défaut",
    "TAILLE_MAX_MIO": "Taille maximale du fichier en mébioctets",
    "FAMILLE": "Famille d’adresses IP, AUTO par défaut",
    "RESOUDRE_NOMS": "Résoudre les noms des routeurs rencontrés",
    "INTERFACE": "Nom ou indice de l’interface réseau",
    "INCLURE_INACTIVES": "Inclure les interfaces inactives",
    "PROTOCOLE": "Protocole des connexions à lister",
    "ETAT": "Filtrer les résultats par état",
    "PORT_LOCAL": "Port local à rechercher dans les connexions",
    "PROCESSUS": "Afficher l’identifiant et le nom du processus associé",
    "NOM": "Nom DNS ou adresse à résoudre",
    "TYPE": "Type d’enregistrement DNS recherché",
    "SERVEUR": "Adresse du résolveur DNS à interroger",
    "DESTINATION": "Destination du diagnostic ou fichier de la capture",
    "PORT": "Numéro du port TCP",
    "PORTS": "Liste explicite de ports TCP, dans l’ordre attendu pour les résultats",
    "FOURNISSEUR": "Client à choisir parmi les fournisseurs VPN disponibles",
    "PROFIL": "Nom ou identifiant du profil à utiliser",
    "FILTRE": "Expression de filtrage de la capture",
    "AFFICHER": "Diffuser les résultats de la capture en direct",
    "AFFICHER_DANS": "Surface de présentation du résultat réseau",
    "LISTER": "Retourner les captures actives de l’utilisateur",
    "TERMINER": "Identifiant FAUJA de la capture à finaliser",
    "FICHIER": "Chemin du fichier de capture à analyser",
    "VUE": "Type de résultat attendu pour l’analyse de capture",
    "LIMITE": "Nombre maximal de lignes à retourner",
    "URL": "Adresse HTTP ou HTTPS du service à tester",
    "METHODE": "Méthode de requête HTTP, HEAD par défaut",
    "STATUT_ATTENDU": "Code de réponse HTTP attendu",
    "SUIVRE_REDIRECTIONS": "Suivre les redirections HTTP, OUI par défaut",
    "NOM_SERVEUR": "Nom du serveur à vérifier dans le certificat TLS",
    "SESSION": "Identifiant ou résultat d’ouverture de session FTP",
    "DISTANT": "Chemin sur le serveur FTP",
    "LOCAL": "Chemin du fichier sur le poste",
    "NOUVEAU_CHEMIN": "Chemin de destination du renommage distant",
    "ECRASER": "Autoriser le remplacement de la cible, NON par défaut",
    "EXT": "Extensions des fichiers à lister, séparées par une virgule, par exemple jpg,png",
}

DIAGNOSTIC_SIGNATURES = {
    "PING": ("Mesurer la latence et les pertes", f"HOTE* NOMBRE DELAI INTERVALLE {FAMILY}"),
    "TRACEROUTE": ("Lister les sauts réseau", f"HOTE* SAUTS_MAX ESSAIS_PAR_SAUT DELAI {FAMILY} RESOUDRE_NOMS={YES_NO}"),
    "IPCONFIG": ("Lire les paramètres des interfaces", f"INTERFACE {FAMILY} INCLURE_INACTIVES={YES_NO}"),
    "NETSTAT": ("Lister les connexions et ports locaux", f"PROTOCOLE=TCP|UDP|TOUS ETAT PORT_LOCAL PROCESSUS={YES_NO}"),
    "DNS": ("Résoudre un nom ou une adresse", "NOM* TYPE=AUTO|A|AAAA|PTR|MX|TXT|CNAME|NS|SRV SERVEUR DELAI"),
    "ROUTES": ("Lire les routes réseau", f"DESTINATION INTERFACE {FAMILY}"),
    "TEST_PORT": ("Tester la connexion TCP à un port", f"HOTE* PORT* DELAI {FAMILY}"),
    "SCAN_PORTS": ("Vérifier les ports TCP déclarés d’un hôte", f"HOTE* PORTS* DELAI {FAMILY}"),
    "VPN_LISTER": ("Lister les profils VPN", "FOURNISSEUR ETAT=TOUS|CONNECTES|DECONNECTES"),
    "VPN_ETAT": ("Lire l’état d’un profil VPN", "PROFIL* FOURNISSEUR"),
    "VPN_CONNECTER": ("Connecter un profil VPN", "PROFIL* FOURNISSEUR DELAI"),
    "VPN_DECONNECTER": ("Déconnecter un profil VPN", "PROFIL* FOURNISSEUR DELAI"),
    "CAPTURER": ("Démarrer, lister ou terminer une capture", "INTERFACE DESTINATION FILTRE DUREE TAILLE_MAX_MIO AFFICHER=LIVE LISTER=ACTIVES TERMINER"),
    "ANALYSER_CAPTURE": ("Analyser un fichier de capture", "FICHIER* FILTRE VUE=RESUME|PROTOCOLES|CONVERSATIONS|RETRANSMISSIONS|PAQUETS LIMITE"),
    "HTTP_TEST": ("Vérifier la réponse d’une URL", f"URL* METHODE=GET|HEAD STATUT_ATTENDU SUIVRE_REDIRECTIONS={YES_NO} DELAI"),
    "TLS_CERTIFICAT": ("Vérifier un certificat serveur", "HOTE* PORT NOM_SERVEUR DELAI"),
    "VOISINS": ("Lire le cache des voisins", f"INTERFACE {FAMILY} ETAT"),
}

FTP_SIGNATURES = {
    "CONNECTER": ("Ouvrir une session FTP ou FTPS par IP ou profil", "IP PORT MODE=FTPS|FTP PROFIL DELAI"),
    "ETAT": ("Consulter l’état d’une session FTP", "SESSION*"),
    "DECONNECTER": ("Fermer une session FTP", "SESSION*"),
    "LISTER": ("Lister un répertoire FTP", "SESSION* DISTANT EXT"),
    "TELECHARGER": ("Télécharger un fichier FTP", f"SESSION* DISTANT* LOCAL* ECRASER={YES_NO}"),
    "ENVOYER": ("Envoyer un fichier FTP", f"SESSION* LOCAL* DISTANT* ECRASER={YES_NO}"),
    "CREER_DOSSIER": ("Créer un dossier FTP", "SESSION* DISTANT*"),
    "RENOMMER": ("Renommer un chemin FTP", "SESSION* DISTANT* NOUVEAU_CHEMIN*"),
    "SUPPRIMER": ("Supprimer un fichier FTP ou un dossier vide", "SESSION* DISTANT*"),
}


SIGNATURES = {**{f"RESEAU.{name}": (summary, f"{signature} {DISPLAY}")
                 for name, (summary, signature) in DIAGNOSTIC_SIGNATURES.items()},
              **{f"RESEAU.FTP.{name}": values for name, values in FTP_SIGNATURES.items()}}
ALIASES = {"RESEAU.TRACEROUTE": "RESEAU.TRACERT", "RESEAU.DNS": "RESEAU.NSLOOKUP",
           **{f"RESEAU.FTP.{name}": f"FTP.{name}" for name in FTP_SIGNATURES}}
DIAGNOSTICS_AVAILABLE = frozenset({"TEST_PORT", "SCAN_PORTS", "HTTP_TEST", "TLS_CERTIFICAT",
                                  "IPCONFIG", "NETSTAT", "VOISINS", "ROUTES", "DNS", "PING", "TRACEROUTE",
                                  "VPN_LISTER", "VPN_ETAT", "VPN_CONNECTER", "VPN_DECONNECTER"})
EXECUTABLES = {f"RESEAU.FTP.{name}" for name in FTP_SIGNATURES} | {
    f"RESEAU.{name}" for name in DIAGNOSTICS_AVAILABLE
} | {"RESEAU.CAPTURER"}


def network_verbs(return_attribute):
    from .catalog import AttributeDef, VerbDef
    from .vocabulary import ATTRIBUTES, VERBS, spellings

    for canonical, (summary, signature) in SIGNATURES.items():
        attributes = []
        for token in signature.split():
            name, _, choices = token.partition("=")
            required = name.endswith("*")
            name = name.removesuffix("*")
            names, languages = spellings(name, ATTRIBUTES)
            attributes.append(AttributeDef(name, names, ATTRIBUTE_SUMMARIES.get(name, ""),
                                           choices=tuple(choices.split("|")) if choices else (),
                                           required=required, languages=languages))
        names, languages = spellings(canonical, VERBS)
        if canonical == "RESEAU.FTP.CONNECTER":
            names, languages = (*names, "FTP"), (*languages, "FR")
        if canonical == "RESEAU.CAPTURER":
            block_names, block_languages = spellings("ECRIRE_SQLITE", ATTRIBUTES)
            keep_names, keep_languages = spellings("GARDER_PCAP", ATTRIBUTES)
            attributes.append(AttributeDef("ECRIRE_SQLITE", block_names,
                "Convertir la capture finalisée en SQLite", children=(
                    AttributeDef("DESTINATION", ("DESTINATION",), required=True, value_type="FILEPATH"),
                    AttributeDef("GARDER_PCAP", keep_names, "Conserver la capture, OUI par défaut",
                                 choices=("OUI", "NON"), languages=keep_languages),
                ), languages=block_languages))
        yield VerbDef(canonical, names, "builtin", summary,
                      (*attributes, return_attribute), executable=canonical in EXECUTABLES,
                      languages=languages, result_type="OBJECT")


def options(catalog, verb, attributes, line):
    values = {}
    for attribute in attributes:
        definition = catalog.resolve_attribute(verb, (), attribute.name)
        if definition.canonical == "RETURN":
            continue
        if definition.canonical == "ECRIRE_SQLITE":
            if attribute.value is not None:
                raise FaujaError(attribute.line, 1, ".ECRIRE_SQLITE exige un bloc")
            conversion = {option.canonical: child.value for child in attribute.children
                          if (option := catalog.resolve_attribute(verb, (definition.canonical,), child.name))}
            if not conversion.get("DESTINATION"):
                raise FaujaError(attribute.line, 1, ".DESTINATION obligatoire dans .ECRIRE_SQLITE")
            if "GARDER_PCAP" in conversion and conversion["GARDER_PCAP"] not in ("OUI", "NON"):
                raise FaujaError(attribute.line, 1, ".GARDER_PCAP exige OUI ou NON")
            values[definition.canonical] = conversion
            continue
        if attribute.value is None:
            raise FaujaError(attribute.line, 1, f".{attribute.name} exige une valeur")
        values[definition.canonical] = attribute.value
    for definition in verb.attributes:
        if definition.required and definition.canonical not in values:
            raise FaujaError(line, 1, f".{definition.canonical} obligatoire")
    if verb.canonical == "RESEAU.FTP.CONNECTER":
        try:
            check_ftp_connection(values)
        except ValueError as error:
            raise FaujaError(line, 1, str(error)) from error
    if verb.canonical == "RESEAU.CAPTURER":
        capture_options = values.keys() - {"AFFICHER_DANS"}
        if capture_options & {"LISTER", "TERMINER"}:
            if len(capture_options) != 1:
                raise FaujaError(line, 1, ".LISTER et .TERMINER s’utilisent séparément du démarrage")
        else:
            for name in ("INTERFACE", "DESTINATION"):
                if name not in values:
                    raise FaujaError(line, 1, f".{name} obligatoire pour démarrer la capture")
    return values


def check_ftp_connection(values):
    if "IP" not in values and "PROFIL" not in values:
        raise ValueError(".IP ou .PROFIL obligatoire")
    if "PROFIL" in values and values.keys() & {"IP", "PORT", "MODE"}:
        raise ValueError("Choisis un profil ou une adresse IP avec ses options.")
