# SPDX-License-Identifier: MPL-2.0
"""Formes imbriquées déclarées pour les instructions de script."""


# Chaque couple (verbe, attribut) désigne une opération du catalogue.
SCRIPT_FORMS = {
    "CHERCHER": {"REGEX": "REGEX"},
    "SEARCH": {"REGEX": "REGEX"},
    "FTP": {"CONNECTER": "RESEAU.FTP.CONNECTER"},
    "RESEAU.FTP": {"CONNECTER": "RESEAU.FTP.CONNECTER"},
    "CONNECTER": {"FTP": "RESEAU.FTP.CONNECTER", "RESEAU.FTP": "RESEAU.FTP.CONNECTER"},
}
