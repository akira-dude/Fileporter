import json
from json import JSONDecodeError
from pathlib import Path

from fileporter_app.app_paths import get_config_path, get_log_path
from fileporter_app.models import AppSettings, FTPConfig


def _to_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _build_settings(data):
    return AppSettings(
        host=str(data.get("host", "")).strip(),
        port=_to_int(data.get("port"), 21),
        user=str(data.get("user", "")).strip(),
        password=str(data.get("password", "")),
        local_folder=str(data.get("local_folder", "")).strip(),
        remote_folder=str(data.get("remote_folder", "/")).strip() or "/",
        max_retries=_to_int(data.get("max_retries"), 5),
        retry_delay=_to_int(data.get("retry_delay"), 5),
    )


def save_settings(settings):
    config_path = get_config_path()
    config_path.write_text(
        json.dumps(settings.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_settings():
    config_path = get_config_path()

    if not config_path.exists():
        settings = AppSettings()
        save_settings(settings)
        return settings

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, JSONDecodeError):
        settings = AppSettings()
        save_settings(settings)
        return settings

    settings = _build_settings(data if isinstance(data, dict) else {})
    save_settings(settings)
    return settings


def build_ftp_config(settings):
    host = settings.host.strip()
    user = settings.user.strip()
    local_folder_text = settings.local_folder.strip()
    remote_folder = settings.remote_folder.strip() or "/"

    if not host:
        raise ValueError("Укажи IP или имя хоста")
    if not user:
        raise ValueError("Укажи логин FTP")
    if not local_folder_text:
        raise ValueError("Укажи локальную папку")
    if settings.port <= 0:
        raise ValueError("Порт должен быть больше нуля")
    if settings.max_retries <= 0:
        raise ValueError("Количество повторов должно быть больше нуля")
    if settings.retry_delay < 0:
        raise ValueError("Пауза не может быть отрицательной")

    local_folder = Path(local_folder_text)
    if not local_folder.exists() or not local_folder.is_dir():
        raise ValueError("Локальная папка не существует")

    return FTPConfig(
        host=host,
        port=settings.port,
        user=user,
        password=settings.password,
        local_folder=local_folder,
        remote_folder=remote_folder,
        log_file=get_log_path(),
        max_retries=settings.max_retries,
        retry_delay=settings.retry_delay,
    )


def build_connection_config(settings):
    host = settings.host.strip()
    user = settings.user.strip()
    remote_folder = settings.remote_folder.strip() or "/"

    if not host:
        raise ValueError("Укажи IP или имя хоста")
    if not user:
        raise ValueError("Укажи логин FTP")
    if settings.port <= 0:
        raise ValueError("Порт должен быть больше нуля")
    if settings.max_retries <= 0:
        raise ValueError("Количество повторов должно быть больше нуля")
    if settings.retry_delay < 0:
        raise ValueError("Пауза не может быть отрицательной")

    return FTPConfig(
        host=host,
        port=settings.port,
        user=user,
        password=settings.password,
        local_folder=Path.cwd(),
        remote_folder=remote_folder,
        log_file=get_log_path(),
        max_retries=settings.max_retries,
        retry_delay=settings.retry_delay,
    )
