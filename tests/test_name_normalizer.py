import threading
import tempfile
import unittest
from pathlib import Path

from fileporter_app.services.name_normalizer import build_unique_path, normalize_entry_name, prepare_local_names


class NameNormalizerTests(unittest.TestCase):
    def test_normalize_entry_name_transliterates_and_cleans(self):
        self.assertEqual(normalize_entry_name("Тестовый файл №1.txt"), "Testovyy fayl No1.txt")

    def test_build_unique_path_appends_index_for_existing_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "исходный.txt"
            source.write_text("1", encoding="utf-8")
            (root / "target.txt").write_text("2", encoding="utf-8")

            result = build_unique_path(source, "target.txt")

            self.assertEqual(result.name, "target_1.txt")

    def test_prepare_local_names_renames_files_and_directories(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            nested_dir = root / "Тестовая папка"
            nested_dir.mkdir()
            file_path = nested_dir / "файл №1.txt"
            file_path.write_text("data", encoding="utf-8")

            logs = []
            progress = []

            result = prepare_local_names(
                root,
                set(),
                logs.append,
                progress.append,
                threading.Event(),
            )

            self.assertEqual(result.renamed, 2)
            self.assertEqual(result.failed, 0)
            self.assertTrue((root / "Testovaya papka" / "fayl No1.txt").exists())
            self.assertGreaterEqual(len(logs), 2)
            self.assertEqual(progress[-1], "-")


if __name__ == "__main__":
    unittest.main()
