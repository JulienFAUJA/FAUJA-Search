# SPDX-License-Identifier: MPL-2.0
"""Read extension documentation without importing Qt, a TOML writer or the extension."""

from __future__ import annotations

from dataclasses import dataclass
import tomllib

from .languages import LANGUAGES, REFERENCE_LANGUAGES, check_language


@dataclass(frozen=True)
class TextTarget:
    """A stable address inside translations.<language>, independent of display names."""
    path: tuple[str, ...] = ()

    @property
    def fields(self):
        return ("keyword" if self.path else "name", "description", "help", "tutorial")

    @property
    def label(self):
        return ".".join(self.path[1::2])

    def attribute(self, key):
        return TextTarget((*self.path, "attributes", key))


MODULE = TextTarget()


def verb_target(name):
    return TextTarget(("verbs", name))


def variant_target(name):
    return TextTarget(("variants", name))


def targets(verbs, variants):
    yield MODULE
    for name, fields, _ in verbs:
        target = verb_target(name)
        yield target
        for field in fields:
            yield target.attribute(field)
    for _, value, _ in variants:
        yield variant_target(value)


@dataclass(frozen=True)
class Text:
    """The first field is a free-form name for the module, a FAUJA word elsewhere."""
    label: str = ""
    description: str = ""
    help: str = ""
    tutorial: str = ""

    def values(self):
        return self.label, self.description, self.help, self.tutorial

    def missing(self, target):
        return tuple(key for key, value in zip(target.fields, self.values()) if not value.strip())


@dataclass(frozen=True)
class ModuleTexts:
    targets: tuple[TextTarget, ...]
    items: dict[tuple[TextTarget, str], Text]

    def get(self, target, language):
        return self.items.get((target, check_language(language)), Text())

    def translated(self, target, field):
        return tuple((code, value) for code in LANGUAGES
                     if (value := getattr(self.get(target, code), field)))

    def display(self, target, language):
        choices = [self.get(target, code) for code in dict.fromkeys((language, "EN", "FR", *LANGUAGES))]
        return Text(*(next((s for s in values if s.strip()), "") for values in
                      zip(*(choice.values() for choice in choices))))

    def gaps(self, languages=LANGUAGES):
        """Walk language first to finish the reference texts before optional translations."""
        for code in languages:
            for target in self.targets:
                for key in self.get(target, code).missing(target):
                    yield target, code, key

    def reference_complete(self):
        return not any(self.gaps(REFERENCE_LANGUAGES))

    def updated(self, changes):
        items = self.items.copy()
        for (target, code), text in changes.items():
            if target not in self.targets or not isinstance(text, Text):
                raise ValueError("Rubrique inconnue")
            code = check_language(code)
            _validate(target, code, text)
            items[target, code] = text
        return ModuleTexts(self.targets, items)


def _validate(target, code, text):
    for field, value in zip(target.fields, text.values()):
        if not isinstance(value, str) or "\0" in value:
            raise ValueError(f"{code} · {target.label} · {field}")
    if target.path and text.label and (not text.label.isidentifier() or not text.label[0].isalpha()
                                      or len(text.label) > 63):
        raise ValueError(f"{code} · {target.label} · {text.label!r} · mot-clé invalide")


def read_texts(info, verbs, variants):
    address = tuple(targets(verbs, variants))
    if len(set(address)) != len(address):
        raise ValueError("Commande ou variante dupliquée")
    localized = info.get("translations", {})
    if not isinstance(localized, dict):
        raise ValueError("Table attendue · translations")
    items = {}
    for code in LANGUAGES:
        for target in address:
            node = localized
            for key in (code.lower(), *target.path):
                node = node.get(key, {})
                if not isinstance(node, dict):
                    raise ValueError(f"Table attendue · translations.{code.lower()}.{target.label}")
            # Only localized names from legacy manifests have a known language.
            legacy = info.get("name", {}).get(code.lower(), "") if not target.path else ""
            text = Text(*(node.get(field, legacy if field == "name" else "") for field in target.fields))
            _validate(target, code, text)
            items[target, code] = text
    return ModuleTexts(address, items)


def render_texts(raw, texts):
    """Edit just managed keys. TOMLKit is only needed by the desktop authoring tool."""
    import tomlkit

    source = raw.decode("utf-8-sig")
    doc = tomlkit.parse(source)
    for code in LANGUAGES:
        for target in texts.targets:
            text = texts.get(target, code)
            _validate(target, code, text)
            node = doc
            for key in ("translations", code.lower(), *target.path):
                if key not in node:
                    node[key] = tomlkit.table(is_super_table=True)
                node = node[key]
            for field, value in zip(target.fields, text.values()):
                if node.get(field) != value:
                    node[field] = value
        if "name" in doc and code.lower() in doc["name"]:
            doc["name"][code.lower()] = texts.get(MODULE, code).label
    rendered = tomlkit.dumps(doc)
    # Check with the same parser that the standalone interpreter uses.
    decoded = tomllib.loads(rendered)
    for key, value in tomllib.loads(source).items():
        if key not in ("translations", "name") and decoded.get(key) != value:
            raise ValueError(f"Modification inattendue · {key}")
    return rendered.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
