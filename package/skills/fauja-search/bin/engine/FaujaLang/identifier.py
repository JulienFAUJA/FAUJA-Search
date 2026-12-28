# SPDX-License-Identifier: MPL-2.0
"""Configuration IDENTIFIER commune à l'analyse, au préflight et à l'exécution.

Les chemins canoniques ci-dessous représentent l'AST des contextes indentés,
jamais une syntaxe d'attributs pointés. Ce module ne charge aucun modèle.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
import re
from urllib.parse import urlsplit

from .core import FaujaError


REFERENCE_REQUEST = "FAUJA-20261111-reco-reference-personne"


def reference_kind(filename: str) -> str:
    """Classer le fichier déclaré, sans lire son contenu ni une URL distante."""
    try:
        path = urlsplit(filename).path if "://" in filename else filename
    except ValueError:
        return "unknown"
    if Path(path).suffix.casefold() == ".ref":
        return "embedding"
    media_type = mimetypes.guess_type(path)[0] or ""
    return media_type.split("/", 1)[0] if media_type else "unknown"


def identifier_options(attributes, verb, catalog, *, allow_unresolved=False, line=1) -> dict:
    """Normaliser les contextes et presets sans résoudre les variables ni faire d'I/O."""
    values = dict(verb.presets)
    locations = {}
    unresolved = set()

    def fail(path, message):
        raise FaujaError(locations.get(path, line), 1, message)

    def collect(items, parent=()):
        seen = set()
        for item in items:
            definition = catalog.resolve_attribute(verb, parent, item.name)
            if definition is None:
                raise FaujaError(item.line, 1, f"attribut incompatible : {item.name}")
            path = parent + (definition.canonical,)
            if path in seen:
                raise FaujaError(item.line, 1, f"attribut répété : {item.name}")
            seen.add(path)
            if path == ("RETURN",):
                continue
            locations[path] = item.line
            values[path] = item.value
            if isinstance(item.value, str) and not item.quoted and item.value.startswith("%"):
                unresolved.add(path)
            if item.instructions:
                fail(path, "IDENTIFIER n'accepte pas d'instructions dans ses attributs")
            if path == ("REFERENCE",):
                if item.value is not None:
                    fail(path, ".REFERENCE exige un contexte indenté contenant .FICHIER")
                collect(item.children, path)
            elif item.children:
                fail(path, f".{item.name} exige une valeur, pas un contexte")

    collect(attributes)
    # Les presets d'alias peuvent eux aussi référencer une variable.
    unresolved.update(path for path, value in verb.presets
                      if isinstance(value, str) and value.startswith("%") and path not in locations)

    def text(path, label, *, required=False):
        if path not in values:
            if required:
                fail(path, f".{label} obligatoire")
            return None
        value = values[path]
        if not isinstance(value, str) or not value.strip():
            fail(path, f".{label} exige une valeur non vide")
        return value.strip()

    type_name = text(("TYPE",), "TYPE", required=True)
    if type_name != "VISAGE" and not (allow_unresolved and ("TYPE",) in unresolved):
        fail(("TYPE",), f"valeur incompatible : {type_name}")
    prepare = text(("PRECHARGER",), "PRECHARGER")
    if prepare is not None:
        if prepare != "OUI" or set(values) - {("TYPE",), ("PRECHARGER",)}:
            fail(("PRECHARGER",), ".PRECHARGER: OUI s'utilise seul avec .TYPE: VISAGE")
        return {"source": None, "prepare": True}
    file_path = ("REFERENCE", "FILE")
    if file_path not in values and ("SOURCE",) in values and ("REFERENCE",) not in values:
        fail(("SOURCE",), "migration IDENTIFIER : placez l'image sous .REFERENCE: puis .FICHIER: dans le contexte indenté ; .SOURCE désigne les médias à parcourir")
    filename = text(file_path, "FICHIER dans le contexte .REFERENCE", required=True)
    if "://" in filename:
        fail(file_path, ".FICHIER de référence exige un chemin local ; les URL de médias appartiennent à .SOURCE")
    timestamp = text(("REFERENCE", "VISIBLE_TIMESTAMP"), "VISIBLE_TIMESTAMP")
    index_text = text(("REFERENCE", "INDEX"), "INDEX")
    save_path = text(("REFERENCE", "SAVE"), "ENREGISTRER")
    source = text(("SOURCE",), "SOURCE")
    recursive = text(("RECURSIVE",), "RECURSIF")
    fast = text(("FAST",), "RAPIDE")
    portrait = text(("PORTRAIT",), "PORTRAIT")

    kind = None if allow_unresolved and file_path in unresolved else reference_kind(filename)
    if kind is not None and kind not in {"image", "video", "embedding"}:
        fail(file_path, ".FICHIER de référence exige une image, une vidéo ou un embedding .ref")
    if timestamp is not None and not (allow_unresolved and ("REFERENCE", "VISIBLE_TIMESTAMP") in unresolved):
        if re.fullmatch(r"\d{2}:[0-5]\d:[0-5]\d", timestamp) is None:
            fail(("REFERENCE", "VISIBLE_TIMESTAMP"), ".VISIBLE_TIMESTAMP exige HH:MM:SS")
    if kind == "video" and timestamp is None:
        fail(file_path, "une vidéo de référence exige .VISIBLE_TIMESTAMP")
    if timestamp is not None and kind is not None and kind != "video":
        fail(("REFERENCE", "VISIBLE_TIMESTAMP"), ".VISIBLE_TIMESTAMP s'applique uniquement à une vidéo de référence")
    index = None
    if index_text is not None:
        if kind == "embedding":
            fail(("REFERENCE", "INDEX"), ".INDEX ne s'applique pas à un embedding .ref")
        if not (allow_unresolved and ("REFERENCE", "INDEX") in unresolved):
            if re.fullmatch(r"[1-9]\d*", index_text) is None:
                fail(("REFERENCE", "INDEX"), ".INDEX exige un entier à partir de 1")
            index = int(index_text)
        else:
            index = index_text
    if save_path is not None and not (allow_unresolved and ("REFERENCE", "SAVE") in unresolved):
        if "://" in save_path or Path(save_path).suffix.casefold() != ".ref":
            fail(("REFERENCE", "SAVE"), ".ENREGISTRER exige un chemin local de fichier .ref")
    if recursive is not None:
        if source is None:
            fail(("RECURSIVE",), ".RECURSIF exige une .SOURCE dossier")
        if recursive not in {"OUI", "NON", "YES", "NO"}:
            fail(("RECURSIVE",), ".RECURSIF exige OUI ou NON")
        if source is not None and "://" in source:
            fail(("RECURSIVE",), ".RECURSIF s'applique uniquement à une .SOURCE dossier")
    if fast is not None and not (allow_unresolved and ("FAST",) in unresolved):
        if fast not in {"OUI", "NON", "YES", "NO", "INDEX"}:
            fail(("FAST",), ".RAPIDE exige OUI, NON ou INDEX")
        if fast in {"OUI", "YES", "INDEX"}:
            if source is None:
                fail(("FAST",), ".RAPIDE exige une .SOURCE à comparer, pas une recherche d'identité")
            if kind == "video":
                fail(("FAST",), ".RAPIDE exige une référence image ou .ref du mode rapide")
    if portrait is not None:
        if portrait not in {"OUI", "NON"}:
            fail(("PORTRAIT",), ".PORTRAIT exige OUI ou NON")
        if portrait == "OUI" and (kind not in {None, "image"} or source or index_text or timestamp or save_path):
            fail(("PORTRAIT",), ".PORTRAIT: OUI exige une photo individuelle à identifier")
    if source is not None and "://" in source:
        try:
            url = urlsplit(source)
            valid = url.scheme in {"http", "https"} and bool(url.hostname)
        except ValueError:
            valid = False
        if not valid:
            fail(("SOURCE",), ".SOURCE URL exige HTTP(S) et un hôte valide")
    return {"reference": {"file": filename, "visible_timestamp": timestamp,
                          "index": index, "save_path": save_path},
            "source": source, "recursive": recursive in {"OUI", "YES"},
            **({"fast": True} if fast in {"OUI", "YES", "INDEX"} else {}),
            **({"indexed": True} if fast == "INDEX" else {}),
            **({"portrait": True} if portrait == "OUI" else {})}


def require_supported_identifier(options, line=1, *, allow_unresolved=False):
    """Reject remote orchestration that is not provided by the local Reco contract.

    Local modes are checked against actual discovery and exact consent during
    preflight; published reference commands must no longer be blocked statically.
    """
    source = options['source']
    if source and '://' in source:
        raise FaujaError(line, 1, 'SOURCE distante : fournisseur de médias non raccordé ; '
                         'utilisez un fichier ou dossier local pour la comparaison Reco.')


def reference_capabilities(options):
    """List the exact commands needed by one mode before any script effects."""
    if options.get("prepare"):
        return ['sdk.reco.faces']
    reference = options["reference"]
    filename = reference["file"]
    unresolved = filename.startswith("%")
    advanced = (options["source"] is not None or reference["save_path"] is not None
                or reference["index"] is not None or reference["visible_timestamp"] is not None
                or (not unresolved and reference_kind(filename) != "image"))
    if advanced:
        commands = ['reference_load' if reference_kind(filename) == 'embedding' else 'reference_create']
        if filename.startswith('%'):
            commands = ['reference_create', 'reference_load']
        if reference['save_path'] is not None:
            commands.append('reference_save')
        commands.append('reference_compare' if options['source'] is not None else 'reference_identify')
        return ['sdk.reco.' + command for command in commands]
    return ['sdk.reco.faces']


def resolve_identifier_presets(verb, variables, verb_results, line):
    """Résoudre aussi les valeurs figées d'alias avec le résolveur du langage."""
    from dataclasses import replace
    from .core import Attribute
    from .return_values import resolve_attributes

    resolved = resolve_attributes([Attribute(path[-1], value, line) for path, value in verb.presets],
                                  variables, None, verb_results)
    return replace(verb, presets=tuple((path, attribute.value)
                                      for (path, _), attribute in zip(verb.presets, resolved)))
