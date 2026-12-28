# SPDX-License-Identifier: MPL-2.0
"""Configuration et durées de vie. Le profil ne contient jamais les observations."""
from contextlib import closing
from dataclasses import dataclass, field, astuple
import hashlib
import json
from pathlib import Path
import sqlite3

from .environment import config_path
from .core import FaujaError
from .rule_compiler import Node, unique, text

DEFAULTS = {"OWNER": "FAUJA", "CONTEXT": "COMPUTER", "LIFETIME": "ALL_TIME"}
KEYS = {*DEFAULTS, "VERSION_RULE", "VERSION_SOFTWARE"}
DURABLE = {"ALL_TIME", "VERSION_RULE", "VERSION_SOFTWARE"}


@dataclass
class RuleSession:
    """Trusted calling context. A fact supplied in a script can never select this identity."""
    caller: str = "FAUJA"
    lan: bool = False
    versions: dict = field(default_factory=dict)
    definitions: dict = field(default_factory=dict)
    history: dict = field(default_factory=dict)
    memo: dict = field(default_factory=dict)
    snapshot: tuple = ()
    arbiter: object = None
    profile: Path | None = None
    isolated: bool = False

    def software_version(self, owner):
        if owner in self.versions:
            return self.versions[owner]
        if owner == "FAUJA":
            from fauja import __version__
            return __version__
        return None

    def allowed(self, meta):
        context = meta["CONTEXT"]
        if self.lan:
            return context == "LAN"
        return (context in {"LAN", "COMPUTER"}
                or context == "FAUJA" and self.caller.upper() in {"FAUJA", "MODUX"}
                or context == "OWNER" and self.caller.upper() == meta["OWNER"])


def decode_node(entry):
    name, value, children, line, quoted = entry
    return Node(name, value, tuple(map(decode_node, children)), line, quoted)


def check_meta(meta, line):
    if (not all(isinstance(v, str) and v.strip() for v in meta.values())
            or not meta["OWNER"].isidentifier() or meta["CONTEXT"] not in {"OWNER","FAUJA","COMPUTER","LAN"}
            or meta["LIFETIME"] not in DURABLE | {"SESSION", "SCRIPT"}):
        raise FaujaError(line, 1, "Configuration OWNER, CONTEXT ou LIFETIME invalide")


class Registry:
    def __init__(self, session):
        self.session = session
        self.entries, self.saved, self.transient = {}, {}, {}
        self.hidden = set()
        self.defaults = DEFAULTS.copy()
        self.overrides = {}
        if session.isolated:
            self.defaults["LIFETIME"] = "SCRIPT"
            return
        self.path = (session.profile or config_path().parent).absolute() / "rules.sqlite"
        config = self.path.with_name("rules.json")
        if config.is_file():
            options = json.loads(config.read_text(encoding="utf-8-sig"))
            if not isinstance(options, dict) or set(options) - {"DEFAULTS", "RULES"}:
                raise ValueError("rules.json attend DEFAULTS et RULES")
            overrides = options.get("RULES", {})
            defaults = options.get("DEFAULTS", {})
            if not isinstance(overrides, dict) or not isinstance(defaults, dict) or set(defaults) - DEFAULTS.keys():
                raise ValueError("Configuration des règles invalide")
            self.defaults.update(defaults)
            check_meta(self.defaults, 1)
            for name, override in overrides.items():
                if not isinstance(override, dict) or set(override) - KEYS:
                    raise ValueError(f"Configuration de règle invalide : {name}")
                check_meta(self.defaults | override, 1)
                self.overrides[name.upper()] = override
        if self.path.is_file():
            stat = self.path.stat()
            stamp = (self.path, stat.st_ino, stat.st_mtime_ns, stat.st_size)
            if not session.snapshot or session.snapshot[0] != stamp:
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    records = {}
                    for key, raw in db.execute("SELECT id, document FROM rules"):
                        meta, body = json.loads(raw)
                        records[key] = (meta, tuple(map(decode_node, body)))
                    session.snapshot = (stamp, records)
            for key, (meta, body) in session.snapshot[1].items():
                self._load(key, meta, body)
        for key, (meta, nodes) in session.definitions.items():
            self._load(key, meta, nodes)

    def _load(self, key, meta, nodes):
        name = key.partition(":")[2]
        effective = meta | self.overrides.get(name, {})
        if not self.session.allowed(effective):
            self.hidden.add(key)
            return
        mode = meta["LIFETIME"]
        if mode == "VERSION_RULE" and meta["VERSION_RULE"] != effective["VERSION_RULE"]:
            return
        if mode == "VERSION_SOFTWARE" and meta["VERSION_SOFTWARE"] != self.session.software_version(meta["OWNER"]):
            return
        self.entries[key] = (effective, nodes)

    def declare(self, kind, name, args, line):
        settings = unique([a for a in args if a.name in KEYS], KEYS)
        meta = self.defaults | self.overrides.get(name, {})
        for k, a in settings.items():
            text(a)
            meta[k] = a.value if k.startswith("VERSION_") else text(a)
        check_meta(meta, line)
        key = kind + ":" + name
        body = tuple(a for a in args if a.name not in KEYS)
        if not body:
            raise FaujaError(line, 1, f"Définition vide : {name}")
        mode = meta["LIFETIME"]
        if self.session.isolated and mode != "SCRIPT":
            raise FaujaError(line, 1, "Seules les règles SCRIPT sont disponibles dans ce contexte")
        if key in self.hidden or not self.session.allowed(meta):
            raise FaujaError(line, 1, "Règle inaccessible dans ce contexte")
        caller = self.session.caller.upper()
        if caller not in {"FAUJA", "MODUX"} or self.session.lan:
            prior = self.entries.get(key)
            if caller != meta["OWNER"] or prior and prior[0]["OWNER"] != caller:
                raise FaujaError(line, 1, "Seul le propriétaire peut modifier cette règle")
        if mode == "VERSION_RULE":
            meta.setdefault("VERSION_RULE", hashlib.sha256(repr(body).encode()).hexdigest())
        if mode == "VERSION_SOFTWARE":
            version = self.session.software_version(meta["OWNER"])
            if not version or meta.setdefault("VERSION_SOFTWARE", version) != version:
                raise FaujaError(line, 1, "Version du propriétaire inconnue ou incompatible")
        self.entries[key] = (meta, body)
        if mode in DURABLE:
            self.saved[key] = json.dumps([meta, [astuple(node) for node in body]], ensure_ascii=False)
        elif mode == "SESSION":
            self.transient[key] = (meta, body)

    def commit(self):
        if self.saved:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY, document TEXT NOT NULL)")
                db.executemany("INSERT INTO rules VALUES(?,?) ON CONFLICT(id) DO UPDATE SET document=excluded.document "
                               "WHERE document<>excluded.document", self.saved.items())
            for key in self.saved:
                self.session.definitions.pop(key, None)
            self.session.snapshot = ()
        self.session.definitions.update(self.transient)
