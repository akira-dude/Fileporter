import posixpath
import time
from pathlib import Path

from ftplib import FTP, all_errors

FTP_LIST_ERRORS = all_errors + (AttributeError,)
FTP_TRANSFER_ERRORS = all_errors + (OSError,)


def log_failed_file(filename, reason, log_file):
    with open(log_file, "a", encoding="utf-8") as log:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        log.write(f"{timestamp} - {filename} - {reason}\n")


def ensure_remote_directory(ftp, remote_dir):
    normalized = posixpath.normpath(remote_dir).replace("\\", "/")
    if normalized in (".", "/"):
        return

    current = ""
    for part in normalized.strip("/").split("/"):
        current = f"{current}/{part}" if current else f"/{part}"
        try:
            ftp.mkd(current)
        except all_errors as error:
            text = str(error).lower()
            if "file exists" not in text and "exists" not in text:
                try:
                    ftp.cwd(current)
                except all_errors:
                    raise


def iter_local_files(root_folder, excluded_paths):
    excluded = {path.resolve() for path in excluded_paths}
    files = []

    for path in root_folder.rglob("*"):
        if path.is_file() and path.resolve() not in excluded:
            files.append(path)

    return sorted(files)


def build_remote_path(local_path, local_root, remote_root):
    relative_path = local_path.relative_to(local_root).as_posix()
    remote_base = remote_root.replace("\\", "/").rstrip("/") or "/"
    return posixpath.join(remote_base, relative_path)


def build_local_path(remote_path, remote_root, local_root):
    relative_path = build_remote_relative_path(remote_path, remote_root)
    if not relative_path:
        raise ValueError("Не удалось определить относительный путь файла")
    return Path(local_root).joinpath(*relative_path.split("/"))


def build_remote_relative_path(remote_path, remote_root):
    normalized_root = normalize_remote_dir(remote_root)
    normalized_path = normalize_remote_dir(remote_path)

    if normalized_root == "/":
        return normalized_path.lstrip("/")

    prefix = f"{normalized_root.rstrip('/')}/"
    if normalized_path.startswith(prefix):
        return normalized_path[len(prefix) :]

    if normalized_path == normalized_root:
        return posixpath.basename(normalized_path)

    raise ValueError("Файл находится вне выбранной FTP папки")


def normalize_remote_dir(remote_dir):
    normalized = (remote_dir or "/").replace("\\", "/").strip()
    if not normalized:
        return "/"
    if not normalized.startswith("/"):
        normalized = f"/{normalized}"
    return posixpath.normpath(normalized).replace("\\", "/")


def close_ftp(ftp):
    if ftp is None:
        return

    try:
        if ftp.sock is not None:
            ftp.quit()
        else:
            ftp.close()
    except all_errors:
        try:
            ftp.close()
        except all_errors:
            pass
    except AttributeError:
        pass


def wait_with_stop(delay, stop_event):
    end_time = time.time() + delay
    while time.time() < end_time:
        if stop_event.is_set():
            return False
        time.sleep(0.1)
    return True


class FTPUploader:
    def __init__(self, config, log_callback, stop_event):
        self.config = config
        self.log_callback = log_callback
        self.stop_event = stop_event
        self.ftp = None

    def log(self, message):
        self.log_callback(message)

    def connect(self):
        if self.ftp is not None and self.ftp.sock is not None:
            return True

        for attempt in range(1, self.config.max_retries + 1):
            if self.stop_event.is_set():
                return False
            try:
                ftp = FTP()
                ftp.connect(self.config.host, self.config.port, timeout=30)
                ftp.login(self.config.user, self.config.password)
                ftp.voidcmd("TYPE I")
                self.ftp = ftp
                self.log(f"Подключение к FTP {self.config.host}:{self.config.port} установлено")
                return True
            except all_errors as error:
                self.log(f"Ошибка подключения (попытка {attempt}/{self.config.max_retries}): {error}")
                close_ftp(self.ftp)
                self.ftp = None
                if attempt < self.config.max_retries:
                    self.log(f"Повтор подключения через {self.config.retry_delay} секунд")
                    if not wait_with_stop(self.config.retry_delay, self.stop_event):
                        return False

        self.log("Не удалось подключиться к FTP после всех попыток")
        return False

    def disconnect(self):
        close_ftp(self.ftp)
        self.ftp = None

    def list_directories(self, remote_dir):
        if not self.connect():
            raise ConnectionError("Не удалось установить соединение с FTP")

        target_dir = normalize_remote_dir(remote_dir)
        current_dir = self._change_directory(target_dir)
        directories = [name for name, is_dir in self._read_entries(current_dir) if is_dir]
        return current_dir, directories

    def create_directory(self, remote_dir, name):
        if not self.connect():
            raise ConnectionError("Не удалось установить соединение с FTP")

        directory_name = str(name).strip().replace("\\", "/").strip("/")
        if not directory_name:
            raise ValueError("Укажи имя папки")
        if "/" in directory_name:
            raise ValueError("Имя папки не должно содержать /")

        target_dir = normalize_remote_dir(remote_dir)
        self.ftp.cwd(target_dir)
        new_dir_path = normalize_remote_dir(posixpath.join(target_dir, directory_name))
        self.ftp.mkd(new_dir_path)
        return new_dir_path

    def iter_remote_files(self, remote_dir):
        if not self.connect():
            raise ConnectionError("Не удалось установить соединение с FTP")

        target_dir = normalize_remote_dir(remote_dir)
        files = []
        self._collect_remote_files(target_dir, files)
        return sorted(files, key=str.lower)

    def _collect_remote_files(self, remote_dir, files):
        if self.stop_event.is_set():
            return

        for name, is_dir in self._read_entries(remote_dir):
            full_path = normalize_remote_dir(posixpath.join(remote_dir, name))
            if is_dir:
                self._collect_remote_files(full_path, files)
            else:
                files.append(full_path)

    def _read_entries(self, remote_dir):
        self._change_directory(remote_dir)
        try:
            return self._read_entries_via_mlsd(remote_dir)
        except FTP_LIST_ERRORS:
            return self._read_entries_via_list(remote_dir)

    def _read_entries_via_mlsd(self, remote_dir):
        entries = []
        for name, facts in self.ftp.mlsd():
            entry_type = facts.get("type")
            if name in (".", "..") or entry_type not in {"dir", "file"}:
                continue
            entries.append((name, entry_type == "dir"))
        return sorted(entries, key=lambda item: (not item[1], item[0].lower()))

    def _read_entries_via_list(self, remote_dir):
        lines = []
        self.ftp.retrlines("LIST", lines.append)
        entries = []

        for line in lines:
            parts = line.split(maxsplit=8)
            if len(parts) < 9:
                continue
            name = parts[8].strip()
            if name in (".", ".."):
                continue
            entries.append((name, parts[0].startswith("d")))

        return sorted(entries, key=lambda item: (not item[1], item[0].lower()))

    def _change_directory(self, remote_dir):
        target_dir = normalize_remote_dir(remote_dir)
        self.ftp.cwd(target_dir)
        return normalize_remote_dir(self.ftp.pwd())

    def upload_file(self, local_path):
        relative_name = local_path.relative_to(self.config.local_folder).as_posix()
        remote_path = build_remote_path(local_path, self.config.local_folder, self.config.remote_folder)
        remote_dir = posixpath.dirname(remote_path)
        last_error = ""

        for attempt in range(1, self.config.max_retries + 1):
            if self.stop_event.is_set():
                return None
            try:
                if not self.connect():
                    last_error = "Не удалось установить соединение с FTP"
                    break
                ensure_remote_directory(self.ftp, remote_dir)
                with open(local_path, "rb") as file:
                    self.ftp.storbinary(f"STOR {remote_path}", file)
                self.log(f"Загружен: {relative_name}")
                return True
            except FTP_TRANSFER_ERRORS as error:
                last_error = str(error)
                self.log(f"Ошибка загрузки {relative_name} (попытка {attempt}/{self.config.max_retries}): {last_error}")
                self.disconnect()
                if attempt < self.config.max_retries:
                    self.log(f"Повтор через {self.config.retry_delay} секунд")
                    if not wait_with_stop(self.config.retry_delay, self.stop_event):
                        return None

        if not self.stop_event.is_set():
            log_failed_file(relative_name, last_error, self.config.log_file)
            self.log(f"Файл добавлен в лог неудач: {relative_name}")

        return False

    def download_file(self, remote_path):
        relative_name = build_remote_relative_path(remote_path, self.config.remote_folder)
        local_path = build_local_path(remote_path, self.config.remote_folder, self.config.local_folder)
        last_error = ""

        for attempt in range(1, self.config.max_retries + 1):
            if self.stop_event.is_set():
                return None
            try:
                if not self.connect():
                    last_error = "Не удалось установить соединение с FTP"
                    break
                local_path.parent.mkdir(parents=True, exist_ok=True)
                with open(local_path, "wb") as file:
                    self.ftp.retrbinary(f"RETR {normalize_remote_dir(remote_path)}", file.write)
                self.log(f"Скачан: {relative_name}")
                return True
            except FTP_TRANSFER_ERRORS as error:
                last_error = str(error)
                self.log(f"Ошибка скачивания {relative_name} (попытка {attempt}/{self.config.max_retries}): {last_error}")
                self.disconnect()
                if attempt < self.config.max_retries:
                    self.log(f"Повтор через {self.config.retry_delay} секунд")
                    if not wait_with_stop(self.config.retry_delay, self.stop_event):
                        return None

        if not self.stop_event.is_set():
            log_failed_file(relative_name, last_error, self.config.log_file)
            self.log(f"Файл добавлен в лог неудач: {relative_name}")

        return False
