# SPDX-License-Identifier: MPL-2.0
"""Documentation projection of the public script catalog; no execution changes."""

from FaujaLang.translation import spelling

_SEARCH = '''SEARCH:
    .DESTINATION: "."
    .WHERE:
        .TEST:
            .FIELDS:
                .SIZE:
                    .GREATER_THAN: 3'''

# The main script and its two branch files are created in the same folder.
_IF_FILES = (
    ("choix.fja", """IF:
    .TEST:
        .VALUE: 3
        .GREATER_THAN: 2
    .THEN: SCRIPT.OUI
    .ELSE: SCRIPT.NON"""),
    ("OUI.fja", """UPPER:
    .TEXT: "oui" """.rstrip()),
    ("NON.fja", """UPPER:
    .TEXT: "non" """.rstrip()),
)


def if_examples(language, catalog):
    from FaujaLang import translate_script
    files = _IF_FILES
    if language == "EN":
        files = (
            ("choice.fja", _IF_FILES[0][1].replace("SCRIPT.OUI", "SCRIPT.YES").replace("SCRIPT.NON", "SCRIPT.NO")),
            ("YES.fja", 'UPPER:\n    .TEXT: "yes"'),
            ("NO.fja", 'UPPER:\n    .TEXT: "no"'),
        )
    return tuple((filename, translate_script(source, language, catalog=catalog))
                 for filename, source in files)


# Context matters: SIZE under FIELDS is a test target, not a command argument.
_FR = {
    "WHERE": "Filtre les résultats. Placez exactement une CONDITION ou un groupe TOUTES, AU_MOINS_UNE ou NON sous ce bloc.",
    "TEST": "Compare une propriété d'un résultat. Utilisez CHAMPS, puis la propriété et son opérateur, ou CHAMP et un opérateur au même niveau.",
    "FIELDS": "Choisit la propriété à comparer : placez son opérateur sous le nom de la propriété.",
    "FIELD": "Nom de la propriété à comparer dans la forme courte du test, par exemple FILENAME ou SIZE.",
    "VALUE": "Valeur à comparer, littérale ou issue d’une variable %NOM. Ajoutez exactement un opérateur au même niveau.",
    "ALL": "Valide le groupe seulement si tous ses tests et sous-groupes réussissent.",
    "ANY": "Valide le groupe dès qu'un de ses tests ou sous-groupes réussit.",
    "NOT": "Inverse le résultat de l’unique condition ou groupe placé sous ce bloc.",
    "TYPE": "Compare la catégorie détectée à partir du type de média du fichier : IMAGE, VIDEO ou FICHIER.",
    "NAME": "Compare le nom complet du fichier, extension comprise (par exemple large.txt).",
    "FILENAME": "Compare le nom du fichier sans son extension (par exemple large pour large.txt).",
    "EXT": "Compare l’extension sans le point, par exemple txt. Les tests d’égalité ignorent la casse.",
    "FILEPATH": "Compare le chemin complet du fichier.",
    "SIZE": "Compare la taille du fichier. Un entier sans unité représente un nombre d'octets.",
    "CREATED_AT": "Compare la date de création du fichier lorsqu’elle est disponible, sous la forme textuelle ISO AAAA-MM-JJTHH:MM:SS.",
    "DIMENSIONS": "Ouvre le groupe de mesures d'une image : largeur, hauteur ou nombre de pixels.",
    "WIDTH": "Compare la largeur de l'image en pixels.",
    "HEIGHT": "Compare la hauteur de l'image en pixels.",
    "PIXEL_COUNT": "Compare le produit de la largeur et de la hauteur de l'image.",
    "DURATION": "Compare la durée de la vidéo en secondes.",
    "EQUALS": "Accepte les valeurs égales à celle indiquée.",
    "NOT_EQUALS": "Accepte les valeurs différentes de celle indiquée.",
    "GREATER_THAN": "Retient uniquement les valeurs strictement supérieures au seuil.",
    "GREATER_OR_EQUAL": "Retient les valeurs supérieures ou égales au seuil.",
    "LESS_THAN": "Retient uniquement les valeurs strictement inférieures au seuil.",
    "LESS_OR_EQUAL": "Retient les valeurs inférieures ou égales au seuil.",
    "STARTSWITH": "Vérifie le début du texte.",
    "ENDSWITH": "Vérifie la fin du texte.",
    "CONTAINS": "Vérifie que le texte contient la valeur indiquée.",
    "MATCHES": "Compare le texte à une expression régulière.",
    "REGEX": "Remplace la comparaison littérale par un motif.",
    "PATTERN": "Indique le nom du motif ou l'expression régulière à utiliser.",
}
_FALLBACK_FR = {
    "AS": "Nom de la variable qui recevra la valeur stockée ; relisez-la avec le préfixe %.",
    "DOCSTRING": "Critère de recherche sur le texte de documentation de la définition Python.",
    "RETURN_TYPE": "Critère sur l'annotation du type renvoyé par la fonction ou la méthode Python.",
    "ARG": "Critère sur un paramètre de la signature Python ; ses sous-attributs précisent ce qui est recherché.",
    "ARG_TYPE": "Critère sur l'annotation de type du paramètre Python recherché.",
    "METHOD": "Cherche une méthode dans la classe Python en appliquant les critères imbriqués à sa signature.",
    "SAVE": "Enregistre le motif pour pouvoir le réutiliser par son nom.",
    "FIND": "Texte à repérer dans le contenu avant remplacement.",
    "TEXT": "Texte qui remplacera la correspondance.",
    "GRAYSCALE": "Convertit l'image en niveaux de gris.",
    "EDGE": "Détecte les contours de l'image.",
    "ROTATE": "Fait pivoter l'image.",
    "ANNOTATE": "Ajoute une annotation visuelle à l'image.",
    "SET": "Affecte une valeur dans le contenu structuré.",
    "APPEND": "Ajoute du contenu à la fin sans remplacer le contenu déjà présent.",
    "EXTRACT_AUDIO": "Extrait la piste audio de la source vidéo.",
    "DESTINATION": "Chemin de la base SQLite où écrire les résultats de la capture.",
}

_TYPES = {
    "STRING": ("texte entre guillemets", "quoted text"),
    "INTEGER": ("entier", "integer"),
    "NUMBER": ("nombre", "number"),
    "BOOLEAN": ("booléen : VRAI ou FAUX", "boolean: TRUE or FALSE"),
    "TAILLE": ("taille de fichier : entier en octets, par exemple 3", "file size: integer in bytes, e.g. 3"),
    "FILEKIND": ("catégorie de fichier IMAGE, VIDEO ou FICHIER", "file kind IMAGE, VIDEO or FICHIER"),
    "EXT": ("extension, par exemple txt", "extension, e.g. txt"),
    "FOLDERPATH": ("chemin d'un dossier entre guillemets", "quoted folder path"),
    "FILEPATH": ("chemin d'un fichier entre guillemets", "quoted file path"),
    "DATE": ("date de création", "creation date"),
}


def search_example(language, catalog, path=()):
    from FaujaLang import translate_script
    source = _SEARCH
    if "FILENAME" in path or "MATCHES" in path or "CONTAINS" in path:
        operator = "MATCHES" if "MATCHES" in path else "CONTAINS"
        value = '"^large$"' if operator == "MATCHES" else '"large"'
        source = """SEARCH:
    .DESTINATION: "."
    .WHERE:
        .TEST:
            .FIELDS:
                .FILENAME:
                    .""" + operator + ": " + value
    elif "ALL" in path:
        source = """SEARCH:
    .DESTINATION: "."
    .WHERE:
        .ALL:
            .TEST:
                .FIELDS:
                    .SIZE:
                        .GREATER_THAN: 3
            .TEST:
                .FIELDS:
                    .FILENAME:
                        .CONTAINS: "large" """
    return translate_script(source.rstrip(), language, catalog=catalog)


def field_rows(catalog, verb, parent=()):
    for field in catalog.attributes(verb, parent):
        path = (*parent, field.canonical)
        yield path, field
        if field.children and not field.recursive:
            yield from field_rows(catalog, verb, path)


def display_path(catalog, verb, path, language):
    parts = [spelling(verb, language)]
    for depth, name in enumerate(path):
        field = catalog.resolve_attribute(verb, path[:depth], name)
        parts.append("." + (spelling(field, language) if field else name))
    return " > ".join(parts)


def field_help(field, path, language, verb=None, *, describe=None):
    """Use a supplied help catalogue for the editor, keeping the portable reference independent."""
    fr = language == "FR" or describe is not None

    def text(french, english):
        return describe(french) if describe else french if fr else english
    predicate = "WHERE" in path or path[0] in {"TEST", "ALL", "ANY", "NOT"}
    canonical = getattr(verb, "canonical", verb)
    key = field.canonical
    conditional = None
    if canonical == "IF":
        conditional = {
            "TEST": "Comparez une valeur avec un opérateur : VALEUR et un seul opérateur au même niveau. SI accepte une seule condition ou un groupe directement sous le verbe.",
            "FIELD": "Réservé aux recherches sur un résultat ; dans SI utilisez VALEUR pour la comparaison.",
            "FIELDS": "Réservé aux recherches sur un résultat ; dans SI utilisez VALEUR pour la comparaison.",
            "THEN": "Sous-script exécuté quand la condition est vraie. Exemple : SCRIPT.OUI désigne OUI.fja dans le dossier du script principal.",
            "ELSE": "Sous-script facultatif exécuté quand la condition est fausse. Exemple : SCRIPT.NON désigne NON.fja. Les fichiers référencés doivent exister, y compris pour la branche non sélectionnée.",
        }.get(key)
    elif predicate and key == "TEST":
        conditional = "Choisissez un seul sélecteur. Avec CHAMPS, placez l’opérateur sous la propriété choisie. Avec CHAMP, placez un seul opérateur au même niveau."
    description = _FR.get(key) if fr and predicate else None
    if conditional:
        if canonical == "IF":
            reserved = "Reserved for a search result. Use VALUE to compare a value in IF."
            english = {
                "TEST": "Place VALUE and exactly one operator at the same level. IF accepts one condition "
                        "or one group directly under the verb.",
                "FIELD": reserved,
                "FIELDS": reserved,
                "THEN": "Runs the subscript when the test succeeds. SCRIPT.YES refers to YES.fja "
                        "in the main script’s folder.",
                "ELSE": "Runs the optional subscript when the test fails. SCRIPT.NO refers to NO.fja. "
                        "All referenced files must exist, even if the corresponding branch does not run.",
            }[key]
        else:
            english = ("Use one selector. With FIELDS, put the operator under the selected property. "
                       "With FIELD, place a single operator at the same level as FIELD.")
        description = text(conditional, english)
    elif language not in {"FR", "EN"} or (describe and language == "EN"):
        description = dict(field.localized_summaries).get(language) or (describe(description) if description and describe else description)
    description = description or dict(field.localized_summaries).get(language)
    if not description and field.summary:
        description = field.summary if fr else "[FR] " + field.summary
    if not description and fr:
        description = _FALLBACK_FR.get(field.canonical) or _FR.get(field.canonical)
    if not description and not fr:
        description = _FALLBACK_FR.get(field.canonical) or _FR.get(field.canonical)
        if description:
            description = "[FR] " + description
    if describe and not dict(field.localized_summaries).get(language) and description:
        description = describe(description)
    kind = field.value_type
    if field.canonical in {"WHERE", "TEST", "FIELDS", "ALL", "ANY", "NOT"} and predicate:
        type_text = text("bloc indenté (pas de valeur sur cette ligne)", "indented block (no inline value)")
    elif kind == "ANY":
        type_text = (text("bloc indenté", "indented block")) if field.children else (
            text("type non précisé par le catalogue", "type not specified by catalog"))
    else:
        type_text = text(*_TYPES.get(kind, (kind, kind)))
    syntax = "." + spelling(field, language) + ":"
    if canonical == "IF" and key in {"THEN", "ELSE"}:
        syntax += " SCRIPT." + (text("OUI", "YES") if key == "THEN" else text("NON", "NO"))
        type_text = text("référence de sous-script", "script reference")
    elif predicate and key in {"STARTSWITH", "ENDSWITH", "CONTAINS"}:
        syntax += " " + ('"' + text("texte", "text") + '"')
        type_text = text("texte ou bloc REGEX > MOTIF", "text or REGEX > PATTERN block")
    elif predicate and field.children and (
            "FIELDS" in path and key not in {"FIELDS", "REGEX"} and key in _FR):
        if key in {"TYPE", "NAME", "FILENAME", "EXT", "FILEPATH", "SIZE",
                   "CREATED_AT", "DIMENSIONS", "WIDTH", "HEIGHT", "PIXEL_COUNT", "DURATION"}:
            type_text += " · " + (text("bloc de comparaison indenté", "indented comparison block"))
    elif not field.children and not field.recursive:
        syntax += " " + (text("valeur", "value"))
    if predicate:
        # The catalog exposes the shared condition tree. Describe restrictions
        # from the existing predicate compiler instead of hiding valid names.
        subject_fields = {"FIELD", "FIELDS"}
        invalid_context = ((canonical == "IF" and bool(subject_fields.intersection(path))) or
                           (canonical in {"SEARCH", "IMAGE", "VIDEO", "DOCUMENT", "SELECT"}
                            and "VALUE" in path))
        numeric_fields = {"SIZE", "WIDTH", "HEIGHT", "PIXEL_COUNT", "DURATION"}
        text_fields = {"TYPE", "NAME", "FILENAME", "EXT", "FILEPATH", "CREATED_AT"}
        numeric_operators = {"GREATER_THAN", "GREATER_OR_EQUAL", "LESS_THAN", "LESS_OR_EQUAL"}
        text_operators = {"STARTSWITH", "ENDSWITH", "CONTAINS", "MATCHES"}
        invalid_numeric = key in numeric_operators and bool(text_fields.intersection(path[:-1]))
        invalid_text = key in text_operators and bool(numeric_fields.intersection(path[:-1]))
        if invalid_context or invalid_numeric or invalid_text:
            if invalid_context:
                reason = (text("champ réservé à un autre contexte de condition", "field reserved for another predicate context"))
            elif invalid_numeric:
                reason = (text("comparaison numérique incompatible avec le champ texte", "numeric comparison incompatible with text field"))
            else:
                reason = (text("opérateur textuel incompatible avec le champ numérique", "text operator incompatible with numeric field"))
            description += (text(" — Forme refusée : ", " — Rejected form: ")) + reason + "."
            type_text = text("non accepté dans ce contexte", "not accepted in this context")
        elif key == "VALUE" and canonical == "IF":
            type_text = text("valeur littérale ou variable %NOM", "literal or %NAME variable")
        elif field.recursive:
            description += text(" Les sous-groupes reprennent CONDITION, TOUTES, AU_MOINS_UNE et NON.",
                                " Nested groups reuse TEST, ALL, ANY and NOT.")
    return description, type_text, syntax
