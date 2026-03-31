import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fileporter_app.app_config import build_connection_config, build_ftp_config, load_settings
from fileporter_app.models import AppSettings


class AppConfigTests(unittest.TestCase):
    def test_build_ftp_config_uses_portable_log_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            local_folder = root / "files"
            local_folder.mkdir()
            log_path = root / "failed_uploads.log"

            settings = AppSettings(
                host="127.0.0.1",
                port=21,
                user="user",
                password="pass",
                local_folder=str(local_folder),
                remote_folder="/upload",
                max_retries=3,
                retry_delay=1,
            )

            with patch("fileporter_app.app_config.get_log_path", return_value=log_path):
                config = build_ftp_config(settings)

            self.assertEqual(config.local_folder, local_folder)
            self.assertEqual(config.log_file, log_path)
            self.assertEqual(config.remote_folder, "/upload")

    def test_build_connection_config_does_not_require_local_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "failed_uploads.log"
            settings = AppSettings(
                host="127.0.0.1",
                port=21,
                user="user",
                password="pass",
                local_folder="",
                remote_folder="/upload",
                max_retries=3,
                retry_delay=1,
            )

            with patch("fileporter_app.app_config.get_log_path", return_value=log_path):
                config = build_connection_config(settings)

            self.assertEqual(config.host, "127.0.0.1")
            self.assertEqual(config.remote_folder, "/upload")
            self.assertEqual(config.log_file, log_path)

    def test_load_settings_creates_default_config_when_missing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "fileporter.json"

            with patch("fileporter_app.app_config.get_config_path", return_value=config_path):
                settings = load_settings()

            self.assertEqual(settings, AppSettings())
            self.assertTrue(config_path.exists())


if __name__ == "__main__":
    unittest.main()
