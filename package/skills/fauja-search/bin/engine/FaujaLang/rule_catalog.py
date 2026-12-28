# SPDX-License-Identifier: MPL-2.0
"""Descripteurs des mots de règles pour l'IDE et la saisie Modux."""
from .core import RULE_DECLARATIONS
from .vocabulary import ATTRIBUTES, spellings


MODUX_RULE_EXAMPLES = {
    "REGLE": 'REGLE nom="GENOU_PLIE" SI=CORPS.ANGLE_GENOU_GAUCHE < 120 lifetime="SESSION"',
    "DEDUIRE": 'DEDUIRE nom="GENOU_PLIE" faits.CORPS.ANGLE_GENOU_GAUCHE=95',
    "EXPLIQUER": 'EXPLIQUER nom="GENOU_PLIE" faits.CORPS.ANGLE_GENOU_GAUCHE=95',
}


def modux_rule_path(verb, parts, value):
    """Recognize the open fact/condition names within the ordinary word syntax."""
    path = tuple(part.upper() for part in parts)
    field = path[0]
    if field == "FACTS":
        path = ("FAITS", *path[1:])
        field = "FAITS"
    if isinstance(value, dict):
        raise ValueError("Saisir les paramètres pointés sans accolades. Exemple : "
                         + MODUX_RULE_EXAMPLES[verb])
    if verb == "REGLE" and field == "SI" and len(path) > 1:
        raise ValueError("Utiliser SI suivi d'une expression. Exemple : " + MODUX_RULE_EXAMPLES[verb])
    if verb in {"DEDUIRE", "EXPLIQUER"} and field == "FAITS":
        if len(path) < 2 or type(value) not in (str, bool, int, float):
            raise ValueError("Saisir les faits par paramètres pointés sans accolades. Exemple : "
                             + MODUX_RULE_EXAMPLES[verb])
        return path
    return None


def rule_verbs(ret):
    from .catalog import VerbDef, AttributeDef

    def field(name, *, kind="STRING", repeat=False, children=()):
        names, languages = spellings(name, ATTRIBUTES) if name in ATTRIBUTES else ((name,), ("FR",))
        if name in {"FAITS", "TEMPS", "PISTE", "RAPPORT"}:
            languages = ("FR", "EN", *languages[2:])
        return AttributeDef(name, names, name.replace("_", " ").capitalize(), languages=languages,
                            children=children, required=name == "NAME", value_type=kind, repeatable=repeat)

    angle = "ANGLE_GENOU_GAUCHE"
    example_facts = (field("CORPS", kind="ANY", children=(field(angle, kind="NUMBER"),)),)

    name = field("NAME")
    settings = tuple(field(k) for k in ("OWNER", "LIFETIME", "CONTEXT", "VERSION_RULE", "VERSION_SOFTWARE"))
    query = (name, field("FAITS", kind="ANY", children=example_facts), field("TEMPS", kind="NUMBER"),
             field("PISTE"), field("SESSION"), field("RAPPORT", kind="FILEPATH"), ret)
    for verb, alias, summary in (
        ("DEDUIRE", "INFER", "Évaluer une règle ou une décision à la demande"),
        ("EXPLIQUER", "EXPLAIN", "Afficher les preuves d’une déduction"),
    ):
        yield VerbDef(verb, (verb, alias), "builtin", summary, query, executable=True,
                      languages=("FR", "EN"), effects=("Lire le catalogue et le rapport de poses indiqué",))
    fields = {
        "REGLE": ("SI", "ET", "ET_NON", "OU", "CONTINU", "PUIS", "PENDANT", "DANS", "ACTIF"),
        "DECISION": ("TYPE", "CANDIDAT", "DEFAUT"),
        "QUAND": ("ALORS", "DECLENCHEMENT"),
        "CONNAISSANCES": ("SOURCE",),
        "ASSOCIATION": ("SOURCE", "CRITERE", "SI_AMBIGUITE"),
        "ARBITRAGE": ("MOTEUR", "FOURNISSEUR", "MODE", "QUESTION", "TRANSMETTRE", "RESULTAT", "DEFAUT"),
        "MOTEUR_REGLES": ("EVALUATION", "COMPILATION", "CACHE", "OPTIMISATION", "TRAITEMENT", "PERFORMANCES",
                          "RACCOURCIS", "MUTUALISATION", "DECISION_MAKER"),
    }
    for verb in sorted(RULE_DECLARATIONS - {"RULE"}):
        names = ("REGLE", "RULE") if verb == "REGLE" else (verb,)
        attributes = (name, *settings, *(field(k, repeat=k != "SI", kind="ANY") for k in fields[verb]))
        yield VerbDef(verb, names, "builtin", "Déclarer " + verb.lower() + " pour les déductions FAUJA",
                      attributes, executable=True, languages=("FR", "EN")[:len(names)],
                      effects=("Enregistrer la définition selon sa durée de vie",))
