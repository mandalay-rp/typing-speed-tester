"""Tests for interface language detection, normalization, and translations."""

from __future__ import annotations

import locale

import pytest

from typspeed.localization import (
    DEFAULT_UI_LANGUAGE,
    UI_LANGUAGE_SETTINGS,
    detect_system_language,
    normalize_ui_language,
    resolve_ui_language,
    translate,
)

_LOCALE_VARIABLES = ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")


def clear_locale_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in _LOCALE_VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def test_ui_language_defaults_and_settings() -> None:
    assert DEFAULT_UI_LANGUAGE == "auto"
    assert UI_LANGUAGE_SETTINGS == ("auto", "ru", "en")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("auto", "auto"),
        ("ru", "ru"),
        ("en", "en"),
        (" RU ", "ru"),
        (" En\n", "en"),
        ("de", "auto"),
        ("", "auto"),
        ("   ", "auto"),
        ("russian", "auto"),
        (None, "auto"),
        (123, "auto"),
        (True, "auto"),
    ],
)
def test_normalize_ui_language(raw: object, expected: str) -> None:
    assert normalize_ui_language(raw) == expected


@pytest.mark.parametrize(
    ("variables", "expected"),
    [
        ({"LANG": "ru_RU.UTF-8"}, "ru"),
        ({"LANG": "ru"}, "ru"),
        ({"LANG": "en_US.UTF-8"}, "en"),
        ({"LANG": "de_DE.UTF-8"}, "en"),
        ({"LANG": "C"}, "en"),
        ({"LANG": "POSIX"}, "en"),
        ({"LC_ALL": "en_US.UTF-8", "LANG": "ru_RU.UTF-8"}, "en"),
        ({"LC_MESSAGES": "ru_RU.UTF-8", "LANG": "en_US.UTF-8"}, "ru"),
        ({"LANGUAGE": "ru_RU:en_US", "LANG": "en_US.UTF-8"}, "ru"),
        ({"LANGUAGE": "de_DE:ru_RU", "LANG": "ru_RU.UTF-8"}, "en"),
    ],
)
def test_detect_system_language_uses_locale_environment(
    monkeypatch: pytest.MonkeyPatch,
    variables: dict[str, str],
    expected: str,
) -> None:
    clear_locale_environment(monkeypatch)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(locale, "getlocale", lambda *args: (None, None))

    assert detect_system_language() == expected


@pytest.mark.parametrize(
    ("locale_value", "expected"),
    [
        (("ru_RU", "UTF-8"), "ru"),
        (("Russian_Russia", "1251"), "ru"),
        (("en_US", "UTF-8"), "en"),
        (("C", "UTF-8"), "en"),
        ((None, None), "en"),
    ],
)
def test_detect_system_language_falls_back_to_python_locale(
    monkeypatch: pytest.MonkeyPatch,
    locale_value: tuple[str | None, str | None],
    expected: str,
) -> None:
    clear_locale_environment(monkeypatch)
    monkeypatch.setattr(locale, "getlocale", lambda *args: locale_value)

    assert detect_system_language() == expected


def test_detect_system_language_ignores_locale_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_locale_environment(monkeypatch)

    def broken_getlocale(*args: object) -> tuple[str | None, str | None]:
        raise locale.Error("unsupported locale")

    monkeypatch.setattr(locale, "getlocale", broken_getlocale)
    assert detect_system_language() == "en"


def test_resolve_ui_language_explicit_setting_overrides_system(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_locale_environment(monkeypatch)
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")

    assert resolve_ui_language("auto") == "ru"
    assert resolve_ui_language("en") == "en"
    assert resolve_ui_language("ru") == "ru"
    assert resolve_ui_language("invalid") == "ru"

    monkeypatch.setenv("LANG", "en_US.UTF-8")
    assert resolve_ui_language("auto") == "en"
    assert resolve_ui_language(" RU ") == "ru"


def test_translate_returns_localized_formatted_messages() -> None:
    assert translate("ru", "stats.subtitle", count=3) == (
        "Сохранено тестов: 3 · данные хранятся локально"
    )
    assert translate("en", "stats.subtitle", count=3) == ("Tests saved: 3 · stored locally")
    assert translate("en", "source.wikipedia", code="RU", title="Кошка") == (
        'Wikipedia RU · "Кошка"'
    )
    assert translate("ru", "source.wikipedia", code="RU", title="Кошка") == (
        "Wikipedia RU · «Кошка»"
    )


def test_russian_metric_labels_are_translated_and_english_ones_are_unchanged() -> None:
    assert translate("ru", "common.net_cpm") == "Чистые символы/мин"
    assert translate("ru", "common.gross_cpm") == "Все нажатия/мин"
    assert translate("ru", "stats.metric.avg_net") == "Средняя чистая скорость"
    assert translate("ru", "stats.metric.best_net") == "Лучшая чистая скорость"
    assert translate("ru", "stats.section.progress") == "Динамика чистой скорости"

    assert translate("en", "common.net_cpm") == "Net CPM"
    assert translate("en", "common.gross_cpm") == "Gross CPM"
    assert translate("en", "stats.metric.avg_net") == "Average Net CPM"
    assert translate("en", "stats.metric.best_net") == "Best Net CPM"
    assert translate("en", "stats.section.progress") == "Net CPM progress"
