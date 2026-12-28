# SPDX-License-Identifier: MPL-2.0
"""Declarative desktop extensions. Discovery and completion never import user code."""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

from .catalog import AttributeDef, Catalog, VerbDef
from .core import ExecutionCancelled, VOICE_FILE_OPERATIONS
from .module_texts import MODULE, ModuleTexts, read_texts, render_texts, variant_target, verb_target


class ExtensionError(ValueError):
    pass


class MissingModules(ExtensionError):
    def __init__(self, names):
        self.modules = tuple(sorted(set(names)))
        super().__init__("Modules requis · " + ", ".join(self.modules))


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", value):
        raise ExtensionError(f"Identifiant invalide · {value!r}")
    return value.upper()


def _list(data, key):
    values = data.get(key, [])
    if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
        raise ExtensionError(f"Liste invalide · {key}")
    return tuple(values)


@dataclass(frozen=True)
class Module:
    id: str
    version: str
    name: dict
    permissions: tuple
    requires: tuple
    verbs: tuple
    variants: tuple
    digest: str
    folder: Path
    texts: ModuleTexts
    manifest: bytes
    draft_source: bytes | None = None

    def title(self, language):
        return self.texts.display(MODULE, language).label or self.id


def _regular(path):
    if path.is_symlink() or path.is_junction() or not path.is_file():
        raise ExtensionError(f"Fichier absent ou lien interdit · {path.name}")
    return path.read_bytes()


def read_module(folder):
    """API 1 admits a single Python source. Bind approval to the exact bytes executed."""
    if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
        raise ExtensionError("Dossier d’extension invalide")
    raw = _regular(folder / "module.toml")
    return _parse_module(folder, raw, _regular(folder / "main.py"))


def _parse_module(folder, raw, code):
    info = tomllib.loads(raw.decode("utf-8-sig"))
    identity = _identifier(info.get("id"))
    if (identity != folder.name.upper() or identity in {"FAUJA", "MEDIAPIPE_POSE", "MODUX", "NUDENET"}
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", identity)):
        raise ExtensionError(f"Identifiant réservé ou dossier incompatible · {identity}")
    if type(info.get("api")) is not int or info["api"] != 1 or info.get("entry") != "main.py":
        raise ExtensionError("Ce module exige une autre API ou un autre point d’entrée")
    version = info.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ExtensionError("Version attendue au format 1.0.0")
    name = info.get("name", {})
    if not isinstance(name, dict) or not all(isinstance(v, str) for v in name.values()):
        raise ExtensionError("Nom localisé invalide")
    verbs, variants = [], []
    for field in ("verbs", "variants"):
        if not isinstance(info.get(field, []), list):
            raise ExtensionError(f"Tableau attendu · {field}")
        for row in info.get(field, []):
            if not isinstance(row, dict) or not isinstance(row.get("help", ""), str):
                raise ExtensionError("Aide invalide")
            if field == "verbs":
                fields = tuple(map(_identifier, _list(row, "attributes")))
                if len(set(fields)) != len(fields):
                    raise ExtensionError("Attribut dupliqué")
                verbs.append((_identifier(row.get("name")), fields, row.get("help", "")))
            else:
                variants.append((_identifier(row.get("verb")), _identifier(row.get("value")), row.get("help", "")))
    if not verbs and not variants:
        raise ExtensionError("Module sans commande")
    texts = read_texts(info, verbs, variants)
    name = {**name, **{lang.lower(): label for lang, label in texts.translated(MODULE, "label")}}
    digest = sha256(raw + b"\0" + code).hexdigest()
    return Module(identity, version, name, _list(info, "permissions"),
                  tuple(map(_identifier, _list(info, "requires"))), tuple(verbs), tuple(variants),
                  digest, folder, texts, raw)


_TEMPLATE = b'''"""FAUJA extension. Keys passed to run() are stable across languages."""


def run(command, fields, base):
    return {"command": command, "fields": fields}
'''


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as out:
        json.dump(data, out, ensure_ascii=False)
    Path(out.name).replace(path)


_EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "modules" / "FRAMES"


class ExtensionStore:
    """One user profile. Load approved declarations in approval order, then proposals."""
    def __init__(self, home):
        self.home = Path(home)
        self.root = self.home / "extensions"
        self.state = self.home / "extensions.json"
        self.errors = {}

    def _state(self):
        try:
            data = json.loads(self.state.read_text("utf-8"))
            if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
                raise ExtensionError("Registre d’extensions invalide")
            return data
        except FileNotFoundError:
            return {}

    def describe(self, name):
        return read_module(self.root / _identifier(name))

    def draft(self, name, verb, attributes=(), *, variant=""):
        """Construct an unsaved module. Cancelling leaves the profile untouched."""
        name, verb = _identifier(name), _identifier(verb)
        folder = self.root / name
        if folder.exists() or folder.is_symlink() or folder.is_junction():
            raise ExtensionError(f"Module existant · {name}")
        fields = list(map(_identifier, attributes))
        raw = (f'id = "{name}"\nversion = "1.0.0"\napi = 1\nentry = "main.py"\n'
               f'permissions = []\nrequires = []\n\n[[verbs]]\nname = "{verb}"\n'
               f'attributes = {json.dumps(fields)}\n')
        if variant:
            raw += f'\n[[variants]]\nverb = "SEARCH"\nvalue = "{_identifier(variant)}"\n'
        return replace(_parse_module(folder, raw.encode(), _TEMPLATE), digest="")

    def has_example(self):
        return (_EXAMPLE / "module.toml").is_file() and not (self.root / _EXAMPLE.name).exists()

    def example_draft(self):
        """Open the shipped example without installing it or executing Python."""
        if not self.has_example():
            raise ExtensionError("Exemple indisponible · FRAMES")
        source = _regular(_EXAMPLE / "main.py")
        example = _parse_module(_EXAMPLE, _regular(_EXAMPLE / "module.toml"), source)
        return replace(example, folder=self.root / example.id, digest="", draft_source=source)

    def save_texts(self, module, changes):
        """Never overwrite the Python entry point or inherit consent from another digest."""
        folder = self.root / _identifier(module.id)
        if folder != module.folder or self.root.is_symlink() or self.root.is_junction():
            raise ExtensionError("Dossier d’extension invalide")
        texts = module.texts.updated(changes)
        raw = render_texts(module.manifest, texts)
        source = module.draft_source if module.draft_source is not None else _TEMPLATE
        candidate = _parse_module(folder, raw, source)
        if candidate.texts != texts:
            raise ExtensionError("Vérifiez les traductions du module.")
        Routing(self, False).register(Catalog(), candidate, qualified=True)
        if not module.digest:
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.root, prefix=".new-") as temp:
                staged = Path(temp) / module.id
                staged.mkdir()
                (staged / "module.toml").write_bytes(raw)
                (staged / "main.py").write_bytes(source)
                if folder.exists() or folder.is_symlink() or folder.is_junction():
                    raise ExtensionError(f"Module existant · {module.id}")
                staged.rename(folder)
        else:
            with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as out:
                staged = Path(out.name)
            try:
                staged.write_bytes(raw)
                current = self.describe(module.id)
                if current.digest != module.digest:
                    raise ExtensionError("Le module a changé. Rouvrez les traductions.")
                if current.manifest != raw:
                    staged.replace(folder / "module.toml")
            finally:
                staged.unlink(missing_ok=True)
        return self.describe(module.id)

    def active(self):
        accepted = {}
        for name, config in self._state().items():
            try:
                module = self.describe(name)
                if module.digest == config.get("digest"):
                    accepted[name] = module
            except (OSError, ValueError):
                continue
        return accepted

    def activate(self, name, digest, *, qualified=False):
        module = self.describe(name)
        if module.digest != digest:
            raise ExtensionError("Le module a changé. Vérifiez sa nouvelle version.")
        records = self._state()
        records[module.id] = dict(digest=digest, qualified=qualified)
        self.catalog(records)
        if module.id in self.errors:
            raise ExtensionError(self.errors[module.id])
        _save(self.state, records)

    def deactivate(self, name):
        records = self._state()
        records.pop(_identifier(name), None)
        _save(self.state, records)

    def catalog(self, records=None, *, managed=True, base=None):
        records = self._state() if records is None else records
        self.errors = {}
        catalog = base.copy() if base is not None else Catalog()
        routing = Routing(self, managed)
        folders = sorted(self.root.iterdir()) if self.root.is_dir() else []
        names = [p.name for p in folders if p.is_dir()]
        for name in dict.fromkeys([*records, *names]):
            try:
                module = self.describe(name)
                config = records.get(module.id, {})
                working = catalog.copy()
                routes = routing.register(working, module, config.get("qualified") is True)
                routing.routes.update(routes)
                routing.modules[module.id] = module
                catalog = working
            except (ValueError, OSError) as exc:
                self.errors[name] = str(exc)
        catalog.extensions = routing
        return catalog


def desktop_catalog(base=None):
    """Private desktop providers keep their existing media setup and share extensions."""
    from .vision import profile
    store = ExtensionStore(profile())
    if store.root.is_dir():
        return store.catalog(managed=False, base=base)
    return base if base is not None else Catalog()


_WORKER = """
import contextlib, json, sys
payload = json.load(sys.stdin)
namespace = {'__name__': 'fauja_extension', '__file__': payload['file']}
with contextlib.redirect_stdout(sys.stderr):
    exec(compile(payload['source'], payload['file'], 'exec'), namespace)
    result = namespace['run'](*payload['args'])
json.dump(result, sys.stdout, ensure_ascii=True, allow_nan=False)
"""


def _worker(module, command, fields, base, stop):
    # This process has the user's permissions. Isolation here is for imports, not a sandbox.
    code = _regular(module.folder / "main.py")
    if sha256(_regular(module.folder / "module.toml") + b"\0" + code).hexdigest() != module.digest:
        raise MissingModules([module.id])
    payload = json.dumps(dict(source=code.decode("utf-8-sig"), file=str(module.folder / "main.py"),
                              args=[command, fields, str(base)])).encode("ascii")
    with subprocess.Popen([sys.executable, "-I", "-c", _WORKER], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=module.folder,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        while True:
            try:
                output, err = proc.communicate(payload, timeout=.2)
                break
            except subprocess.TimeoutExpired:
                payload = None
                if stop and stop.is_set():
                    proc.kill()
                    proc.communicate()
                    raise ExecutionCancelled()
        if proc.returncode:
            raise ExtensionError(err.decode("utf-8", "replace")[-600:])
        return json.loads(output)


class Routing:
    def __init__(self, store, managed):
        self.store = store
        self.managed = managed
        self.routes = {}
        self.modules = {}
        if managed:
            from .languages import SUBJECTS
            for kind in SUBJECTS["PERSONNE"].values():
                self.routes["EXTRAIRE", kind] = ("MEDIAPIPE_POSE", "EXTRAIRE", "PERSONNE")

    def register(self, catalog, module, qualified):
        routes, collisions = {}, []

        def words(word, target, taken):
            labels = module.texts.translated(target, "label")
            names, accepted = {}, {}
            for raw in dict.fromkeys((word, *(label.upper() for _, label in labels))):
                full = f"{module.id}.{raw}"
                if taken(full):
                    raise ExtensionError(f"Nom déjà utilisé · {full}")
                if taken(raw):
                    collisions.append(full)
                    accepted[raw] = full
                else:
                    accepted[raw] = raw
                    names[raw] = "und"
                names[full] = "und"
            translated = tuple((code, accepted[label.upper()]) for code, label in labels)
            for code, local in translated:
                names[local] = code
            return tuple(names), tuple(names.values()), translated

        for word, fields, help_text in module.verbs:
            full = f"{module.id}.{word}"
            target = verb_target(word)
            names, languages, translated = words(word, target, catalog.resolve_verb)
            attrs = []
            for field in fields:
                address = target.attribute(field)
                labels = tuple((code, label.upper()) for code, label in module.texts.translated(address, "label"))
                options = {field: "und", **{label: code for code, label in labels}}
                attrs.append(AttributeDef(field, tuple(options), module.texts.display(address, "FR").description,
                                          languages=tuple(options.values()), translated_names=labels,
                                          localized_summaries=module.texts.translated(address, "description")))
            summary = module.texts.display(target, "FR").description or help_text
            verb = VerbDef(full, names, "extension", summary, tuple(attrs), executable=True, languages=languages,
                           translated_names=translated, localized_summaries=module.texts.translated(target, "description"))
            catalog.register_verb(verb)
            catalog.attributes(verb)  # Reject ambiguous translations before making the module available.
            routes[full, None] = (module.id, word, None)
        for word, value, help_text in module.variants:
            verb = catalog.resolve_verb(word)
            if not verb or verb.canonical != "SEARCH":
                raise ExtensionError(f"Variante non prise en charge · {word}")
            current = catalog.resolve_attribute(verb, (), "TYPE")
            if current is None:
                from .vocabulary import ATTRIBUTES, spellings
                labels, languages = spellings("TYPE", ATTRIBUTES)
                from .keyword_locales import ATTRIBUTE_NAMES
                current = AttributeDef("TYPE", labels, help_text, languages=languages,
                                       translated_names=ATTRIBUTE_NAMES["TYPE"])
            extra, _, _ = words(value, variant_target(value), current.choices.__contains__)
            field = replace(current, choices=current.choices + extra)
            attrs = tuple(a for a in verb.attributes if a.canonical != "TYPE") + (field,)
            catalog.register_verb(replace(verb, attributes=attrs), replace=True)
            for label in extra:
                routes[verb.canonical, label] = (module.id, verb.canonical, value)
        if collisions and not qualified:
            raise ExtensionError("Nom déjà pris. Utiliser " + ", ".join(collisions) + " ?")
        return routes

    def variant(self, operation, label, language):
        """Return a stable identity and only a spelling bound to that exact route."""
        target = self.routes.get((operation, label.upper()))
        if not target or target[0] not in self.modules or not target[2]:
            return None
        owner, _, value = target
        translated = self.modules[owner].texts.get(variant_target(value), language).label.upper() or value
        if "." in label or self.routes.get((operation, translated)) != target:
            translated = f"{owner}.{translated}"
        return target, translated

    def variant_options(self, operation, language, prefix=""):
        result = []
        for (verb, name), (owner, _, key) in self.routes.items():
            if verb == operation and owner in self.modules and name == f"{owner}.{key}":
                word = name if "." in prefix else key
                if self.routes.get((verb, word)) != self.routes[verb, name]:
                    word = name
                _, local = self.variant(verb, word, language)
                if local.startswith(prefix.upper()):
                    result.append(local)
        return tuple(result)

    def variant_text(self, operation, word, language):
        route = self.routes.get((operation, word.upper()))
        if route and route[0] in self.modules and route[2]:
            return self.modules[route[0]].texts.display(variant_target(route[2]), language)
        return None

    def documentation(self, verb, language, field=None):
        target = self.routes.get((verb.canonical, None))
        if not target or target[0] not in self.modules:
            return None
        address = verb_target(target[1])
        if field:
            address = address.attribute(field)
        return self.modules[target[0]].texts.display(address, language)

    def handles(self, operation):
        return any(verb == operation for verb, _ in self.routes)

    def resolve(self, operation, fields):
        return self.routes.get((operation, str(fields.get("TYPE", "")).upper()),
                               self.routes.get((operation, None)))

    def missing(self, names):
        active = self.store.active()
        seen, missing = set(), set()
        def visit(name, stack):
            if name in stack:
                raise ExtensionError(f"Dépendance circulaire · {name}")
            if name in seen:
                return
            seen.add(name)
            if name in {"MEDIAPIPE_POSE", "NUDENET"}:
                from .vision import installed
                if not installed(self.store.home, name):
                    missing.add(name)
                return
            if name not in active:
                missing.add(name)
            try:
                module = active.get(name) or self.store.describe(name)
            except (OSError, ValueError):
                return
            for other in module.requires:
                visit(other, stack | {name})
        for name in names:
            visit(name, set())
        return missing

    def preflight(self, program, catalog):
        from .map_commands import geo_verb

        requested, unavailable = set(), set()
        def walk(instructions):
            for item in instructions:
                verb = catalog.resolve_verb(item.verb)
                if verb:
                    op = verb.based_on or verb.canonical
                    fields = {}
                    for attr in item.attributes:
                        field = catalog.resolve_attribute(verb, (), attr.name)
                        if field:
                            fields[field.canonical] = attr.value
                    target = self.resolve(op, fields)
                    if target:
                        requested.add(target[0])
                    if self.managed:
                        if op in {"SEARCH", "VIDEO"} and "NUDENET" in fields:
                            requested.add("NUDENET")
                        # These providers are outside the current Windows manifest.
                        # A user extension of the same name cannot supply their native API.
                        if op in VOICE_FILE_OPERATIONS or op in {"MICRO", "LECTURE", "COMPARER_VOIX",
                                                               "EXPORTER_VOIX", "LIST_AUDIO_PHRASES"}:
                            unavailable.add("AUDIO")
                        if op == "EXTRAIRE" and not target:
                            unavailable.add("RECO")
                        if op == "MODUX.COMMAND":
                            unavailable.add("MODUX")
                        if geo_verb(op, ()):
                            unavailable.add("GEO")
                for attr in item.attributes:
                    walk(attr.instructions)
        walk(program)
        if requested:
            unavailable.update(self.missing(requested))
        if unavailable:
            raise MissingModules(unavailable)

    def invoke(self, target, fields, base, stop):
        owner, command, variant = target
        if missing := self.missing([owner]):
            raise MissingModules(missing)
        if owner == "MEDIAPIPE_POSE":
            from .vision import extract_person
            return extract_person(self.store.home, fields, base, stop)
        if variant:
            fields = dict(fields, TYPE=variant)
        return _worker(self.store.active()[owner], command, fields, base, stop)
