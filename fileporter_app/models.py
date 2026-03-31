from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppSettings:
    host: str = ""
    port: int = 21
    user: str = ""
    password: str = ""
    local_folder: str = ""
    remote_folder: str = "/"
    max_retries: int = 5
    retry_delay: int = 5

    def to_dict(self):
        return asdict(self)


@dataclass
class FTPConfig:
    host: str
    port: int
    user: str
    password: str
    local_folder: Path
    remote_folder: str
    log_file: Path
    max_retries: int
    retry_delay: int


@dataclass
class NamePreparationResult:
    renamed: int
    unchanged: int
    failed: int


@dataclass
class UploadStats:
    total: int = 0
    success: int = 0
    failed: int = 0

    @property
    def remaining(self):
        return max(self.total - self.success - self.failed, 0)
