# SPDX-License-Identifier: MPL-2.0
"""Adaptation de résultats déjà obtenus par les voies FAUJA autorisées."""
import json
import math
from pathlib import Path

from .core import FaujaError, ExecutionCancelled
from .rule_compiler import scalar
from .rule_pose import PoseFacts

NAMES = {
    "upright_torso": "TORSE_VERTICAL", "horizontal_torso": "TORSE_HORIZONTAL",
    "standing_supported": "DEBOUT_EN_APPUI", "standing_upright_legs": "DEBOUT_JAMBES_VERTICALES",
    "crouching_deep": "ACCROUPISSEMENT_BAS", "crouching_near_knee_height": "ACCROUPISSEMENT_HAUTEUR_GENOUX",
    "standing": "DEBOUT", "sitting": "ASSIS", "lying": "ALLONGE",
    "kneeling": "A_GENOUX", "crouching": "ACCROUPI",
    "body_translating": "DEPLACEMENT", "walking_speed": "VITESSE_MARCHE", "running_speed": "VITESSE_COURSE",
}
for side, m, f in (("left", "GAUCHE", "GAUCHE"), ("right", "DROIT", "DROITE")):
    for source, alias in {
        "hip_open": f"HANCHE_{f}_OUVERTE", "hip_folded": f"HANCHE_{f}_FLECHIE",
        "leg_straight": f"JAMBE_{f}_TENDUE", "leg_down": f"JAMBE_{f}_DESCENDANTE",
        "knee_bent": f"GENOU_{m}_PLIE", "knee_flexed": f"GENOU_{m}_FLECHI",
        "leg_spread": f"JAMBE_{f}_ECARTEE", "leg_not_spread": f"JAMBE_{f}_NON_ECARTEE",
        "thigh_horizontal": f"CUISSE_{f}_HORIZONTALE", "leg_horizontal": f"JAMBE_{f}_HORIZONTALE",
        "shin_horizontal": f"TIBIA_{m}_HORIZONTAL", "shin_down": f"TIBIA_{m}_DESCENDANT",
        "seated_leg": f"JAMBE_{f}_EN_ASSISE", "kneeling_leg": f"JAMBE_{f}_AGENOUILLEE",
        "arm_raised": f"BRAS_{m}_LEVE", "arm_lowered": f"BRAS_{m}_BAISSE",
        "arm_horizontal": f"BRAS_{m}_HORIZONTAL", "elbow_straight": f"COUDE_{m}_TENDU",
        "elbow_bent": f"COUDE_{m}_PLIE", "hand_open": f"MAIN_{f}_OUVERTE",
        "hand_closed": f"MAIN_{f}_FERMEE", "stride_projection": f"PROJECTION_PAS_{m}",
    }.items():
        NAMES[side + "_" + source] = alias


def put(facts, name, value, line):
    if name in facts:
        raise FaujaError(line, 1, f"Fait répété : {name}")
    if (value is not None and type(value) not in (str, bool, int, float)
            or isinstance(value, float) and not math.isfinite(value)):
        raise FaujaError(line, 1, f"Valeur scalaire attendue : {name}")
    facts[name] = value


def add_facts(facts, attrs, line):
    for a in attrs:
        name, raw = a.name, a.value
        if name == "FAITS":
            if a.children:
                add_facts(facts, a.children, a.line)
                continue
            if not isinstance(raw, dict):
                raise FaujaError(line, 1, ".FAITS attend un bloc indenté sans accolades ou une observation existante")
            add_mapping(facts, raw, line)
        elif name == "VISAGE" and isinstance(raw, dict):
            recognition = raw.get("recognition", raw)
            identity = raw.get("identity")
            if isinstance(identity, dict):
                identity = identity.get("name")
            if isinstance(recognition, dict) and "action" in recognition:
                identity = recognition.get("display_name") if recognition["action"] == "recognized" else None
            if raw.get("ambiguous") or not isinstance(identity, str) or not identity.strip():
                identity = None
            put(facts, "VISAGE.IDENTITE", identity, line)
        elif name == "CORPS" and isinstance(raw, dict):
            add_mapping(facts, {"CORPS": raw}, line)
        else:
            if a.children or raw is None:
                raise FaujaError(a.line, 1, f"Valeur attendue pour .{name}")
            put(facts, name, scalar(raw, a.quoted), a.line)


def add_mapping(facts, data, line):
    for key, value in data.items():
        if not isinstance(key, str):
            raise FaujaError(line, 1, "Nom de fait attendu")
        if key.upper() == "CORPS" and isinstance(value, dict):
            body(facts, value.get("facts", value), line)
            if isinstance(facts, PoseFacts):
                facts.attach(value, value)
        else:
            put(facts, key.upper(), value, line)


def body(facts, data, line):
    if not isinstance(data, dict):
        raise FaujaError(line, 1, "Faits BodyPoseReco invalides")
    for key, value in data.items():
        if isinstance(value, (dict, list)):
            continue
        put(facts, "CORPS." + NAMES.get(key.lower(), key.upper()), value, line)


def observations(path, cancel, line):
    source = Path(path).expanduser().resolve(strict=True)
    if not source.is_file() or source.stat().st_size > 64 * 1024 * 1024:
        raise FaujaError(line, 1, "Rapport JSON attendu (64 Mio maximum)")
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("frames"), list):
        raise FaujaError(line, 1, "Rapport BodyPoseReco invalide")
    for frame in data["frames"]:
        if cancel is not None and cancel.is_set():
            raise ExecutionCancelled("Lecture du rapport annulée")
        if not isinstance(frame, dict) or not isinstance(frame.get("people"), list):
            raise FaujaError(line, 1, "Observations BodyPoseReco invalides")
        for person in frame["people"]:
            if isinstance(person, dict) and person.get("tentative") is True:
                continue
            if not isinstance(person, dict) or person.get("track_id") in (None, ""):
                raise FaujaError(line, 1, "Identifiant de suivi absent")
            facts = PoseFacts()
            body(facts, person.get("facts"), line)
            facts.attach(person, frame)
            yield (str(frame.get("session_id", source)), str(person["track_id"]), frame.get("timestamp_ms"),
                   facts, bool(person.get("ambiguous") or person.get("reacquired")))
