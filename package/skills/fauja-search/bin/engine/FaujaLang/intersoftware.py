# SPDX-License-Identifier: MPL-2.0
"""Consentement SoftHUB et appel des capacités SDK détenues par Reco."""

from __future__ import annotations

from pathlib import Path
import time


def external_steps(instructions, catalog):
    """Énumère les seuls verbes FAUJA qui dépendent d'un fournisseur."""
    for instruction in _instruction_tree(instructions):
        verb = catalog.resolve_verb(instruction.verb)
        if verb is not None and verb.origin != "software" and verb.capability_id:
            yield instruction, verb


def _instruction_tree(instructions):
    for instruction in instructions:
        yield instruction
        for attribute in instruction.attributes:
            yield from _attribute_steps(attribute)


def _attribute_steps(attribute):
    """Parcourt les blocs d'attributs et leurs instructions imbriquées."""
    yield from _instruction_tree(attribute.instructions)
    for child in attribute.children:
        yield from _attribute_steps(child)


def _may_have_effects(instructions, catalog, visited=frozenset()):
    """Contrôle conservateur tant que le mode d'une référence reste indéterminé.

    Les opérations inconnues sont considérées à effets. Les fonctions utilisateur
    sont inspectées, y compris lorsqu'elles proviennent d'un catalogue fourni.
    """
    safe = {"SET", "CONFIGURE", "TIMER", "FIN_TIMER", "READ", "DISPLAY", "SEARCH",
            "IMAGE", "VIDEO", "DOCUMENT", "SELECT", "IF", "IDENTIFIER", "SOFTHUB.LIST",
            "UPPER", "LOWER", "CAPITALIZE", "WORDCOUNT", "CONCATENATE", "SUM", "AVG",
            "MIN", "MAX", "LEN", "WAIT"}
    for instruction in _instruction_tree(instructions):
        verb = catalog.resolve_verb(instruction.verb)
        if verb is None:
            return True
        if verb.origin == "user-function":
            definition = catalog.user_functions.get(verb.canonical)
            if (definition is None or verb.canonical in visited
                    or _may_have_effects(definition.body, catalog, visited | {verb.canonical})):
                return True
        elif (verb.based_on or verb.canonical) not in safe:
            return True
    return False


def _required_values(instruction, verb, catalog):
    """Valide les champs d'un appel dépendant avant de demander son droit."""
    from .core import FaujaError
    from .semantic import _attributes

    errors = _attributes(catalog, verb, instruction.attributes)
    if errors:
        error = errors[0]
        raise FaujaError(int(error["line"]), int(error["column"]), str(error["message"]))
    from .identifier import identifier_options, require_supported_identifier
    options = identifier_options(instruction.attributes, verb, catalog,
                                 allow_unresolved=True, line=instruction.line)
    require_supported_identifier(options, instruction.line, allow_unresolved=True)
    return options


def preflight_external(instructions, catalog, client) -> None:
    """Vérifie toutes les dépendances FAUJA avant le premier effet du plan."""
    from .core import FaujaError

    for instruction in instructions:
        verb = catalog.resolve_verb(instruction.verb)
        if verb is not None and verb.origin == "software":
            raise FaujaError(instruction.line, 1,
                             f"verbe réservé aux commandes, non aux scripts : {instruction.verb}")
    identifier_steps = list(external_steps(instructions, catalog))
    if not identifier_steps:
        return
    first = identifier_steps[0][0]
    options = [_required_values(instruction, verb, catalog) for instruction, verb in identifier_steps]
    dynamic = [instruction for (instruction, _), configuration in zip(identifier_steps, options)
               if configuration.get("reference", {}).get("file", "").startswith("%")]
    if dynamic and (len(identifier_steps) > 1 or _may_have_effects(instructions, catalog)):
        raise FaujaError(dynamic[0].line, 1,
                         "référence dynamique : mode Reco non vérifiable avant les effets ; "
                         "utilisez un .FICHIER de référence littéral dans un script à effets, "
                         "ou séparez le calcul de référence et les effets")
    if client is None:
        raise FaujaError(first.line, 1, "identité applicative FAUJA requise pour Reco")
    try:
        published = client.discover()["capabilities"]
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise FaujaError(first.line, 1, f"catalogue SoftHUB indisponible : {error}") from error
    try:
        client._fauja_capabilities_snapshot = published
    except (AttributeError, TypeError):
        pass  # Immutable third-party clients keep the normal discovery fallback.
    for (instruction, _), configuration in zip(identifier_steps, options):
        if configuration.get('fast'):
            from .identifier import reference_capabilities
            for capability in reference_capabilities(configuration):
                entry = published.get(capability) or {}
                properties = (entry.get('input_schema') or {}).get('properties') or {}
                if 'fast' not in properties:
                    raise FaujaError(instruction.line, 1,
                                     'Mode RAPIDE non publié par Reco ; mettre à jour le fournisseur avant les effets du script')
    unique = {}
    from .identifier import reference_capabilities, REFERENCE_REQUEST
    dependencies = [(instruction, capability, verb.provider_app,
                     capability.removeprefix('sdk.'), verb.external_contract_version)
                    for (instruction, verb), configuration in zip(identifier_steps, options)
                    for capability in reference_capabilities(configuration)]
    for instruction, capability, provider, command, version in dependencies:
        entry = published.get(capability)
        if (not isinstance(entry, dict) or entry.get("app") != provider
                or entry.get("sdk_command") != command
                or (version is not None and entry.get("contract_version") != version)
                or entry.get("availability") not in (None, "installed")):
            raise FaujaError(instruction.line, 1,
                             f"capacité {provider} absente ou incompatible pour {instruction.verb} : {capability} "
                             f"({REFERENCE_REQUEST})")
        unique.setdefault(capability, (instruction, provider))
    waiting = []
    refused = False
    for capability, (instruction, provider) in unique.items():
        try:
            state = client.rpc("authorization.request", capability=capability)["state"]
        except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
            raise FaujaError(instruction.line, 1,
                             f"autorisation {provider} · {capability} indisponible : {error}") from error
        if state != "granted":
            waiting.append(f"{provider} · {capability} ({state})")
            refused |= state in {"denied", "revoked", "refused"}
    if waiting:
        heading = "autorisation refusée" if refused else "autorisation FAUJA en attente"
        raise FaujaError(first.line, 1, heading + f" pour {first.verb} : " + ", ".join(waiting)
                         + ". Décidez dans SoftHUB, puis relancez le script.")


def identify_face(source: object, client, line: int, *, base_dir: Path | None = None, cancel_event=None,
                  portrait=False, prepare=False, on_face_selection=None):
    """Revérifie le droit puis appelle Reco dans son runtime via le SDK publié."""
    from .core import ExecutionCancelled, FaujaError

    if client is None:
        raise FaujaError(line, 1, "identité applicative FAUJA requise pour Reco")
    if prepare:
        return _reco_faces(client, line, cancel_event, prepare=True)
    if not isinstance(source, (str, Path)) or not str(source).strip():
        raise FaujaError(line, 1, ".FICHIER dans le contexte .REFERENCE exige le chemin d'une image")
    path = Path(source).expanduser()
    if base_dir is not None and not path.is_absolute():
        path = base_dir / path
    try:
        path = path.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise FaujaError(line, 1, f"image de référence inaccessible : {error}") from error
    if not path.is_file():
        raise FaujaError(line, 1, ".FICHIER dans le contexte .REFERENCE doit désigner un fichier image")
    return _reco_faces(client, line, cancel_event, source={"kind": "image", "path": str(path)},
                       on_face_selection=on_face_selection,
                       **({"portrait": True} if portrait else {}))


def _reco_faces(client, line, cancel_event, *, on_face_selection=None, **parameters):
    from .core import ExecutionCancelled, FaujaError

    try:
        state = client.rpc("authorization.status", capability="sdk.reco.faces")["state"]
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise FaujaError(line, 1, f"vérification du droit Reco indisponible : {error}") from error
    if state != "granted":
        raise FaujaError(line, 1, "accord révoqué ou manquant : reco · sdk.reco.faces")
    if cancel_event is not None and cancel_event.is_set():
        raise ExecutionCancelled("Identification Reco annulée")
    try:
        response = client.submit("sdk.reco.faces", **parameters)
    except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise FaujaError(line, 1, f"appel SDK Reco impossible : {error}") from error
    job_id = response.get("id") if isinstance(response, dict) else None
    try:
        while isinstance(response, dict) and response.get("state") in {"queued", "running", "input_required"}:
            if not isinstance(job_id, str) or not job_id:
                raise FaujaError(line, 1, "réponse SDK Reco invalide : identifiant de tâche absent")
            if response["state"] == "input_required":
                request = response.get("input") or {}
                if request.get("kind") != "face" or on_face_selection is None:
                    break
                capture_id = request.get("capture_id")
                choices = request.get("choices") or ()
                allowed = {choice["id"] for choice in choices
                           if isinstance(choice, dict) and isinstance(choice.get("id"), str)}
                if not isinstance(capture_id, str) or not capture_id or not allowed:
                    raise FaujaError(line, 1, "Sélection Reco invalide.")
                face_id = on_face_selection(request)
                if cancel_event is not None and cancel_event.is_set():
                    raise ExecutionCancelled("Identification Reco annulée")
                if not isinstance(face_id, str) or face_id not in allowed:
                    raise FaujaError(line, 1, "Le visage choisi ne fait pas partie de cette capture.")
                try:
                    resumed = client.resume(job_id, capture_id=capture_id, face_id=face_id)
                except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
                    raise FaujaError(line, 1, f"reprise de la sélection Reco impossible : {error}") from error
                if not isinstance(resumed, dict) or resumed.get("id") != job_id:
                    raise FaujaError(line, 1, "Reco n’a pas repris la capture en cours.")
                response = resumed
                continue
            if cancel_event is not None:
                if cancel_event.wait(0.15):
                    raise ExecutionCancelled("Identification Reco annulée")
            else:
                time.sleep(0.15)
            try:
                response = client.status(job_id)
            except (KeyError, TypeError, ValueError, RuntimeError, OSError) as error:
                raise FaujaError(line, 1, f"suivi SDK Reco impossible : {error}") from error
        if cancel_event is not None and cancel_event.is_set():
            raise ExecutionCancelled("Identification Reco annulée")
        if not isinstance(response, dict):
            raise FaujaError(line, 1, "réponse SDK Reco invalide")
        state = response.get("state")
        if state == "cancelled":
            raise ExecutionCancelled("Identification Reco annulée")
        if state == "input_required":
            request = response.get("input") or {}
            if request.get("kind") == "authentication" or "auth_token" in request.get("fields", ()):
                raise FaujaError(line, 1, "Reco exige encore une connexion malgré le droit FAUJA : "
                                 "la délégation SDK sans compte Reco n'est pas encore livrée côté fournisseur.")
            raise FaujaError(line, 1, "Reco demande une sélection de visage : "
                             "le raccord interactif SDK vers FAUJA n'est pas encore livré.")
        if state == "failed":
            error = response.get("error") or {}
            message = error.get("message", "échec du fournisseur") if isinstance(error, dict) else str(error)
            raise FaujaError(line, 1, f"identification SDK Reco impossible : {message}")
        if state != "succeeded" or not isinstance(response.get("result"), dict):
            raise FaujaError(line, 1, "réponse SDK Reco invalide")
        return response["result"]
    finally:
        if job_id and isinstance(response, dict) and response.get("state") in {"queued", "running", "input_required"}:
            try:
                client.cancel(job_id)
            except (KeyError, TypeError, ValueError, RuntimeError, OSError):
                pass
