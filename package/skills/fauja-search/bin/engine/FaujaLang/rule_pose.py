# SPDX-License-Identifier: MPL-2.0
"""Mesures complémentaires à partir des repères normalisés de BodyPoseReco."""
import math


SIDES = (("LEFT", "GAUCHE"), ("RIGHT", "DROIT"))
MEASURES = {"CORPS." + key for key in (
    "ORIENTATION", "INCLINAISON_BUSTE", "DIRECTION_TETE", "POIGNETS_SOUS_EPAULES",
    "UN_POIGNET_SOUS_BASSIN",
    *(pattern.format(side) for _, side in SIDES for pattern in (
        "ANGLE_GENOU_{}", "ANGLE_COUDE_{}", "DISTANCE_HANCHE_TALON_{}", "DISTANCE_POIGNET_HANCHE_{}",
        "GENOU_{}_SOUS_HANCHE", "GENOU_{}_AU_DESSUS_HANCHE")),
)}


def finite(value):
    return type(value) in (float, int) and abs(value) < 1e12


def angle(a, b, c):
    if not (a and b and c):
        return None
    ux, uy = a[0] - b[0], a[1] - b[1]
    vx, vy = c[0] - b[0], c[1] - b[1]
    if min(math.hypot(ux, uy), math.hypot(vx, vy)) < 1:
        return None
    return math.degrees(math.atan2(abs(ux * vy - uy * vx), ux * vx + uy * vy))


def orientation(left, right, tilt):
    """Adaptation de is_validated_body_rotation_y. z décroît vers la caméra."""
    if left[2] is None or right[2] is None:
        return None
    dx, dy, dz = (a - b for a, b in zip(left, right))
    span = math.hypot(dx, dy, dz)
    if span < 1 or abs(tilt) > 120:
        return None
    if abs(tilt) >= 60:
        if abs(dy) >= .5 * span:
            return "COTE"
        if abs(dz) < .5 * span:
            return None
        return "VENTRE" if (dz < 0) == (tilt < 0) else "DOS"
    if abs(dx) >= .5 * span:
        return "FACE" if dx > 0 else "DOS"
    if abs(dz) >= .5 * span:
        return "PROFIL_GAUCHE" if dz < 0 else "PROFIL_DROIT"
    return None


def measurements(points, width, height, roll):
    if not (isinstance(points, dict) and finite(width) and finite(height)
            and width > 0 and height > 0 and finite(roll)):
        return {}
    cs, sn = math.cos(math.radians(-roll)), math.sin(math.radians(-roll))

    def point(name):
        p = points.get(name)
        if not isinstance(p, dict):
            return None
        quality = p.get("quality", p.get("visibility"))
        x, y, z = p.get("x"), p.get("y"), p.get("z")
        if not (finite(quality) and .5 <= quality <= 1 and finite(x) and finite(y)):
            return None
        x, y = x * width, y * height
        return cs*x - sn*y, sn*x + cs*y, z*width if finite(z) else None

    shoulders = [point(side + "_SHOULDER") for side, _ in SIDES]
    hips = [point(side + "_HIP") for side, _ in SIDES]
    wrists = [point(side + "_WRIST") for side, _ in SIDES]
    result = {}
    length = None
    if all(shoulders + hips):
        dx, dy = (sum(s[i] - h[i] for s, h in zip(shoulders, hips)) / 2 for i in (0, 1))
        if math.hypot(dx, dy) >= 1:
            length = math.hypot(dx, dy)
            tilt = math.degrees(math.atan2(dx, -dy))
            result["INCLINAISON_BUSTE"] = tilt
            result["ORIENTATION"] = orientation(*shoulders, tilt)
            if 60 <= abs(tilt) <= 120:
                result["DIRECTION_TETE"] = "GAUCHE" if tilt < 0 else "DROITE"
    if all(shoulders + wrists):
        result["POIGNETS_SOUS_EPAULES"] = all(w[1] > s[1] for w, s in zip(wrists, shoulders))
    if all(hips):
        middle = sum(h[1] for h in hips) / 2
        if any(w and w[1] > middle for w in wrists):
            result["UN_POIGNET_SOUS_BASSIN"] = True
        elif all(wrists):
            result["UN_POIGNET_SOUS_BASSIN"] = False
    for i, (side, label) in enumerate(SIDES):
        hip, wrist = hips[i], wrists[i]
        knee, ankle = point(side + "_KNEE"), point(side + "_ANKLE")
        result["ANGLE_GENOU_" + label] = angle(hip, knee, ankle)
        result["ANGLE_COUDE_" + label] = angle(shoulders[i], point(side + "_ELBOW"), wrist)
        if hip and knee:
            result[f"GENOU_{label}_SOUS_HANCHE"] = knee[1] > hip[1]
            result[f"GENOU_{label}_AU_DESSUS_HANCHE"] = knee[1] < hip[1]
        if length:
            for prefix, target in (("HANCHE_TALON", point(side + "_HEEL")), ("POIGNET_HANCHE", wrist)):
                if target:
                    result[f"DISTANCE_{prefix}_{label}"] = math.dist(hip[:2], target[:2]) / length
    return {"CORPS." + key: value for key, value in result.items() if value is not None}


class PoseFacts(dict):
    """Une seule conversion par observation, au premier accès à une mesure absente."""
    geometry = None

    def attach(self, person, frame):
        if isinstance(person.get("points"), dict):
            camera = frame.get("camera_motion") or {}
            roll = camera.get("roll_degrees", 0) if isinstance(camera, dict) else None
            self.geometry = person["points"], frame.get("width"), frame.get("height"), roll

    def get(self, key, default=None):
        if self.geometry and key in MEASURES and key not in self:
            for name, value in measurements(*self.geometry).items():
                self.setdefault(name, value)
            self.geometry = None
        return super().get(key, default)
