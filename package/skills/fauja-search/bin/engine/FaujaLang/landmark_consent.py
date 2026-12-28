# SPDX-License-Identifier: MPL-2.0
"""Permission and observations for FAUJA's managed BodyPoseReco action."""

from __future__ import annotations

from pathlib import Path
import tempfile

from .environment import managed_model


def landmark_steps(instructions, catalog):
    for instruction in instructions:
        verb = catalog.resolve_verb(instruction.verb)
        if verb is not None and (verb.based_on or verb.canonical) == "MODIFY":
            fields = {definition.canonical: attribute for attribute in instruction.attributes
                      if (definition := catalog.resolve_attribute(verb, (), attribute.name)) is not None}
            action = fields.get("ACTION")
            if (fields.get("TYPE") is not None and fields["TYPE"].value == "IMAGE"
                    and action is not None
                    and (action.value in {"LANDMARKS", "LANDMARK"}
                         or any((definition := catalog.resolve_attribute(verb, ("ACTION",), child.name))
                                is not None and definition.canonical == "LANDMARKS"
                                for child in action.children))):
                yield instruction
        for attribute in instruction.attributes:
            yield from _nested(attribute, catalog)


def _nested(attribute, catalog):
    yield from landmark_steps(attribute.instructions, catalog)
    for child in attribute.children:
        yield from _nested(child, catalog)


def preflight_landmarks(instructions, catalog, client):
    """Resolve the published command and request its right before disk effects."""
    from .core import FaujaError
    from .semantic import _attributes

    steps = list(landmark_steps(instructions, catalog))
    if not steps:
        return
    first = steps[0]
    for instruction in steps:
        verb = catalog.resolve_verb(instruction.verb)
        errors = _attributes(catalog, verb, instruction.attributes)
        if errors:
            issue = errors[0]
            raise FaujaError(int(issue["line"]), int(issue["column"]), str(issue["message"]))
    if client is None:
        raise FaujaError(first.line, 1, "identité applicative FAUJA requise pour BodyPoseReco")
    owner, capability = managed_model("BODY_POSE")
    try:
        entry = client.discover()["capabilities"].get(capability)
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise FaujaError(first.line, 1, f"catalogue SoftHUB indisponible : {error}") from error
    if (not isinstance(entry, dict) or entry.get("app") != owner
            or entry.get("sdk_command") != "bodyposereco.image_landmarks"
            or "files.read" not in entry.get("permissions", ())
            or entry.get("availability") not in (None, "installed")):
        raise FaujaError(first.line, 1,
                         f"capacité BodyPoseReco {capability} absente ou contrat incompatible")
    try:
        state = client.rpc("authorization.request", capability=capability)["state"]
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise FaujaError(first.line, 1, f"autorisation BodyPoseReco indisponible : {error}") from error
    if state != "granted":
        heading = "autorisation refusée" if state in {"denied", "revoked", "refused"} else "autorisation FAUJA en attente"
        raise FaujaError(first.line, 1,
                         f"{heading} : {owner} · {capability} ({state}). "
                         "Décidez dans SoftHUB, puis relancez le script.")


def observe_landmarks(image, client, line: int):
    """Send the current staged image; BodyPoseReco owns the model and output."""
    from .core import FaujaError

    owner, capability = managed_model("BODY_POSE")
    if client is None:
        raise FaujaError(line, 1, "identité applicative FAUJA requise pour BodyPoseReco")
    with tempfile.TemporaryDirectory(prefix="fauja-landmarks-") as folder:
        source = Path(folder) / "image.png"
        image.convert("RGB").save(source, format="PNG")
        try:
            response = client.submit(capability, source={"kind": "image", "path": str(source)})
            if isinstance(response, dict) and response.get("state") in {"queued", "running"}:
                response = client.wait(response["id"])
        except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
            code = getattr(error, "code", None)
            detail = "accord révoqué ou manquant" if code == "authorization_required" else str(error)
            raise FaujaError(line, 1, f"appel {owner} · {capability} refusé : {detail}") from error
    if isinstance(response, dict) and response.get("state") in {"failed", "cancelled", "input_required"}:
        raise FaujaError(line, 1, f"analyse BodyPoseReco interrompue : {response.get('error') or response['state']}")
    result = response.get("result") if isinstance(response, dict) and response.get("state") == "succeeded" else response
    if not isinstance(result, dict) or not isinstance(result.get("poses"), list):
        raise FaujaError(line, 1, "réponse landmarks BodyPoseReco invalide")
    return result
