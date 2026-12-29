# SPDX-License-Identifier: MPL-2.0
"""Acceptance tests for the README prompts, with only the packaged runtime on PATH."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

PACKAGE = Path(__file__).resolve().parents[1] / "package"
SKILL = PACKAGE / "skills" / "fauja-search"
EXE = SKILL / "bin" / "fauja-search.exe"
PHOTOS = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","jpeg","mpo","png","bmp","gif","tif","tiff"]'
FUNCTIONS = 'CHERCHER DESTINATION="." CODE TYPE=FONCTION'


def png(width=48, height=32):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\x18\x34\x46" * width) * height))
            + chunk(b"IEND", b""))


class Prompts(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name) / "Projets été 山"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FAUJA_", "PYTHON"))}
        self.env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")

    def query(self, command, *args, script=False, status=0):
        argv = [str(EXE), *([] if script else ["modux"]), "--search", "-" if script else command,
                "--root", str(self.root), *args]
        run = subprocess.run(argv, env=self.env, cwd=self.root, timeout=30, encoding="utf-8",
                             input=command if script else None, capture_output=True)
        self.assertEqual(run.returncode, status, run.stderr)
        if status == 2:
            self.assertEqual(run.stdout, "")
            self.assertNotIn("Traceback", run.stderr)
            return run.stderr
        return json.loads(run.stdout), json.loads(run.stderr) if run.stderr else None

    def test_build(self):
        out = subprocess.check_output([EXE, "--version"], env=self.env, cwd=self.root, timeout=15)
        self.assertIn(b"v1.1.0b1", out)
        manifest = json.loads((PACKAGE / "plugin.json").read_text("utf-8"))
        self.assertEqual(manifest["version"], "1.1.0+b1")
        self.assertTrue(manifest["repository"].endswith("/FAUJA-Search"))

    def test_files_with_python_functions_and_blabla_length(self):
        (self.root / "leurre.py").write_text('# def blabla(): pass\n"def blabla(): pass"\n')
        (self.root / "alpha.py").write_text(
            '@traced\nasync def blabla():\n    # comment\n\n    return "texte"\n\n'
            'def blabla_long(): pass\nraise RuntimeError("never run")\n', encoding="utf-8")
        folder = self.root / "autre"
        folder.mkdir()
        (folder / "été.py").write_text('class A:\n    def blabla(self):\n        pass\n', encoding="utf-8")
        (folder / "z.txt").write_text("def blabla(): pass")
        paths, _ = self.query(FUNCTIONS, "--return", "FICHIERS")
        self.assertEqual(paths, ["alpha.py", "autre/été.py"])
        rows, _ = self.query(FUNCTIONS + ' NOM="blabla"', "--return", "SOURCE",
                             "--return", "NOM_QUALIFIE", "--return", "NB_LIGNES")
        self.assertEqual(rows, [
            {"source": "alpha.py", "nom_qualifie": "blabla", "ligne_debut": 2, "nb_lignes": 4},
            {"source": "autre/été.py", "nom_qualifie": "A.blabla", "ligne_debut": 2, "nb_lignes": 2}])
        lines, _ = self.query('CHERCHER DESTINATION="alpha.py" CODE TYPE=FONCTION NOM="blabla"',
                              "--return", "NB_LIGNES")
        self.assertEqual(lines, 4)

    def test_photo_profiles(self):
        for i in range(9):
            (self.root / f"cliché {i}.PNG").write_bytes(png())
        for name, workers, override in (("rapide", 4, ()), ("précision", 6, ()),
                                        ("precision", 8, ("--people-workers", "8"))):
            with self.subTest(name=name):
                paths, diagnostic = self.query(PHOTOS, "--people", name, *override, "--return",
                                               "FICHIERS", "--diagnostics")
                self.assertEqual(paths, [])
                self.assertEqual(diagnostic["people_workers"], workers)
                self.assertEqual(diagnostic["backend"], "litert-cpu/" + name.replace("é", "e"))
                self.assertFalse(diagnostic["truncated"])

    def test_script_and_existence(self):
        (self.root / "山.png").write_bytes(png())
        script = 'IMAGE:\n    .DESTINATION: "."\n    .FICHIER:\n        .EXTENSION: ["png"]\n'
        exists, diag = self.query(script, "--people", "rapide", "--people-workers", "8",
                                  "--return", "EXISTE", "--diagnostics", script=True)
        self.assertIs(exists, False)
        self.assertEqual(diag["people_workers"], 1)
        ordinary, _ = self.query(PHOTOS, "--return", "FICHIERS")
        self.assertEqual(ordinary, ["山.png"])

    def test_bad_photo_is_never_an_empty_album(self):
        (self.root / "cassé.jpg").write_bytes(b"not a jpeg")
        (self.root / "normal.png").write_bytes(png())
        paths, diag = self.query(PHOTOS, "--people", "rapide", "--return", "FICHIERS", status=3)
        self.assertEqual(paths, [])
        self.assertTrue(diag["truncated"])
        self.assertIn("cassé.jpg", diag["skipped"])
        for field in ("EXISTE", "NB_FICHIERS"):
            self.query(PHOTOS, "--people", "precision", "--return", field, status=2)
        filtered, _ = self.query('IMAGE DESTINATION="." FICHIER EXTENSION=["png"]',
                                 "--people", "precision", "--return", "NB_FICHIERS")
        self.assertEqual(filtered, 0)

    def test_refuse_worker_or_scope_errors(self):
        for args in (("--people-workers", "2"), ("--people", "unknown"),
                     ("--people", "rapide", "--people-workers", "0"),
                     ("--people", "precision", "--people-workers", "9"),
                     ("--people", "precision", "--people-workers", "-1")):
            self.query(PHOTOS, "--return", "FICHIERS", *args, status=2)
        for command in (FUNCTIONS, PHOTOS.replace('"."', '".."'), 'REGEX MOTIF="x" SOURCE DOSSIER="."'):
            self.query(command, "--people", "rapide", "--return", "FICHIERS", status=2)

    def test_known_hits_with_unicode_subfolders_and_output_limits(self):
        # Original README artwork lets this exercise both real models offline.
        art = PACKAGE.parent / "docs" / "illustrations" / "fr-people.png"
        nested = self.root / "plage"
        nested.mkdir()
        names = ["départ.png", "plage/山.png"]
        for name in names:
            shutil.copyfile(art, self.root / name)
        (self.root / "plage/ciel.png").write_bytes(png())
        for mode in ("rapide", "precision"):
            result, _ = self.query(PHOTOS, "--people", mode, "--return", "FICHIERS")
            self.assertEqual(result, names)
        result, partial = self.query(PHOTOS, "--people", "rapide", "--return",
                                     "FICHIERS", "--limit", "1", status=3)
        self.assertEqual(result, names[:1])
        self.assertTrue(partial["truncated"])
        count, _ = self.query(PHOTOS, "--people", "precision", "--people-workers", "8",
                              "--return", "NB_FICHIERS")
        self.assertEqual(count, 2)
        first, diag = self.query(PHOTOS, "--people", "rapide", "--return", "SOURCE",
                                 "--return", "WIDTH", "--first", "--diagnostics")
        self.assertEqual(first, [{"source": names[0], "width": 1440}])
        self.assertEqual(diag["people_workers"], 1)

    def test_text_signature_and_class_prompts(self):
        (self.root / "module.py").write_text(
            'class Album:\n    def blabla(self, photo: str) -> int:\n        return 2  # TODO\n',
            encoding="utf-8")
        sig, _ = self.query('CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="blabla"',
                            "--return", "SIGNATURE")
        self.assertIn("blabla(self, photo: str)", sig)
        paths, _ = self.query('CHERCHER DESTINATION="." CODE TYPE=CLASSE NOM="Album"',
                              "--return", "FICHIERS")
        self.assertEqual(paths, ["module.py"])
        rows, _ = self.query('REGEX MOTIF="TODO|FIXME" SOURCE DOSSIER="." RECURSIF="VRAI"',
                             "--return", "SOURCE", "--return", "LIGNE")
        self.assertEqual(rows, [{"source": "module.py", "ligne": 3}])


if __name__ == "__main__":
    unittest.main()
