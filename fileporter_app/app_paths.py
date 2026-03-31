import sys
from pathlib import Path


APP_NAME = "FilePorter"
CONFIG_FILE_NAME = "fileporter.json"
LOG_FILE_NAME = "failed_uploads.log"


def get_app_dir():
    source_path = Path(sys.executable if getattr(sys, "frozen", False) else __file__)
    return source_path.resolve().parent


def get_config_path():
    return get_app_dir() / CONFIG_FILE_NAME


def get_log_path():
    return get_app_dir() / LOG_FILE_NAME


def get_entry_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return get_app_dir().parent / "fileporter.py"
