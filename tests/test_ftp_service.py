import tempfile
import unittest
from pathlib import Path

from fileporter_app.services.ftp_service import (
    build_local_path,
    build_remote_path,
    build_remote_relative_path,
    iter_local_files,
)


class FTPServiceTests(unittest.TestCase):
    def test_build_remote_path_keeps_nested_structure(self):
        local_root = Path("C:/tmp/files")
        local_path = local_root / "nested" / "file.txt"

        result = build_remote_path(local_path, local_root, "/upload")

        self.assertEqual(result, "/upload/nested/file.txt")

    def test_build_remote_relative_path_from_nested_remote_file(self):
        result = build_remote_relative_path("/upload/nested/file.txt", "/upload")

        self.assertEqual(result, "nested/file.txt")

    def test_build_local_path_keeps_remote_structure(self):
        local_root = Path("C:/tmp/downloads")

        result = build_local_path("/upload/nested/file.txt", "/upload", local_root)

        self.assertEqual(result, local_root / "nested" / "file.txt")

    def test_iter_local_files_skips_excluded_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            keep_file = root / "keep.txt"
            skip_file = root / "skip.txt"
            keep_file.write_text("1", encoding="utf-8")
            skip_file.write_text("2", encoding="utf-8")

            result = iter_local_files(root, {skip_file})

            self.assertEqual(result, [keep_file])


if __name__ == "__main__":
    unittest.main()
