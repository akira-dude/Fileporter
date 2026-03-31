import re
import unicodedata
from pathlib import Path

from fileporter_app.models import NamePreparationResult


TRANSLIT_MAP = {
    "А": "A",
    "а": "a",
    "Б": "B",
    "б": "b",
    "В": "V",
    "в": "v",
    "Г": "G",
    "г": "g",
    "Д": "D",
    "д": "d",
    "Е": "E",
    "е": "e",
    "Ё": "Yo",
    "ё": "yo",
    "Ж": "Zh",
    "ж": "zh",
    "З": "Z",
    "з": "z",
    "И": "I",
    "и": "i",
    "Й": "Y",
    "й": "y",
    "К": "K",
    "к": "k",
    "Л": "L",
    "л": "l",
    "М": "M",
    "м": "m",
    "Н": "N",
    "н": "n",
    "О": "O",
    "о": "o",
    "П": "P",
    "п": "p",
    "Р": "R",
    "р": "r",
    "С": "S",
    "с": "s",
    "Т": "T",
    "т": "t",
    "У": "U",
    "у": "u",
    "Ф": "F",
    "ф": "f",
    "Х": "Kh",
    "х": "kh",
    "Ц": "Ts",
    "ц": "ts",
    "Ч": "Ch",
    "ч": "ch",
    "Ш": "Sh",
    "ш": "sh",
    "Щ": "Sch",
    "щ": "sch",
    "Ъ": "",
    "ъ": "",
    "Ы": "Y",
    "ы": "y",
    "Ь": "",
    "ь": "",
    "Э": "E",
    "э": "e",
    "Ю": "Yu",
    "ю": "yu",
    "Я": "Ya",
    "я": "ya",
}

INVALID_NAME_RE = re.compile(r"[^A-Za-z0-9._()\-\[\] ]+")
MULTIPLE_SPACES_RE = re.compile(r"\s+")
MULTIPLE_UNDERSCORES_RE = re.compile(r"_+")


def transliterate_text(text):
    return "".join(TRANSLIT_MAP.get(char, char) for char in text)


def normalize_entry_name(name):
    normalized = transliterate_text(name)
    normalized = unicodedata.normalize("NFKD", normalized).encode("ascii", "ignore").decode("ascii")
    normalized = INVALID_NAME_RE.sub("_", normalized)
    normalized = MULTIPLE_SPACES_RE.sub(" ", normalized).strip()
    normalized = MULTIPLE_UNDERSCORES_RE.sub("_", normalized)
    normalized = normalized.strip(" ._")
    return normalized or "item"


def build_unique_path(path, normalized_name):
    candidate = path.with_name(normalized_name)
    if candidate == path or not candidate.exists():
        return candidate

    suffix = "".join(Path(normalized_name).suffixes) if path.is_file() else ""
    stem = normalized_name[: -len(suffix)] if suffix else normalized_name
    index = 1

    while True:
        unique_name = f"{stem}_{index}{suffix}"
        candidate = path.with_name(unique_name)
        if not candidate.exists():
            return candidate
        index += 1


def prepare_local_names(root_folder, excluded_paths, log_callback, progress_callback, stop_event):
    excluded = {path.resolve() for path in excluded_paths}
    paths = [path for path in root_folder.rglob("*") if path.resolve() not in excluded]
    paths.sort(key=lambda path: (len(path.relative_to(root_folder).parts), path.is_file()), reverse=True)

    renamed = 0
    unchanged = 0
    failed = 0

    for path in paths:
        if stop_event.is_set():
            break

        try:
            relative_name = path.relative_to(root_folder).as_posix()
        except ValueError:
            relative_name = path.name

        progress_callback(relative_name)
        normalized_name = normalize_entry_name(path.name)

        if normalized_name == path.name:
            unchanged += 1
            continue

        target_path = build_unique_path(path, normalized_name)

        try:
            path.rename(target_path)
            renamed += 1
            updated_name = target_path.relative_to(root_folder).as_posix()
            log_callback(f"Исправлено имя: {relative_name} -> {updated_name}")
        except OSError as error:
            failed += 1
            log_callback(f"Ошибка переименования {relative_name}: {error}")

    progress_callback("-")
    return NamePreparationResult(renamed=renamed, unchanged=unchanged, failed=failed)
