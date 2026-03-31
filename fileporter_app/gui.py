import posixpath
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from fileporter_app.app_config import build_connection_config, build_ftp_config, load_settings, save_settings
from fileporter_app.app_paths import APP_NAME, get_config_path, get_entry_path, get_log_path
from fileporter_app.models import AppSettings
from fileporter_app.workflows import (
    check_connection,
    create_remote_directory,
    download_files,
    list_remote_directories,
    prepare_names,
    upload_files,
)


class FilePorterApp:
    def __init__(self):
        self.settings = load_settings()

        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("900x720")
        self.root.minsize(820, 640)

        self.host_var = tk.StringVar(value=self.settings.host)
        self.port_var = tk.StringVar(value=str(self.settings.port))
        self.user_var = tk.StringVar(value=self.settings.user)
        self.password_var = tk.StringVar(value=self.settings.password)
        self.local_folder_var = tk.StringVar(value=self.settings.local_folder)
        self.remote_folder_var = tk.StringVar(value=self.settings.remote_folder)
        self.retries_var = tk.StringVar(value=str(self.settings.max_retries))
        self.retry_delay_var = tk.StringVar(value=str(self.settings.retry_delay))

        self.connection_var = tk.StringVar(value="Не проверено")
        self.current_file_var = tk.StringVar(value="-")
        self.current_file_display_var = tk.StringVar(value="-")
        self.total_var = tk.StringVar(value="0")
        self.success_var = tk.StringVar(value="0")
        self.failed_var = tk.StringVar(value="0")
        self.remaining_var = tk.StringVar(value="0")
        self.config_path_var = tk.StringVar(value=str(get_config_path()))
        self.log_path_var = tk.StringVar(value=str(get_log_path()))
        self.progress_var = tk.DoubleVar(value=0)

        self.message_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread = None
        self.remote_browser_state = None

        self.build_ui()
        self.bind_traces()
        self.set_connection_status("Не проверено", False)
        self.root.after(100, self.process_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)

        self.build_connection_frame()
        self.build_paths_frame()
        self.build_control_frame()
        self.build_log_frame()

    def build_connection_frame(self):
        connection_frame = ttk.LabelFrame(self.root, text="Подключение", padding=12)
        connection_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        connection_frame.columnconfigure(1, weight=1)
        connection_frame.columnconfigure(3, weight=1)

        ttk.Label(connection_frame, text="IP").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(connection_frame, textvariable=self.host_var).grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(connection_frame, text="Порт").grid(row=0, column=2, sticky="w", padx=(12, 8), pady=4)
        ttk.Entry(connection_frame, textvariable=self.port_var, width=12).grid(row=0, column=3, sticky="ew", pady=4)

        ttk.Label(connection_frame, text="Логин").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(connection_frame, textvariable=self.user_var).grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(connection_frame, text="Пароль").grid(row=1, column=2, sticky="w", padx=(12, 8), pady=4)
        ttk.Entry(connection_frame, textvariable=self.password_var, show="*").grid(row=1, column=3, sticky="ew", pady=4)

        status_frame = ttk.Frame(connection_frame)
        status_frame.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        status_frame.columnconfigure(3, weight=1)

        ttk.Label(status_frame, text="Статус").grid(row=0, column=0, sticky="w")
        self.connection_canvas = tk.Canvas(status_frame, width=14, height=14, highlightthickness=0, bd=0)
        self.connection_canvas.grid(row=0, column=1, sticky="w", padx=(8, 6))
        self.connection_indicator = self.connection_canvas.create_oval(2, 2, 12, 12, fill="red", outline="red")
        ttk.Label(status_frame, textvariable=self.connection_var).grid(row=0, column=2, sticky="w")
        self.check_button = ttk.Button(status_frame, text="Проверить соединение", command=self.start_connection_check)
        self.check_button.grid(row=0, column=4, sticky="e")

    def build_paths_frame(self):
        paths_frame = ttk.LabelFrame(self.root, text="Папки и настройки", padding=12)
        paths_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=6)
        paths_frame.columnconfigure(1, weight=1)

        ttk.Label(paths_frame, text="Локальная папка").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(paths_frame, textvariable=self.local_folder_var).grid(row=0, column=1, sticky="ew", pady=4)
        self.local_folder_button = ttk.Button(paths_frame, text="Выбрать", command=self.select_local_folder)
        self.local_folder_button.grid(row=0, column=2, padx=(8, 0), pady=4)

        ttk.Label(paths_frame, text="FTP папка").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(paths_frame, textvariable=self.remote_folder_var).grid(row=1, column=1, sticky="ew", pady=4)
        self.remote_folder_button = ttk.Button(paths_frame, text="Выбрать", command=self.select_remote_folder)
        self.remote_folder_button.grid(row=1, column=2, padx=(8, 0), pady=4)

        retry_frame = ttk.Frame(paths_frame)
        retry_frame.grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(paths_frame, text="Повторов").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(retry_frame, textvariable=self.retries_var, width=10).pack(side="left")
        ttk.Label(retry_frame, text="Пауза, сек").pack(side="left", padx=(12, 8))
        ttk.Entry(retry_frame, textvariable=self.retry_delay_var, width=10).pack(side="left")

    def build_control_frame(self):
        control_frame = ttk.LabelFrame(self.root, text="Управление и статус", padding=12)
        control_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=6)
        control_frame.columnconfigure(1, weight=1)

        self.prepare_button = ttk.Button(control_frame, text="Исправить имена", command=self.start_prepare_names)
        self.prepare_button.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="w")

        actions_frame = ttk.Frame(control_frame)
        actions_frame.grid(row=0, column=1, sticky="e")

        self.start_button = ttk.Button(actions_frame, text="Загрузить на FTP", command=self.start_upload)
        self.start_button.pack(side="left", padx=(0, 8))

        self.download_button = ttk.Button(actions_frame, text="Скачать с FTP", command=self.start_download)
        self.download_button.pack(side="left", padx=(0, 8))

        self.stop_button = ttk.Button(actions_frame, text="Остановить", command=self.stop_upload, state="disabled")
        self.stop_button.pack(side="left")

        ttk.Label(control_frame, text="Текущий файл").grid(row=1, column=0, sticky="w", pady=4)
        self.current_file_label = ttk.Label(control_frame, textvariable=self.current_file_display_var, anchor="w")
        self.current_file_label.grid(row=1, column=1, columnspan=4, sticky="ew", pady=4)
        self.current_file_label.bind("<Configure>", self.update_current_file_display)

        ttk.Label(control_frame, text="Всего").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.total_var).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(control_frame, text="Успешно").grid(row=2, column=2, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.success_var).grid(row=2, column=3, sticky="w", pady=4)
        ttk.Label(control_frame, text="Ошибок").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.failed_var).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(control_frame, text="Осталось").grid(row=3, column=2, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.remaining_var).grid(row=3, column=3, sticky="w", pady=4)

        ttk.Label(control_frame, text="Конфиг").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.config_path_var).grid(row=4, column=1, columnspan=4, sticky="w", pady=4)
        ttk.Label(control_frame, text="Лог ошибок").grid(row=5, column=0, sticky="w", pady=4)
        ttk.Label(control_frame, textvariable=self.log_path_var).grid(row=5, column=1, columnspan=4, sticky="w", pady=4)

        ttk.Progressbar(control_frame, variable=self.progress_var, maximum=100).grid(
            row=6, column=0, columnspan=5, sticky="ew", pady=(8, 0)
        )

    def build_log_frame(self):
        log_frame = ttk.LabelFrame(self.root, text="Лог", padding=12)
        log_frame.grid(row=3, column=0, sticky="nsew", padx=12, pady=(6, 12))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_widget = ScrolledText(log_frame, wrap="word", state="disabled")
        self.log_widget.grid(row=0, column=0, sticky="nsew")

    def _safe_int(self, value, default):
        try:
            return int(str(value).strip())
        except ValueError:
            return default

    def bind_traces(self):
        self.host_var.trace_add("write", self.on_host_changed)
        self.port_var.trace_add("write", self.on_connection_fields_changed)
        self.user_var.trace_add("write", self.on_connection_fields_changed)
        self.password_var.trace_add("write", self.on_connection_fields_changed)

    def on_host_changed(self, *_):
        value = self.host_var.get()
        normalized = value.replace(",", ".")
        if normalized != value:
            self.host_var.set(normalized)
            return
        self.on_connection_fields_changed()

    def on_connection_fields_changed(self, *_):
        self.set_connection_status("Не проверено", False)

    def get_settings(self):
        return AppSettings(
            host=self.host_var.get().strip(),
            port=self._safe_int(self.port_var.get(), self.settings.port),
            user=self.user_var.get().strip(),
            password=self.password_var.get(),
            local_folder=self.local_folder_var.get().strip(),
            remote_folder=self.remote_folder_var.get().strip() or "/",
            max_retries=self._safe_int(self.retries_var.get(), self.settings.max_retries),
            retry_delay=self._safe_int(self.retry_delay_var.get(), self.settings.retry_delay),
        )

    def save_current_settings(self):
        self.settings = self.get_settings()
        save_settings(self.settings)

    def build_excluded_paths(self):
        return {get_entry_path(), get_config_path(), get_log_path()}

    def select_local_folder(self):
        initial_dir = self.local_folder_var.get().strip()
        folder = filedialog.askdirectory(initialdir=initial_dir)
        if folder:
            self.local_folder_var.set(folder)
            self.save_current_settings()

    def select_remote_folder(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return

        try:
            config = self.create_connection_config()
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error))
            return

        self.open_remote_browser(config)

    def append_log(self, message):
        timestamp = time.strftime("%H:%M:%S")
        self.log_widget.configure(state="normal")
        self.log_widget.insert("end", f"[{timestamp}] {message}\n")
        self.log_widget.see("end")
        self.log_widget.configure(state="disabled")

    def set_connection_indicator(self, connected):
        color = "green" if connected else "red"
        self.connection_canvas.itemconfigure(self.connection_indicator, fill=color, outline=color)

    def set_connection_status(self, value, connected=None):
        self.connection_var.set(value)
        if connected is not None:
            self.set_connection_indicator(connected)

    def set_running_state(self, running):
        if running:
            self.check_button.configure(state="disabled")
            self.local_folder_button.configure(state="disabled")
            self.remote_folder_button.configure(state="disabled")
            self.prepare_button.configure(state="disabled")
            self.start_button.configure(state="disabled")
            self.download_button.configure(state="disabled")
            self.stop_button.configure(state="normal")
        else:
            self.check_button.configure(state="normal")
            self.local_folder_button.configure(state="normal")
            self.remote_folder_button.configure(state="normal")
            self.prepare_button.configure(state="normal")
            self.start_button.configure(state="normal")
            self.download_button.configure(state="normal")
            self.stop_button.configure(state="disabled")

    def create_transfer_config(self):
        self.save_current_settings()
        return build_ftp_config(self.settings)

    def create_connection_config(self):
        self.save_current_settings()
        return build_connection_config(self.settings)

    def reset_stats(self):
        self.total_var.set("0")
        self.success_var.set("0")
        self.failed_var.set("0")
        self.remaining_var.set("0")
        self.progress_var.set(0)
        self.set_current_file("-")

    def enqueue(self, event_type, **payload):
        self.message_queue.put({"type": event_type, **payload})

    def enqueue_stats(self, stats, processed=0):
        total = stats.total
        remaining = max(total - processed, 0)
        progress = processed / total * 100 if total else 0
        self.enqueue(
            "stats",
            total=total,
            success=stats.success,
            failed=stats.failed,
            remaining=remaining,
            progress=progress,
        )

    def process_queue(self):
        try:
            while True:
                try:
                    event = self.message_queue.get_nowait()
                except queue.Empty:
                    break

                event_type = event["type"]

                if event_type == "log":
                    self.append_log(event["message"])
                elif event_type == "connection":
                    self.set_connection_status(event["value"], event.get("connected"))
                elif event_type == "current_file":
                    self.set_current_file(event["value"])
                elif event_type == "stats":
                    self.total_var.set(str(event["total"]))
                    self.success_var.set(str(event["success"]))
                    self.failed_var.set(str(event["failed"]))
                    self.remaining_var.set(str(event["remaining"]))
                    self.progress_var.set(event["progress"])
                elif event_type == "running":
                    self.set_running_state(event["value"])
                elif event_type == "error":
                    messagebox.showerror("Ошибка", event["message"])
        finally:
            self.root.after(100, self.process_queue)

    def log_from_worker(self, message):
        self.enqueue("log", message=message)

    def set_current_file(self, value):
        self.current_file_var.set(value)
        try:
            self.update_current_file_display()
        except Exception:
            self.current_file_display_var.set(self.get_current_file_name(value))

    def update_current_file_display(self, _event=None):
        file_name = self.get_current_file_name(self.current_file_var.get())
        max_width = self.current_file_label.winfo_width() if hasattr(self, "current_file_label") else 0
        self.current_file_display_var.set(self.truncate_text(file_name, max_width))

    def get_current_file_name(self, value):
        text = str(value).strip()
        if not text or text == "-":
            return "-"
        normalized = text.replace("\\", "/").rstrip("/")
        return posixpath.basename(normalized) or normalized

    def truncate_text(self, text, max_width):
        if text == "-":
            return text

        if not hasattr(self, "current_file_label"):
            return text

        font_name = self.current_file_label.cget("font") or "TkDefaultFont"
        label_font = tkfont.nametofont(font_name)
        available_width = max(max_width - 8, 0)
        if available_width <= 0 or label_font.measure(text) <= available_width:
            return text

        ellipsis = "..."
        ellipsis_width = label_font.measure(ellipsis)
        if ellipsis_width >= available_width:
            return ellipsis

        result = []
        current_width = 0
        for char in text:
            char_width = label_font.measure(char)
            if current_width + char_width + ellipsis_width > available_width:
                break
            result.append(char)
            current_width += char_width

        return "".join(result).rstrip() + ellipsis

    def start_worker(self, target, config):
        self.stop_event = threading.Event()
        self.enqueue("running", value=True)
        self.worker_thread = threading.Thread(target=target, args=(config,), daemon=True)
        self.worker_thread.start()

    def start_connection_check(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        try:
            config = self.create_connection_config()
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error))
            return

        self.enqueue("connection", value="Проверка...", connected=False)
        self.start_worker(self.run_connection_check, config)

    def start_prepare_names(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        try:
            config = self.create_transfer_config()
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error))
            return

        self.reset_stats()
        self.enqueue("connection", value="Подготовка")
        self.log_from_worker("Запуск исправления имен")
        self.start_worker(self.run_prepare_names, config)

    def start_upload(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        try:
            config = self.create_transfer_config()
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error))
            return

        self.reset_stats()
        self.enqueue("connection", value="Ожидание")
        self.log_from_worker("Запуск загрузки")
        self.start_worker(self.run_upload, config)

    def start_download(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        try:
            config = self.create_transfer_config()
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error))
            return

        self.reset_stats()
        self.enqueue("connection", value="Ожидание")
        self.log_from_worker("Запуск скачивания")
        self.start_worker(self.run_download, config)

    def run_connection_check(self, config):
        try:
            if check_connection(config, self.log_from_worker, self.stop_event):
                self.enqueue("connection", value="Подключено", connected=True)
                self.log_from_worker("Проверка соединения завершена успешно")
            else:
                self.enqueue("connection", value="Ошибка подключения", connected=False)
        finally:
            self.enqueue("running", value=False)

    def run_prepare_names(self, config):
        try:
            result = prepare_names(
                config,
                self.build_excluded_paths(),
                self.log_from_worker,
                lambda value: self.enqueue("current_file", value=value),
                self.stop_event,
            )

            if self.stop_event.is_set():
                self.reset_stats()
                self.enqueue("connection", value="Остановлено")
                self.log_from_worker("Исправление имен остановлено")
            elif result.failed > 0:
                self.enqueue("connection", value="Подготовлено с ошибками")
            else:
                self.enqueue("connection", value="Подготовлено")
        except Exception as error:
            self.enqueue("connection", value="Ошибка")
            self.enqueue("error", message=str(error))
        finally:
            self.enqueue("running", value=False)

    def run_upload(self, config):
        try:
            self.enqueue("connection", value="Подготовка")
            preparation_result = prepare_names(
                config,
                self.build_excluded_paths(),
                self.log_from_worker,
                lambda value: self.enqueue("current_file", value=value),
                self.stop_event,
            )

            if self.stop_event.is_set():
                self.reset_stats()
                self.enqueue("connection", value="Остановлено", connected=False)
                self.log_from_worker("Подготовка и загрузка остановлены")
                return

            if preparation_result.failed > 0:
                self.log_from_worker("Продолжаю загрузку, несмотря на ошибки исправления имен")

            self.enqueue("connection", value="Загрузка", connected=True)
            stats = upload_files(
                config,
                self.build_excluded_paths(),
                self.log_from_worker,
                lambda value: self.enqueue("current_file", value=value),
                lambda current_stats, processed=0: self.enqueue_stats(current_stats, processed),
                self.stop_event,
            )

            if self.stop_event.is_set():
                self.reset_stats()
                self.enqueue("connection", value="Остановлено", connected=False)
                self.log_from_worker("Загрузка остановлена")
            elif stats.total == 0:
                self.enqueue("connection", value="Нет файлов")
                self.log_from_worker("В выбранной папке нет файлов для загрузки")
            else:
                self.enqueue("connection", value="Завершено", connected=True)
                self.log_from_worker("Загрузка завершена")
                if config.log_file.exists():
                    self.log_from_worker(f"Лог ошибок: {config.log_file}")
        except Exception as error:
            self.enqueue("connection", value="Ошибка", connected=False)
            self.enqueue("error", message=str(error))
        finally:
            self.enqueue("running", value=False)

    def run_download(self, config):
        try:
            self.enqueue("connection", value="Скачивание", connected=True)
            stats = download_files(
                config,
                self.log_from_worker,
                lambda value: self.enqueue("current_file", value=value),
                lambda current_stats, processed=0: self.enqueue_stats(current_stats, processed),
                self.stop_event,
            )

            if self.stop_event.is_set():
                self.reset_stats()
                self.enqueue("connection", value="Остановлено", connected=False)
                self.log_from_worker("Скачивание остановлено")
            elif stats.total == 0:
                self.enqueue("connection", value="Нет файлов", connected=True)
                self.log_from_worker("В выбранной FTP папке нет файлов для скачивания")
            else:
                self.enqueue("connection", value="Завершено", connected=True)
                self.log_from_worker("Скачивание завершено")
                if config.log_file.exists():
                    self.log_from_worker(f"Лог ошибок: {config.log_file}")
        except Exception as error:
            self.enqueue("connection", value="Ошибка", connected=False)
            self.enqueue("error", message=str(error))
        finally:
            self.enqueue("running", value=False)

    def open_remote_browser(self, config):
        if self.remote_browser_state is not None:
            dialog = self.remote_browser_state["dialog"]
            dialog.destroy()

        dialog = tk.Toplevel(self.root)
        dialog.title("FTP папка")
        dialog.geometry("560x420")
        dialog.minsize(420, 320)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)

        path_var = tk.StringVar(value=self.remote_folder_var.get().strip() or "/")

        path_frame = ttk.Frame(dialog, padding=12)
        path_frame.grid(row=0, column=0, sticky="ew")
        path_frame.columnconfigure(1, weight=1)

        ttk.Label(path_frame, text="Текущая папка").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(path_frame, textvariable=path_var, state="readonly").grid(row=0, column=1, sticky="ew")

        list_frame = ttk.Frame(dialog, padding=(12, 0, 12, 0))
        list_frame.grid(row=1, column=0, sticky="nsew")
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        listbox = tk.Listbox(list_frame, activestyle="none")
        listbox.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=listbox.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        listbox.configure(yscrollcommand=scrollbar.set)

        actions = ttk.Frame(dialog, padding=12)
        actions.grid(row=2, column=0, sticky="ew")

        ttk.Button(actions, text="Вверх", command=self.go_remote_browser_up).pack(side="left")
        ttk.Button(actions, text="Открыть", command=self.open_selected_remote_browser_item).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Новая папка", command=self.create_remote_browser_directory).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Обновить", command=self.refresh_remote_browser).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Выбрать", command=self.apply_remote_browser_selection).pack(side="right")
        ttk.Button(actions, text="Отмена", command=self.close_remote_browser).pack(side="right", padx=(0, 8))

        listbox.bind("<Double-Button-1>", self.open_selected_remote_browser_item)
        dialog.protocol("WM_DELETE_WINDOW", self.close_remote_browser)

        self.remote_browser_state = {
            "dialog": dialog,
            "config": config,
            "path_var": path_var,
            "listbox": listbox,
        }
        self.refresh_remote_browser()

    def refresh_remote_browser(self):
        if self.remote_browser_state is None:
            return

        config = self.remote_browser_state["config"]
        path_var = self.remote_browser_state["path_var"]
        listbox = self.remote_browser_state["listbox"]
        dialog = self.remote_browser_state["dialog"]

        try:
            current_dir, directories = list_remote_directories(
                config,
                path_var.get(),
                lambda _message: None,
                threading.Event(),
            )
        except Exception as error:
            messagebox.showerror("Ошибка", str(error), parent=dialog)
            return

        path_var.set(current_dir)
        listbox.delete(0, "end")
        for directory in directories:
            listbox.insert("end", directory)

    def go_remote_browser_up(self):
        if self.remote_browser_state is None:
            return

        current_dir = self.remote_browser_state["path_var"].get()
        parent_dir = posixpath.dirname(current_dir.rstrip("/")) or "/"
        self.remote_browser_state["path_var"].set(parent_dir)
        self.refresh_remote_browser()

    def open_selected_remote_browser_item(self, _event=None):
        if self.remote_browser_state is None:
            return

        listbox = self.remote_browser_state["listbox"]
        selection = listbox.curselection()
        if not selection:
            return

        name = listbox.get(selection[0])
        current_dir = self.remote_browser_state["path_var"].get()
        next_dir = posixpath.join(current_dir, name)
        self.remote_browser_state["path_var"].set(next_dir)
        self.refresh_remote_browser()

    def apply_remote_browser_selection(self):
        if self.remote_browser_state is None:
            return

        selected_path = self.remote_browser_state["path_var"].get() or "/"
        self.remote_folder_var.set(selected_path)
        self.save_current_settings()
        self.close_remote_browser()

    def create_remote_browser_directory(self):
        if self.remote_browser_state is None:
            return

        dialog = self.remote_browser_state["dialog"]
        path_var = self.remote_browser_state["path_var"]
        config = self.remote_browser_state["config"]
        name = simpledialog.askstring("Новая папка", "Имя новой папки", parent=dialog)
        if name is None:
            return

        try:
            created_path = create_remote_directory(
                config,
                path_var.get(),
                name,
                lambda _message: None,
                threading.Event(),
            )
        except Exception as error:
            messagebox.showerror("Ошибка", str(error), parent=dialog)
            return

        path_var.set(created_path)
        self.refresh_remote_browser()

    def close_remote_browser(self):
        if self.remote_browser_state is None:
            return

        dialog = self.remote_browser_state["dialog"]
        self.remote_browser_state = None
        dialog.destroy()

    def stop_upload(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.stop_event.set()
            self.log_from_worker("Запрошена остановка")

    def on_close(self):
        self.close_remote_browser()
        self.save_current_settings()
        if self.worker_thread and self.worker_thread.is_alive():
            self.stop_event.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()
