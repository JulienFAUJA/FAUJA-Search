# SPDX-License-Identifier: MPL-2.0
"""Install only the official, versioned data packs selected by a user."""
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import os
import shutil
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

from .core import ExecutionCancelled


def check(stop):
    if stop is not None and stop.is_set():
        raise ExecutionCancelled("Installation annulée")


class Packages:
    def __init__(self, home, manifest, source):
        self.home = Path(home)
        self.manifest = manifest
        self.source = Path(source)

    @classmethod
    def from_install(cls, home):
        app = Path(__file__).resolve().parents[2]
        manifest = app / "packages.json"
        origin = app / "source.txt"
        return cls(home, json.loads(manifest.read_text("utf-8")) if manifest.exists() else {"packages": {}},
                   origin.read_text("utf-8").strip() if origin.exists() else app)

    def required(self, names):
        keys = list(dict.fromkeys(names))
        if any(key in keys for key in ("NUDENET", "MEDIAPIPE_POSE")):
            keys.insert(0, "VISION")
        return [key for key in dict.fromkeys(keys) if not self.current(key)]

    def current(self, key):
        data = self.manifest["packages"].get(key)
        if not data:
            return False
        path = self.home / "packages" / key
        try:
            if (path / ".receipt").read_text("ascii") != data["sha256"]:
                return False
            if key == "VISION":
                return all((path / name / "__init__.py").is_file() for name in ("numpy", "cv2"))
            from .vision import installed
            return installed(self.home, key)
        except OSError:
            return False

    def enable(self):
        for key in ("VISION", "MEDIAPIPE_POSE", "NUDENET"):
            if self.current(key):
                path = str(self.home / "packages" / key)
                if path not in sys.path:
                    sys.path.append(path)

    def size(self, names):
        items = [self.manifest["packages"][k] for k in self.required(names)]
        return tuple(sum(item[key] for item in items) / 1_000_000 for key in ("bytes", "installed"))

    def _fetch(self, key, work, stop, progress):
        item = self.manifest["packages"][key]
        name = key + ".zip"
        if item["file"] != name:
            raise ValueError("Nom de paquet incohérent")
        local = self.source / name
        url = self.manifest.get("url", "")
        if self.source.is_file() and self.source.suffix.lower() == ".exe":
            with ZipFile(self.source) as setup:
                if setup.getinfo(name).file_size != item["bytes"]:
                    raise ValueError(f"{name} · taille incorrecte")
                stream = setup.open(name)
        elif local.is_file():
            stream = local.open("rb")
        elif url.startswith("https://"):
            stream = urlopen(url + name, timeout=25)
        else:
            raise FileNotFoundError(f"{name} · {self.source}")
        digest, size = sha256(), 0
        with stream, (work / name).open("xb") as target:
            while block := stream.read(1024 * 512):
                check(stop)
                size += len(block)
                if size > item["bytes"]:
                    raise ValueError(f"{name} · taille incorrecte")
                digest.update(block)
                target.write(block)
                progress(key, int(75 * size / item["bytes"]))
        if size != item["bytes"] or digest.hexdigest() != item["sha256"]:
            raise ValueError(f"{name} · paquet incomplet ou modifié")
        folder = work / key
        folder.mkdir()
        with ZipFile(work / name) as pack:
            entries = pack.infolist()
            if sum(entry.file_size for entry in entries) != item["installed"]:
                raise ValueError("Taille décompressée incohérente")
            for index, entry in enumerate(entries):
                check(stop)
                path = PureWindowsPath(entry.filename)
                if path.anchor or ".." in path.parts or ":" in entry.filename or entry.is_dir():
                    raise ValueError("Chemin de paquet invalide")
                dest = folder.joinpath(*path.parts)
                dest.parent.mkdir(exist_ok=True, parents=True)
                with pack.open(entry) as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out)
                if index % 20 == 0:
                    progress(key, 75 + int(index * 25 / len(entries)))
        (folder / ".receipt").write_text(item["sha256"], "ascii")

    def install(self, names, stop=None, progress=lambda key, percent: None):
        selected = self.required(names)
        if not selected:
            return
        if not set(selected).issubset({"VISION", "NUDENET", "MEDIAPIPE_POSE"}):
            raise ValueError("Module non officiel")
        check(stop)
        root = self.home / "packages"
        root.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=root) as work:
            work = Path(work)
            for key in selected:
                self._fetch(key, work, stop, progress)
            check(stop)
            changed = []
            try:
                for key in selected:
                    dest = root / key
                    old = work / ("previous-" + key)
                    if dest.exists():
                        dest.rename(old)
                    changed.append((dest, old))
                    (work / key).rename(dest)
            except OSError:
                for dest, old in reversed(changed):
                    if dest.exists():
                        dest.rename(work / dest.name)
                    if old.exists():
                        old.rename(dest)
                raise
        for key in selected:
            progress(key, 100)
        self.enable()
