# SPDX-License-Identifier: MPL-2.0
"""Local IDE roots and Python import to virtual-environment bindings."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile


ROOT_NAMES = ("environments", "python_imports", "examples", "user_scripts", "snippets", "credentials")

# Les modèles des logiciels fournisseurs restent dans leur environnement.
# FAUJA référence une capacité logique ; aucun chemin de modèle n'entre dans un script.
MANAGED_MODELS = {"BODY_POSE": ("bodyposereco", "sdk.bodyposereco.image_landmarks")}


def managed_model(name: str) -> tuple[str, str]:
    try:
        return MANAGED_MODELS[name.upper()]
    except KeyError as error:
        raise ValueError(f"modèle géré inconnu : {name}") from error


def config_path() -> Path:
    if home := os.environ.get("FAUJA_IDE_PROFILE"):
        return Path(home) / "ide-environment.json"
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return base / "FAUJA" / "ide-environment.json"


def default_roots() -> dict[str, str]:
    project = Path(__file__).resolve().parents[2]
    local = config_path().parent
    bundled_examples = Path(__file__).resolve().parents[1] / "fauja" / "examples"
    examples = bundled_examples if bundled_examples.is_dir() else project / "examples"
    return {
        "environments": str(local / "environments"),
        "python_imports": str(examples),
        "examples": str(examples),
        "user_scripts": str((local if os.environ.get("FAUJA_IDE_PROFILE") else project) / "scripts_perso"),
        "snippets": str(local / "snippets"),
        "credentials": str(local / "credentials"),
    }


@dataclass(frozen=True)
class IdeEnvironment:
    roots: dict[str, str]
    python_bindings: dict[str, str]

    def __post_init__(self):
        if set(self.roots) != set(ROOT_NAMES):
            raise ValueError("Les six dossiers racines sont requis")
        if any(not isinstance(value, str) or not Path(value).expanduser().is_absolute()
               for value in self.roots.values()):
            raise ValueError("Chaque racine doit être un chemin absolu")
        if not isinstance(self.python_bindings, dict):
            raise ValueError("Associations Python invalides")
        for module, environment in self.python_bindings.items():
            if not _relative_name(module, ".py") or not _relative_name(environment):
                raise ValueError("Association Python invalide : chemin relatif attendu")

    def root(self, name: str) -> Path:
        return Path(self.roots[name]).expanduser().resolve()

    def module_path(self, reference: str, base_dir: Path) -> Path:
        path = Path(reference).expanduser()
        legacy = (path if path.is_absolute() else base_dir / path).resolve()
        if legacy.is_file():
            return legacy
        root = self.root("python_imports")
        candidate = (root / path).resolve()
        if not path.is_absolute() and candidate.is_relative_to(root) and candidate.is_file():
            return candidate
        return legacy

    def interpreter_for(self, module: Path) -> Path | None:
        root = self.root("python_imports")
        module = module.resolve()
        if not module.is_relative_to(root):
            return None
        relative = module.relative_to(root).as_posix()
        binding = self.python_bindings.get(relative)
        if binding is None:
            return None
        environments = self.root("environments")
        target = (environments / binding).resolve()
        if not target.is_relative_to(environments):
            raise ValueError("Environnement hors du dossier configuré")
        from .python_runtime import resolve_venv_interpreter
        return resolve_venv_interpreter(str(target))[1]


def _relative_name(value: object, suffix: str = "") -> bool:
    if not isinstance(value, str) or not value or "\\" in value:
        return False
    path = Path(value)
    return (not path.is_absolute() and all(part not in {".", ".."} for part in path.parts)
            and (not suffix or path.suffix.lower() == suffix))


def load_environment(path: Path | None = None) -> IdeEnvironment:
    path = path or config_path()
    if not path.exists():
        return IdeEnvironment(default_roots(), {})
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("Version de configuration IDE inconnue")
    return IdeEnvironment(data["roots"], data.get("python_bindings", {}))


def save_environment(config: IdeEnvironment, path: Path | None = None) -> None:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"schema_version": 1, "roots": config.roots,
                          "python_bindings": config.python_bindings}, ensure_ascii=False, indent=2)
    descriptor, temporary = tempfile.mkstemp(prefix=".ide-environment-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload + "\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
