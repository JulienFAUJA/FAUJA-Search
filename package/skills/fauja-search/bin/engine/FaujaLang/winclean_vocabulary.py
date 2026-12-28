# SPDX-License-Identifier: MPL-2.0
"""Vocabulaire de saisie WinClean. Les clés SDK restent canoniques."""

APP = "winclean"
LABEL = "WINCLEAN"

# Identifiant SDK, nom français et résumé anglais. Le fournisseur publie le résumé français.
COMMANDS = {
    "browser_cleanup": ("NETTOYER_NAVIGATEUR", "Clean selected browser data"),
    "browser_cleanup_categories": ("CATEGORIES_NAVIGATEUR", "List browser cleanup categories"),
    "browser_cleanup_plan": ("APERÇU_NETTOYAGE_NAVIGATEUR", "Preview browser cleanup targets"),
    "browsers": ("NAVIGATEURS", "List Chrome, Brave and their profiles"),
    "cache_clean": ("VIDER_CACHE", "Clear a cache category of a closed browser"),
    "cache_plan": ("APERÇU_CACHE", "Preview the cache directories"),
    "context_gps": ("CLIC_DROIT_GPS", "Show the GPS context menu status"),
    "context_gps_set": ("CONFIGURER_CLIC_DROIT_GPS", "Enable or disable the GPS context menu"),
    "context_shortcut_create": ("CRÉER_RACCOURCI_CONTEXTUEL", "Create a Windows context menu shortcut"),
    "context_shortcut_create_software": ("CRÉER_RACCOURCI_LOGICIEL", "Create a shortcut to a SoftHUB application"),
    "context_shortcut_delete": ("RETIRER_RACCOURCI_CONTEXTUEL", "Remove a WinClean context menu shortcut"),
    "context_shortcuts": ("RACCOURCIS_CONTEXTUELS", "List WinClean context menu shortcuts"),
    "context_software": ("LOGICIELS_CONTEXTUELS", "List SoftHUB applications available for shortcuts"),
    "context_spic_browser": ("SPIC_NAVIGATEUR", "Show the SPIC browser bridge status"),
    "context_spic_browser_disable": ("DÉSACTIVER_SPIC_NAVIGATEUR", "Remove the SPIC browser bridge"),
    "context_spic_browser_enable": ("ACTIVER_SPIC_NAVIGATEUR", "Install the SPIC browser bridge"),
    "context_spic_extension_open": ("OUVRIR_DOSSIER_EXTENSION_SPIC", "Open the SPIC extension folder"),
    "context_spic_images": ("SPIC_IMAGES", "Show the SPIC image shortcut status"),
    "context_spic_images_disable": ("DÉSACTIVER_SPIC_IMAGES", "Remove the SPIC shortcut for local images"),
    "context_spic_images_enable": ("ACTIVER_SPIC_IMAGES", "Enable the SPIC shortcut for local images"),
    "disk_diagnostic": ("DIAGNOSTIC_DISQUE", "Run a Windows disk or storage diagnostic"),
    "disk_usage": ("ESPACE_DISQUE", "Read the capacity and free space of a volume"),
    "hibernation_set": ("CONFIGURER_HIBERNATION", "Enable, reduce or disable Windows hibernation"),
    "power_activate": ("ACTIVER_MODE_ALIMENTATION", "Activate a Windows power plan by GUID"),
    "power_options_open": ("OUVRIR_OPTIONS_ALIMENTATION", "Open Windows power options"),
    "power_plans": ("MODES_ALIMENTATION", "List Windows power plans and the active plan"),
    "process_terminate": ("ARRÊTER_PROCESSUS", "Terminate a process identified by PID and creation time"),
    "process_terminate_group": ("ARRÊTER_GROUPE_PROCESSUS", "Terminate a group of identified processes"),
    "sdelete_favorite_create": ("SDELETE_CRÉER_FAVORI", "Create an SDelete favorite"),
    "sdelete_favorite_delete": ("SDELETE_RETIRER_FAVORI", "Remove an SDelete favorite definition"),
    "sdelete_favorite_run": ("SDELETE_LANCER_FAVORI", "Run a saved SDelete favorite"),
    "sdelete_favorite_update": ("SDELETE_MODIFIER_FAVORI", "Update an SDelete favorite"),
    "sdelete_favorites": ("SDELETE_FAVORIS", "List saved SDelete favorites"),
    "sdelete_file_5": ("SDELETE_FICHIER_5_PASSES", "Securely delete a file using five passes"),
    "sdelete_folder_add": ("SDELETE_AJOUTER_DOSSIER", "Add a saved SDelete folder"),
    "sdelete_folder_remove": ("SDELETE_RETIRER_DOSSIER", "Remove an SDelete folder from the list"),
    "sdelete_folder_update": ("SDELETE_MODIFIER_DOSSIER", "Update a saved SDelete folder"),
    "sdelete_folders": ("SDELETE_DOSSIERS", "List saved SDelete folders"),
    "sdelete_run": ("SDELETE_LANCER", "Run SDelete on a folder with configurable passes and filters"),
    "sdelete_scenario_create": ("SDELETE_CRÉER_SCÉNARIO", "Create an ordered SDelete scenario"),
    "sdelete_scenario_delete": ("SDELETE_RETIRER_SCÉNARIO", "Remove an SDelete scenario definition"),
    "sdelete_scenario_run": ("SDELETE_LANCER_SCÉNARIO", "Run a saved SDelete scenario"),
    "sdelete_scenario_update": ("SDELETE_MODIFIER_SCÉNARIO", "Update an ordered SDelete scenario"),
    "sdelete_scenarios": ("SDELETE_SCÉNARIOS", "List saved SDelete scenarios"),
    "system_snapshot": ("ÉTAT_SYSTÈME", "Read Windows system metrics and available process data"),
    "ups_battery": ("BATTERIE_ONDULEUR", "Read the UPS battery estimate"),
    "ups_configure": ("CONFIGURER_ONDULEUR", "Configure UPS thresholds and shutdown settings"),
    "ups_events": ("ÉVÉNEMENTS_ONDULEUR", "Read UPS events"),
    "ups_hid_probe": ("INTERFACES_HID_ONDULEUR", "List APC UPS HID interfaces"),
    "ups_history": ("HISTORIQUE_ONDULEUR", "Read saved UPS measurements"),
    "ups_power": ("PUISSANCE_ONDULEUR", "Read UPS load, power, voltages, frequency and overload state"),
    "ups_runtime": ("AUTONOMIE_ONDULEUR", "Read the UPS runtime estimate"),
    "ups_settings": ("PARAMÈTRES_ONDULEUR", "Read UPS thresholds and shutdown settings"),
    "ups_status": ("ÉTAT_ONDULEUR", "Read UPS status and record state changes"),
}

FIELDS = {
    "action": "ACTION", "alias": "ALIAS", "arguments": "ARGUMENTS", "browser": "NAVIGATEUR",
    "categories": "CATÉGORIES", "category": "CATÉGORIE", "confirmation": "CONFIRMATION",
    "contains": "CONTIENT", "create_time": "HEURE_CRÉATION", "date_end": "DATE_FIN",
    "date_preset": "PÉRIODE", "date_start": "DATE_DÉBUT", "enabled": "ACTIVÉ",
    "ends_with": "SE_TERMINE_PAR", "exclude_extensions": "EXTENSIONS_EXCLUES",
    "executable": "EXÉCUTABLE", "extensions": "EXTENSIONS", "favorites": "FAVORIS",
    "filters": "FILTRES", "folder": "DOSSIER", "guid": "GUID", "identifier": "IDENTIFIANT",
    "include_extensions": "EXTENSIONS_INCLUSES", "include_target": "INCLURE_CIBLE", "limit": "LIMITE",
    "low_battery_percent": "SEUIL_BATTERIE_POURCENT", "low_runtime_minutes": "SEUIL_AUTONOMIE_MINUTES",
    "members": "MEMBRES", "mode": "MODE", "name": "NOM", "new_path": "NOUVEAU_CHEMIN",
    "old_alias": "ANCIEN_ALIAS", "passes": "PASSES", "path": "CHEMIN", "pid": "PID",
    "poll_seconds": "INTERVALLE_SECONDES", "process_limit": "LIMITE_PROCESSUS", "profile": "PROFIL",
    "profiles": "PROFILS", "recursive": "RÉCURSIF", "save_runtime_minutes": "SAUVEGARDE_AUTONOMIE_MINUTES",
    "scope": "PORTÉE", "shutdown_enabled": "ARRÊT_ACTIVÉ", "shutdown_margin_minutes": "MARGE_ARRÊT_MINUTES",
    "shutdown_runtime_minutes": "ARRÊT_AUTONOMIE_MINUTES", "since_id": "DEPUIS_IDENTIFIANT",
    "software": "LOGICIEL", "starts_with": "COMMENCE_PAR", "values": "VALEURS",
    "wait_seconds": "ATTENTE_SECONDES",
}
DATE_PARTS = {"year": "année", "month": "mois", "day": "jour",
              "hour": "heure", "minute": "minute", "second": "seconde"}

CHOICES = {
    "mode": {"hot": "à_chaud", "normal": "normal", "sdelete": "sdelete",
             "sdelete_restart": "sdelete_redémarrage"},
    "scope": {"file": "fichier", "folder": "dossier", "background": "arrière_plan"},
    "action": {
        "disable_hibernation": "désactiver_hibernation", "enable_hibernation": "activer_hibernation",
        "reduced_hibernation": "réduire_hibernation", "disk_free": "espace_libre",
        "pagefileset": "configuration_fichier_échange", "pagefile": "fichier_échange",
        "recent_files_grouped_4days": "fichiers_par_dossier_4_jours",
        "recent_files_grouped_24h": "fichiers_par_dossier_24_h",
        "windows_update_cache": "cache_windows_update", "safe_diagnostics": "diagnostics_sûrs",
        "component_store": "magasin_composants", "shadow_storage": "stockage_clichés",
        "root_listing": "contenu_racine", "recent_large_files": "gros_fichiers_récents",
    },
    "date_preset": {"yesterday": "hier", "range": "plage", "last_2_days": "depuis_2_jours",
                    "day_before_yesterday": "avant_hier", "today": "aujourd_hui"},
}


def spellings(name, french):
    english = name.upper()
    return ((french, english), ("FR", "EN")) if french != english else ((english,), ())


def app_label(app):
    return LABEL if app.casefold() == APP else app


def choice_labels(name, choices, language, *, boolean=False):
    if language.upper() != "FR":
        return choices
    aliases = {"true": "vrai", "false": "faux"} if boolean else CHOICES.get(name.casefold(), {})
    return tuple(aliases.get(choice, choice) for choice in choices)


def provider_value(name, value, schema):
    """Resolve localized literals against declared fields before sending the plan."""
    name = name.casefold()
    if "anyOf" in schema:
        schema = next((item for item in schema["anyOf"] if item.get("type") != "null"), schema)
    if isinstance(value, str):
        aliases = CHOICES.get(name, {})
        allowed = schema.get("enum", aliases)
        return next((original for original in allowed
                     if value.casefold() == aliases.get(original, original).casefold()), value)
    if isinstance(value, list):
        return [provider_value(name, item, schema.get("items", {})) for item in value]
    if not isinstance(value, dict):
        return value
    fields = schema.get("properties", {})
    if fields:
        spellings = {spelling.casefold(): field for field in fields
                     for spelling in (field, FIELDS.get(field, field))}
    elif name in {"date_start", "date_end"}:
        spellings = {spelling.casefold(): field for field, french in DATE_PARTS.items()
                     for spelling in (field, french)}
    else:
        return value
    result = {}
    for entered, item in value.items():
        field = spellings.get(entered.casefold(), entered)
        if field in result:
            raise ValueError(f"Paramètre répété : {entered}")
        result[field] = provider_value(field, item, fields.get(field, {}))
    return result
