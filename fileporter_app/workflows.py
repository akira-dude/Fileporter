from fileporter_app.models import UploadStats
from fileporter_app.services.ftp_service import FTPUploader, iter_local_files
from fileporter_app.services.name_normalizer import prepare_local_names


def check_connection(config, log_callback, stop_event):
    uploader = FTPUploader(config, log_callback, stop_event)
    try:
        return uploader.connect()
    finally:
        uploader.disconnect()


def prepare_names(config, excluded_paths, log_callback, current_file_callback, stop_event):
    result = prepare_local_names(
        config.local_folder,
        excluded_paths,
        log_callback,
        current_file_callback,
        stop_event,
    )
    log_callback(
        f"Подготовка имен завершена: исправлено {result.renamed}, без изменений {result.unchanged}, ошибок {result.failed}"
    )
    current_file_callback("-")
    return result


def upload_files(config, excluded_paths, log_callback, current_file_callback, stats_callback, stop_event):
    files = iter_local_files(config.local_folder, excluded_paths)
    stats = UploadStats(total=len(files))
    stats_callback(stats)

    if stats.total == 0:
        current_file_callback("-")
        return stats

    uploader = FTPUploader(config, log_callback, stop_event)

    try:
        for index, file_path in enumerate(files, start=1):
            if stop_event.is_set():
                break

            relative_name = file_path.relative_to(config.local_folder).as_posix()
            current_file_callback(relative_name)

            result = uploader.upload_file(file_path)
            if result is None:
                break
            if result:
                stats.success += 1
            else:
                stats.failed += 1

            stats_callback(stats, index)
    finally:
        uploader.disconnect()

    current_file_callback("-")
    return stats


def download_files(config, log_callback, current_file_callback, stats_callback, stop_event):
    uploader = FTPUploader(config, log_callback, stop_event)

    try:
        files = uploader.iter_remote_files(config.remote_folder)
        stats = UploadStats(total=len(files))
        stats_callback(stats)

        if stats.total == 0:
            current_file_callback("-")
            return stats

        for index, remote_path in enumerate(files, start=1):
            if stop_event.is_set():
                break

            current_file_callback(remote_path)

            result = uploader.download_file(remote_path)
            if result is None:
                break
            if result:
                stats.success += 1
            else:
                stats.failed += 1

            stats_callback(stats, index)
    finally:
        uploader.disconnect()

    current_file_callback("-")
    return stats


def list_remote_directories(config, remote_dir, log_callback, stop_event):
    uploader = FTPUploader(config, log_callback, stop_event)
    try:
        return uploader.list_directories(remote_dir)
    finally:
        uploader.disconnect()


def create_remote_directory(config, remote_dir, name, log_callback, stop_event):
    uploader = FTPUploader(config, log_callback, stop_event)
    try:
        return uploader.create_directory(remote_dir, name)
    finally:
        uploader.disconnect()
