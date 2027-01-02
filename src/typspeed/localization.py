"""Interface language detection and Russian/English UI translations."""

from __future__ import annotations

import contextlib
import locale
import os
import re
from typing import Final, Literal

UiLanguage = Literal["ru", "en"]
UiLanguageSetting = Literal["auto", "ru", "en"]

DEFAULT_UI_LANGUAGE: Final[UiLanguageSetting] = "auto"
UI_LANGUAGE_SETTINGS: Final[tuple[str, ...]] = ("auto", "ru", "en")

_LOCALE_ENV_VARS: Final[tuple[str, ...]] = ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")

_MESSAGES: dict[UiLanguage, dict[str, str]] = {
    "ru": {
        "common.close": "Закрыть",
        "common.statistics": "Статистика",
        "common.time": "Время",
        "common.remaining": "Осталось",
        "common.accuracy": "Точность",
        "common.progress": "Прогресс",
        "common.file": "Файл",
        "common.url": "URL",
        "common.net_cpm": "Чистые символы/мин",
        "common.gross_cpm": "Все нажатия/мин",
        "common.retry": "Повторить",
        "common.cancel": "Отмена",
        "common.save": "Сохранить",
        "common.settings": "Настройки",
        "app.subtitle": "Тренажёр скорости печати",
        "app.binding.finish_early": "Завершить тест",
        "app.binding.cancel_load": "Отменить загрузку",
        "app.binding.leave_input": "К печати",
        "app.binding.restart_test": "Заново",
        "app.binding.new_text": "Другой текст",
        "app.binding.duration_down": "−30 с",
        "app.binding.duration_up": "+30 с",
        "app.binding.quit": "Выход",
        "controls.duration_down": "−30 с",
        "controls.duration_up": "+30 с",
        "controls.load_url": "Загрузить",
        "controls.wikipedia": "Википедия",
        "controls.open_file": "Открыть",
        "workspace.title": "Текст для набора",
        "loading.text": "Загрузка текста…",
        "loading.active": "Загружаю текст…",
        "error.load_cancelled": "Загрузка отменена.",
        "error.title": "Не удалось загрузить текст",
        "error.hint": "Исправьте URL или путь к файлу и повторите попытку.",
        "error.source_not_loaded": "Источник не загружен",
        "error.notice": "Не удалось загрузить: {message}",
        "error.generic": "Не удалось загрузить текст: {error}",
        "error.unknown_source": "Неизвестный источник текста.",
        "error.empty_source": "Источник не содержит текста для набора.",
        "error.url_required": "Введите URL источника.",
        "error.file_required": "Укажите путь к локальному файлу.",
        "hint.fix_url": "Исправьте URL или нажмите «Повторить»",
        "hint.fix_url_compact": "Исправьте URL",
        "hint.fix_path": "Исправьте путь или нажмите «Повторить»",
        "hint.fix_path_compact": "Исправьте путь",
        "hint.retry": "Нажмите «Повторить»",
        "hint.retry_compact": "Повторите",
        "hint.ready": "Печатайте, чтобы начать · Tab — URL / файл",
        "hint.ready_compact": "Печатайте, чтобы начать",
        "source.untitled": "без названия",
        "source.url": "URL · {title}",
        "source.file": "Файл · {title}",
        "source.wikipedia": "Wikipedia {code} · «{title}»",
        "result.title": "Тест завершён",
        "result.reason.time": "Время вышло",
        "result.reason.text_complete": "Текст набран до конца",
        "result.reason.manual": "Тест завершён досрочно",
        "result.detail": (
            "Верных: {correct} из {typed} · Нажатий: {total} · "
            "Текст: {target} · Прогресс: {progress}%"
        ),
        "result.button.new": "Новый текст",
        "result.button.continue": "Продолжить",
        "result.hint": ("Enter — продолжить · F5 — новый текст\nF2 — статистика · Esc — закрыть"),
        "stats.title": "Статистика и прогресс",
        "stats.empty": "Пока нет завершённых тестов.",
        "stats.empty_hint": (
            "Завершите первый тест — здесь появятся сводка, график прогресса и история результатов."
        ),
        "stats.subtitle": "Сохранено тестов: {count} · данные хранятся локально",
        "stats.metric.tests": "Тестов",
        "stats.metric.avg_net": "Средняя чистая скорость",
        "stats.metric.best_net": "Лучшая чистая скорость",
        "stats.metric.avg_accuracy": "Средняя точность",
        "stats.metric.change": "Динамика",
        "stats.section.progress": "Динамика чистой скорости",
        "stats.trend.single": "Пройдите ещё один тест, чтобы увидеть прогресс.",
        "stats.trend": "К прошлому тесту: {previous} · к первому: {first}",
        "stats.section.history": "Последние результаты",
        "stats.hint": "Esc или F2 — закрыть",
        "stats.chart.empty": "Пока нет данных для графика.",
        "stats.history.number": "№",
        "stats.history.date": "Дата",
        "stats.history.accuracy": "Точн.",
        "stats.history.source": "Источник",
        "stats.save_failed": "Не удалось сохранить статистику в {path}: {error}",
        "time.hour": "ч",
        "time.minute": "мин",
        "time.second": "с",
        "config.save_failed": "Не удалось сохранить настройки в {path}: {error}",
        "texts.language.not_string": "Код языка должен быть строкой, например en или ru.",
        "texts.language.empty": "Укажите код языка, например en или ru.",
        "texts.language.invalid": "Некорректный код языка. Используйте код вроде en или ru.",
        "texts.url.spaces": "URL не должен содержать пробелы.",
        "texts.url.invalid": "Некорректный URL.",
        "texts.url.scheme_domain": (
            "URL должен начинаться с http:// или https:// и содержать домен."
        ),
        "texts.file_path.invalid_char": "Путь к файлу содержит недопустимый символ.",
        "texts.file_path.invalid": "Некорректный путь к файлу.",
        "texts.file.not_found": "Файл не найден: {path}.",
        "texts.file.open_failed": "Не удалось открыть файл: {error}.",
        "texts.file.not_a_file": "Путь указывает не на файл.",
        "texts.url.binary": "URL вернул двоичные данные, а не текст.",
        "texts.http.timeout": "Не удалось загрузить текст: истёк таймаут ({timeout:g} с).",
        "texts.http.redirects": "Слишком много перенаправлений при загрузке URL.",
        "texts.http.connection": (
            "Не удалось подключиться к источнику. Проверьте интернет-соединение и URL."
        ),
        "texts.url.http_error": "Сервер вернул ошибку {status}.",
        "texts.url.unsupported_content": "URL должен возвращать текст или HTML-страницу.",
        "texts.url.too_large": "Страница слишком большая (лимит {limit}).",
        "texts.url.extract_failed": "Не удалось извлечь текст со страницы.",
        "texts.url.empty_text": "Источник вернул пустой текст.",
        "texts.file.too_large": "Файл слишком большой (лимит {limit}).",
        "texts.file.read_failed": "Не удалось прочитать файл: {error}.",
        "texts.file.binary": "Файл содержит двоичные данные, а не текст.",
        "texts.file.empty_text": "Файл не содержит текста для набора.",
        "texts.wikipedia.invalid_response": "Википедия вернула некорректный ответ.",
        "texts.wikipedia.unknown_error": "неизвестная ошибка",
        "texts.wikipedia.api_error": "Википедия вернула ошибку: {info}.",
        "texts.wikipedia.http_error": "Википедия вернула ошибку {status}.",
        "texts.wikipedia.timeout": ("Не удалось загрузить текст из Википедии за {timeout:g} с."),
        "texts.wikipedia.no_article": ("Википедия не вернула текст статьи. Попробуйте ещё раз."),
        "texts.wikipedia.not_enough": (
            "Не удалось получить достаточно текста из Википедии. Попробуйте ещё раз."
        ),
        "texts.offset.not_int": "Смещение должно быть целым числом.",
        "texts.offset.negative": "Смещение не может быть отрицательным.",
        "units.bytes": "Б",
        "units.kb": "КБ",
        "units.mb": "МБ",
        "typing.duration.not_int": "Длительность должна быть целым числом секунд.",
        "typing.duration.range": "Длительность должна быть от {min} до {max} секунд.",
        "typing.duration.step": "Длительность должна быть кратна {step} секундам.",
        "typing.target.empty": "Текст для набора не должен быть пустым.",
        "typing.char.single": "Один ввод должен содержать ровно один символ.",
        "gui.description": "Typspeed GUI — тренажёр скорости печати (символы в минуту).",
        "gui.epilog": (
            "Примеры: typspeed-gui | typspeed-gui -t 2 | typspeed-gui -l ru | "
            "typspeed-gui -u https://example.com/article | typspeed-gui -f ./text.txt | "
            "typspeed-gui --install-shortcut"
        ),
        "gui.missing_dependency": (
            "Для графического интерфейса не установлены зависимости. Установите: "
            'pip install "typing-speed-tester[gui]" '
            "(или добавьте extra gui при установке через uv/pipx)."
        ),
        "gui.browse": "Обзор…",
        "gui.file_dialog.title": "Выберите текстовый файл",
        "gui.file_dialog.filter": "Текстовые файлы (*.txt *.md *.text);;Все файлы (*)",
        "gui.footer_hint": (
            "F5 — новый текст · F2 — статистика · Ctrl+, — настройки · Ctrl+Q — выход"
        ),
        "gui.settings.ui_language": "Язык интерфейса",
        "gui.settings.wikipedia_language": "Язык Википедии",
        "gui.settings.wikipedia_hint": (
            "Код раздела, например en или ru. Применится при следующей загрузке из Википедии."
        ),
        "gui.language.auto": "Авто (как в системе)",
        "gui.language.ru": "Русский",
        "gui.language.en": "Английский",
        "gui.shortcut.install_help": (
            "создать ярлык Typspeed на рабочем столе и в меню приложений и выйти"
        ),
        "gui.shortcut.remove_help": "удалить ярлык Typspeed и выйти",
        "gui.shortcut.hint": (
            "Создаёт ярлык запуска Typspeed для текущего окружения Python "
            "(на рабочем столе и/или в меню приложений)."
        ),
        "gui.shortcut.install_button": "Создать ярлык",
        "gui.shortcut.remove_button": "Удалить ярлык",
        "gui.shortcut.created": "Ярлык создан:\n{paths}",
        "gui.shortcut.removed": "Ярлык удалён:\n{paths}",
        "gui.shortcut.none": "Ярлык не найден.",
        "gui.shortcut.error": "Не удалось изменить ярлык: {error}",
        "cli.description": ("Typspeed — тренажёр скорости печати в терминале (символы в минуту)."),
        "cli.epilog": (
            "Примеры: typspeed | typspeed -t 2 | typspeed -l ru | "
            "typspeed -u https://example.com/article | typspeed -f ./text.txt"
        ),
        "cli.url_help": "загрузить текст по http(s)-адресу на этот запуск",
        "cli.file_help": "загрузить текст из локального файла на этот запуск",
        "cli.time_help": (
            "длительность теста на этот запуск в минутах: целое число от {min} до {max}"
        ),
        "cli.lang_help": (
            "код языка текста Википедии (например, en или ru; по умолчанию {default})"
        ),
        "cli.version_help": "показать версию и выйти",
        "cli.metavar.file": "ПУТЬ",
        "cli.metavar.time": "МИН",
        "cli.metavar.language": "КОД",
        "cli.error.duration_int": "длительность должна быть целым числом минут",
        "cli.error.duration_range": "длительность должна быть от {min} до {max} минут",
        "cli.error.url_and_file": "Нельзя одновременно указать URL и локальный файл.",
    },
    "en": {
        "common.close": "Close",
        "common.statistics": "Statistics",
        "common.time": "Time",
        "common.remaining": "Time left",
        "common.accuracy": "Accuracy",
        "common.progress": "Progress",
        "common.file": "File",
        "common.url": "URL",
        "common.net_cpm": "Net CPM",
        "common.gross_cpm": "Gross CPM",
        "common.retry": "Retry",
        "common.cancel": "Cancel",
        "common.save": "Save",
        "common.settings": "Settings",
        "app.subtitle": "Typing Speed Tester",
        "app.binding.finish_early": "Finish test",
        "app.binding.cancel_load": "Cancel loading",
        "app.binding.leave_input": "Back to typing",
        "app.binding.restart_test": "Restart",
        "app.binding.new_text": "Another text",
        "app.binding.duration_down": "−30 s",
        "app.binding.duration_up": "+30 s",
        "app.binding.quit": "Quit",
        "controls.duration_down": "−30 s",
        "controls.duration_up": "+30 s",
        "controls.load_url": "Load",
        "controls.wikipedia": "Wikipedia",
        "controls.open_file": "Open",
        "workspace.title": "Text to type",
        "loading.text": "Loading text…",
        "loading.active": "Loading text…",
        "error.load_cancelled": "Loading cancelled.",
        "error.title": "Could not load text",
        "error.hint": "Fix the URL or file path and try again.",
        "error.source_not_loaded": "Source not loaded",
        "error.notice": "Failed to load: {message}",
        "error.generic": "Failed to load text: {error}",
        "error.unknown_source": "Unknown text source.",
        "error.empty_source": "The source contains no text to type.",
        "error.url_required": "Enter a source URL.",
        "error.file_required": "Enter a local file path.",
        "hint.fix_url": "Fix the URL or press Retry",
        "hint.fix_url_compact": "Fix URL",
        "hint.fix_path": "Fix the path or press Retry",
        "hint.fix_path_compact": "Fix path",
        "hint.retry": "Press Retry",
        "hint.retry_compact": "Retry",
        "hint.ready": "Start typing · Tab — URL / file",
        "hint.ready_compact": "Start typing",
        "source.untitled": "untitled",
        "source.url": "URL · {title}",
        "source.file": "File · {title}",
        "source.wikipedia": 'Wikipedia {code} · "{title}"',
        "result.title": "Test complete",
        "result.reason.time": "Time is up",
        "result.reason.text_complete": "Text completed",
        "result.reason.manual": "Test finished early",
        "result.detail": (
            "Correct: {correct} of {typed} · Keystrokes: {total} · "
            "Text: {target} · Progress: {progress}%"
        ),
        "result.button.new": "New text",
        "result.button.continue": "Continue",
        "result.hint": ("Enter — continue · F5 — new text\nF2 — statistics · Esc — close"),
        "stats.title": "Statistics and progress",
        "stats.empty": "No completed tests yet.",
        "stats.empty_hint": (
            "Complete your first test to see summary metrics, "
            "a progress chart, and your results history here."
        ),
        "stats.subtitle": "Tests saved: {count} · stored locally",
        "stats.metric.tests": "Tests",
        "stats.metric.avg_net": "Average Net CPM",
        "stats.metric.best_net": "Best Net CPM",
        "stats.metric.avg_accuracy": "Average accuracy",
        "stats.metric.change": "Change",
        "stats.section.progress": "Net CPM progress",
        "stats.trend.single": "Complete one more test to see progress.",
        "stats.trend": "Vs previous test: {previous} · vs first: {first}",
        "stats.section.history": "Recent results",
        "stats.hint": "Esc or F2 — close",
        "stats.chart.empty": "No data for the chart yet.",
        "stats.history.number": "#",
        "stats.history.date": "Date",
        "stats.history.accuracy": "Acc.",
        "stats.history.source": "Source",
        "stats.save_failed": "Could not save statistics to {path}: {error}",
        "time.hour": "h",
        "time.minute": "min",
        "time.second": "s",
        "config.save_failed": "Could not save settings to {path}: {error}",
        "texts.language.not_string": "Language code must be a string, for example en or ru.",
        "texts.language.empty": "Enter a language code, for example en or ru.",
        "texts.language.invalid": "Invalid language code. Use a code like en or ru.",
        "texts.url.spaces": "URL must not contain spaces.",
        "texts.url.invalid": "Invalid URL.",
        "texts.url.scheme_domain": "URL must start with http:// or https:// and include a domain.",
        "texts.file_path.invalid_char": "File path contains an invalid character.",
        "texts.file_path.invalid": "Invalid file path.",
        "texts.file.not_found": "File not found: {path}.",
        "texts.file.open_failed": "Could not open file: {error}.",
        "texts.file.not_a_file": "Path is not a file.",
        "texts.url.binary": "The URL returned binary data instead of text.",
        "texts.http.timeout": "Failed to load text: timed out after {timeout:g} s.",
        "texts.http.redirects": "Too many redirects while loading the URL.",
        "texts.http.connection": (
            "Could not connect to the source. Check your internet connection and URL."
        ),
        "texts.url.http_error": "Server returned error {status}.",
        "texts.url.unsupported_content": "URL must return text or an HTML page.",
        "texts.url.too_large": "The page is too large ({limit} limit).",
        "texts.url.extract_failed": "Could not extract text from the page.",
        "texts.url.empty_text": "The source returned empty text.",
        "texts.file.too_large": "The file is too large ({limit} limit).",
        "texts.file.read_failed": "Could not read file: {error}.",
        "texts.file.binary": "The file contains binary data instead of text.",
        "texts.file.empty_text": "The file contains no text to type.",
        "texts.wikipedia.invalid_response": "Wikipedia returned an invalid response.",
        "texts.wikipedia.unknown_error": "unknown error",
        "texts.wikipedia.api_error": "Wikipedia returned an error: {info}.",
        "texts.wikipedia.http_error": "Wikipedia returned error {status}.",
        "texts.wikipedia.timeout": "Could not load Wikipedia text within {timeout:g} s.",
        "texts.wikipedia.no_article": "Wikipedia did not return article text. Try again.",
        "texts.wikipedia.not_enough": ("Could not get enough text from Wikipedia. Try again."),
        "texts.offset.not_int": "Offset must be an integer.",
        "texts.offset.negative": "Offset cannot be negative.",
        "units.bytes": "B",
        "units.kb": "KB",
        "units.mb": "MB",
        "typing.duration.not_int": "Duration must be a whole number of seconds.",
        "typing.duration.range": "Duration must be from {min} to {max} seconds.",
        "typing.duration.step": "Duration must be a multiple of {step} seconds.",
        "typing.target.empty": "Text to type must not be empty.",
        "typing.char.single": "A single input must contain exactly one character.",
        "gui.description": "Typspeed GUI — typing speed trainer (characters per minute).",
        "gui.epilog": (
            "Examples: typspeed-gui | typspeed-gui -t 2 | typspeed-gui -l ru | "
            "typspeed-gui -u https://example.com/article | typspeed-gui -f ./text.txt | "
            "typspeed-gui --install-shortcut"
        ),
        "gui.missing_dependency": (
            "GUI dependencies are not installed. Install them with: "
            'pip install "typing-speed-tester[gui]" '
            "(or add the gui extra when installing with uv/pipx)."
        ),
        "gui.browse": "Browse…",
        "gui.file_dialog.title": "Choose a text file",
        "gui.file_dialog.filter": "Text files (*.txt *.md *.text);;All files (*)",
        "gui.footer_hint": ("F5 — new text · F2 — statistics · Ctrl+, — settings · Ctrl+Q — quit"),
        "gui.settings.ui_language": "Interface language",
        "gui.settings.wikipedia_language": "Wikipedia language",
        "gui.settings.wikipedia_hint": (
            "Section code, for example en or ru. Applies the next time text is loaded "
            "from Wikipedia."
        ),
        "gui.language.auto": "Auto (system language)",
        "gui.language.ru": "Russian",
        "gui.language.en": "English",
        "gui.shortcut.install_help": (
            "create a Typspeed desktop and applications-menu shortcut and exit"
        ),
        "gui.shortcut.remove_help": "remove the Typspeed shortcut and exit",
        "gui.shortcut.hint": (
            "Creates a Typspeed launcher for the current Python environment "
            "(on the desktop and/or in the applications menu)."
        ),
        "gui.shortcut.install_button": "Create shortcut",
        "gui.shortcut.remove_button": "Remove shortcut",
        "gui.shortcut.created": "Shortcut created:\n{paths}",
        "gui.shortcut.removed": "Shortcut removed:\n{paths}",
        "gui.shortcut.none": "No shortcut was found.",
        "gui.shortcut.error": "Could not update the shortcut: {error}",
        "cli.description": "Typspeed — terminal typing speed trainer (characters per minute).",
        "cli.epilog": (
            "Examples: typspeed | typspeed -t 2 | typspeed -l ru | "
            "typspeed -u https://example.com/article | typspeed -f ./text.txt"
        ),
        "cli.url_help": "load text from an http(s) URL for this run",
        "cli.file_help": "load text from a local file for this run",
        "cli.time_help": (
            "test duration for this run in minutes: a whole number from {min} to {max}"
        ),
        "cli.lang_help": (
            "Wikipedia text language code (for example, en or ru; default {default})"
        ),
        "cli.version_help": "show version and exit",
        "cli.metavar.file": "PATH",
        "cli.metavar.time": "MIN",
        "cli.metavar.language": "CODE",
        "cli.error.duration_int": "duration must be a whole number of minutes",
        "cli.error.duration_range": "duration must be from {min} to {max} minutes",
        "cli.error.url_and_file": "Cannot specify both a URL and a local file.",
    },
}


def normalize_ui_language(setting: object) -> UiLanguageSetting:
    """Normalize a configured UI language setting, falling back to ``auto``."""
    if isinstance(setting, str):
        candidate = setting.strip().lower()
        if candidate in UI_LANGUAGE_SETTINGS:
            return candidate  # type: ignore[return-value]
    return DEFAULT_UI_LANGUAGE


def _language_from_locale_name(value: object) -> UiLanguage | None:
    if not isinstance(value, str):
        return None
    for entry in value.split(":"):
        candidate = entry.strip()
        if not candidate:
            continue
        lowered = candidate.lower().replace("-", "_")
        primary = re.split(r"[._@]", lowered, maxsplit=1)[0]
        if primary in {"ru", "russian"} or primary.startswith("russian_"):
            return "ru"
        if primary:
            return "en"
    return None


def _detect_python_locale_language() -> UiLanguage | None:
    candidates: list[tuple[str | None, str | None]] = []
    category = getattr(locale, "LC_MESSAGES", None)
    if category is not None:
        with contextlib.suppress(ValueError, TypeError, locale.Error):
            candidates.append(locale.getlocale(category))
    with contextlib.suppress(ValueError, TypeError, locale.Error):
        candidates.append(locale.getlocale())
    for language_name, _encoding in candidates:
        detected = _language_from_locale_name(language_name)
        if detected is not None:
            return detected
    return None


def detect_system_language() -> UiLanguage:
    """Return ``ru`` for a Russian system locale and ``en`` otherwise."""
    for variable in _LOCALE_ENV_VARS:
        detected = _language_from_locale_name(os.environ.get(variable))
        if detected is not None:
            return detected
    return _detect_python_locale_language() or "en"


def resolve_ui_language(setting: object = DEFAULT_UI_LANGUAGE) -> UiLanguage:
    """Resolve an explicit setting or ``auto`` to the active UI language."""
    normalized = normalize_ui_language(setting)
    if normalized == "ru":
        return "ru"
    if normalized == "en":
        return "en"
    return detect_system_language()


def translate(language: object, key: str, /, **values: object) -> str:
    """Return the localized message for ``key`` in the given UI language."""
    lang = resolve_ui_language(language)
    template = _MESSAGES[lang][key]
    if values:
        return template.format(**values)
    return template


__all__ = [
    "DEFAULT_UI_LANGUAGE",
    "UI_LANGUAGE_SETTINGS",
    "UiLanguage",
    "UiLanguageSetting",
    "detect_system_language",
    "normalize_ui_language",
    "resolve_ui_language",
    "translate",
]
