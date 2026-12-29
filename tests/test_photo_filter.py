# SPDX-License-Identifier: MPL-2.0
"""Policy, queueing and failure behavior with no downloads or user files."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ENGINE = Path(__file__).resolve().parents[1] / "package/skills/fauja-search/bin/engine"
sys.path.insert(0, str(ENGINE))
from FaujaLang import photo_filter as photo
from FaujaLang.search_cli import run_search
from FaujaLang.search_contract import SearchReturn

QUERY = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","png"]'


class PhotoPolicy(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name)
        self.files = SearchReturn("FICHIERS")
        self.fast = photo.configure("rapide", None, self.files)

    def test_all_worker_choices_and_early_stop(self):
        self.assertEqual(self.fast.workers, 4)
        self.assertEqual(photo.configure("Pre\u0301cision", None, self.files).workers, 6)
        for n in range(1, 9):
            self.assertEqual(photo.configure("fast", n, self.files).workers, n)
            self.assertEqual(photo.configure("precision", n, self.files).workers, n)
        for n in (False, 0, 9, -1, 3.1, "8"):
            with self.assertRaises(ValueError):
                photo.configure("rapide", n, SearchReturn("EXISTE"))
        self.assertEqual(photo.configure("precision", 8, SearchReturn("EXISTE")).workers, 1)
        self.assertEqual(photo.configure("fast", 6, SearchReturn("FICHIERS", first=True)).workers, 1)

    def test_bound_and_order_even_when_first_finishes_last(self):
        second = threading.Event()
        visited = []

        def files():
            for n in range(50):
                visited.append(n)
                yield n

        def match(n):
            if n == 1:
                second.set()
            if n == 0:
                self.assertTrue(second.wait(3))
            return n

        results = photo._results(files(), 2, match, lambda: None)
        with photo.closing(results):
            self.assertEqual(next(results), (0, 0))
            self.assertEqual(visited, [0, 1])
            self.assertEqual(next(results), (1, 1))
            self.assertEqual(visited, [0, 1, 2])

    def test_incomplete_booleans_only_report_provable_positives(self):
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            (self.root / name).touch()
        selection = SearchReturn("EXISTE")
        config = photo.configure("precision", None, selection)
        with patch.object(photo, "Detectors") as create:
            detectors = create.return_value
            detectors.match.side_effect = [None, True, AssertionError("read beyond the first hit")]
            out = run_search(QUERY, self.root, selection, console=True, people=config)
            self.assertIs(out.value, True)
            self.assertFalse(out.truncated)
            detectors.close.assert_called_once()

    def test_cancellation_releases_even_a_busy_pool(self):
        for i in range(12):
            (self.root / f"{i}.jpg").touch()
        cancel = threading.Event()

        def detect(*_):
            cancel.set()
            return True

        def check():
            if cancel.is_set():
                raise InterruptedError("cancel")

        with patch.object(photo, "Detectors") as create:
            create.return_value.match.side_effect = detect
            with self.assertRaises(InterruptedError):
                run_search(QUERY, self.root, self.files, console=True, check_cancelled=check, people=self.fast)
            create.return_value.close.assert_called_once()
            self.assertLessEqual(create.return_value.match.call_count, self.fast.workers)
            self.assertFalse(any(t.name.startswith("photos_") for t in threading.enumerate()))

    def test_no_model_or_dll_for_unfiltered_images(self):
        (self.root / "example.jpg").touch()
        with patch.object(photo, "ASSETS", self.root):
            self.assertEqual(run_search(QUERY, self.root, self.files, console=True).value, ["example.jpg"])
            with self.assertRaises(FileNotFoundError):
                run_search(QUERY, self.root, self.files, console=True, people=self.fast)
            (self.root / self.fast.model).write_bytes(b"invalid model")
            with self.assertRaisesRegex(RuntimeError, "altéré"):
                run_search(QUERY, self.root, self.files, console=True, people=self.fast)

    def test_invalid_query_fails_before_loading_weights(self):
        with patch.object(photo, "Detectors", side_effect=AssertionError("model loaded")):
            with self.assertRaises(ValueError):
                run_search(QUERY, self.root, SearchReturn("SIGNATURE"), console=True, people=self.fast)
            with self.assertRaises(ValueError):
                run_search(QUERY.replace('"."', '".."'), self.root, self.files, console=True, people=self.fast)

    def test_compact_budget_and_partial_file_list(self):
        for name in ("0.jpg", "é.jpg", "山.jpg"):
            (self.root / name).touch()
        with patch.object(photo, "Detectors") as create:
            create.return_value.match.side_effect = lambda path, _: None if path.name == "0.jpg" else True
            limit = len('["é.jpg"]'.encode())
            result = run_search(QUERY, self.root, SearchReturn("FICHIERS", max_bytes=limit),
                                console=True, people=self.fast)
            self.assertTrue(result.truncated)
            self.assertEqual(result.skipped, ("0.jpg",))
            self.assertEqual(result.value, ["é.jpg"])
            self.assertEqual(len(result.compact()), limit)


if __name__ == "__main__":
    unittest.main()
