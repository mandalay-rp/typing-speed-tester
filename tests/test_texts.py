"""Tests for text sources, extraction, normalization, and target slicing."""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from typspeed.texts import (
    DEFAULT_LANGUAGE,
    MAX_TARGET_CHARS,
    POOL_MAX_CHARS,
    USER_AGENT,
    SourceError,
    TextDocument,
    clean_wikipedia_extract,
    extract_text_from_html,
    fetch_file_text,
    fetch_url_text,
    fetch_wikipedia_text,
    normalize_text,
    required_chars,
    select_target,
    select_target_from_normalized,
    truncate_at_word,
    validate_file_path,
    validate_language,
    validate_local_file,
    validate_url,
    wikipedia_api_url,
)


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    )


# ---------------------------------------------------------------------------
# Validation, normalization, slicing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://example.com/article", "https://example.com/article"),
        (" http://example.com/a?b=1 ", "http://example.com/a?b=1"),
        ("HTTPS://EXAMPLE.COM", "HTTPS://EXAMPLE.COM"),
    ],
)
def test_validate_url_accepts_http_urls(raw: str, expected: str) -> None:
    assert validate_url(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "example.com",
        "ftp://example.com/text",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "http://",
        "https:///path",
        "https://example.com/has space",
    ],
)
def test_validate_url_rejects_invalid_urls(raw: str) -> None:
    with pytest.raises(SourceError):
        validate_url(raw)


@pytest.mark.parametrize("raw", [None, 123, ["https://example.com"]])
def test_validate_url_rejects_non_strings(raw: object) -> None:
    with pytest.raises(SourceError, match="Введите URL"):
        validate_url(raw)  # type: ignore[arg-type]


def test_normalize_text_collapses_whitespace_and_removes_invisible_chars() -> None:
    raw = "  Привет\u00a0\u00a0мир!\n\nЭто\tтест\u200b\u00ad  "
    assert normalize_text(raw) == "Привет мир! Это тест"
    assert normalize_text("a\x00b\x07c") == "abc"
    assert normalize_text("") == ""
    assert normalize_text(" \n\t\u00a0 ") == ""


def test_normalize_text_applies_nfc() -> None:
    decomposed = "и\u0306"
    assert decomposed != "й"
    assert normalize_text(decomposed) == "й"
    assert normalize_text("йод и ёж, Ёлка") == "йод и еж, Елка"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("«Кошка» — животное …", '"Кошка" - животное ...'),
        ("“Double” ‘single’ „quoted‟ ‚low‛", "\"Double\" 'single' \"quoted\" 'low'"),
        ("a – b — c − d ‐ e", "a - b - c - d - e"),
        ("2×3 ÷ 4 ± 5 ≤ 6 ≥ 7 ≠ 8 ≈ 9", "2x3 / 4 +/- 5 <= 6 >= 7 != 8 ~ 9"),
        ("x² + y₃ … ﬁle", "x2 + y3 ... file"),
        ("Café naïve — Æsir, Straße, Łódź", "Cafe naive - AEsir, Strasse, Lodz"),
        ("и\u0301 ё\u0301", "и е"),
    ],
)
def test_normalize_text_replaces_hard_to_type_characters(raw: str, expected: str) -> None:
    result = normalize_text(raw)
    assert result == expected
    assert normalize_text(result) == result


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Ελληνικά", "Ellinika"),
        ("αβγδεζηθικλμνξοπρστυφχψω ς", "avgdezithiklmnxoprstyfchpso s"),
        ("שלום", "slvm"),
        ("مرحبا بالعالم", "mrhb bl`lm"),
        ("გამარჯობა", "gamarjoba"),
        ("Բարև աշխարհ", "Barev ashkharh"),
        ("こんにちは", "konnichiha"),
        ("カタカナ", "katakana"),
        ("你好世界", "NiHaoShiJie"),
        ("안녕하세요", "AnNyeongHaSeYo"),
    ],
)
def test_normalize_text_transliterates_non_latin_non_cyrillic_letters(
    raw: str, expected: str
) -> None:
    result = normalize_text(raw)
    assert result == expected
    assert normalize_text(result) == result
    assert not any(
        unicodedata.category(char).startswith("L")
        and not unicodedata.name(char, "").startswith("CYRILLIC")
        and not char.isascii()
        for char in result
    )


def test_normalize_text_deletes_non_transliterable_letters() -> None:
    assert normalize_text("до𒀀после") == "допосле"
    assert normalize_text("left 𒀀 right") == "left right"
    assert normalize_text("𒀀𒀁") == ""
    assert normalize_text("a𐊱b") == "ab"


def test_normalize_text_simplifies_compatibility_latin_letters() -> None:
    assert normalize_text("Ａ 𝐁 K Å") == "A B K A"


def test_normalize_text_keeps_modern_russian_cyrillic() -> None:
    raw = "Съешь же ещё этих мягких французских булок, да выпей чаю."
    result = normalize_text(raw)
    assert result == "Съешь же еще этих мягких французских булок, да выпей чаю."
    assert normalize_text(result) == result


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ƛəŋ", "leng"),
        ("Ѣѣ Ѳѳ їєґ", "Ee Ff iieg"),
        ("Привет ƛ и Ѣ", "Привет l и E"),
    ],
)
def test_normalize_text_transliterates_extended_latin_and_cyrillic(raw: str, expected: str) -> None:
    result = normalize_text(raw)
    assert result == expected
    assert normalize_text(result) == result


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("😀", ""),
        ("Привет 😀 мир 👋", "Привет мир"),
        ("👨‍👩‍👧‍👦 и ❤️", "и"),
        ("№ 5, 20°C, €10, ©", "No 5, 20degC, EUR10, (C)"),
        ("٣ ３ ①", "3 3 1"),
        ("、。「」", ",.[]"),
    ],
)
def test_normalize_text_replaces_or_removes_non_typeable_symbols(raw: str, expected: str) -> None:
    result = normalize_text(raw)
    assert result == expected
    assert normalize_text(result) == result


def test_validate_language_and_wikipedia_api_url() -> None:
    assert DEFAULT_LANGUAGE == "en"
    assert validate_language(" EN ") == "en"
    assert validate_language("ru") == "ru"
    assert validate_language("zh-yue") == "zh-yue"
    assert wikipedia_api_url() == "https://en.wikipedia.org/w/api.php"
    assert wikipedia_api_url("ru") == "https://ru.wikipedia.org/w/api.php"
    assert wikipedia_api_url("ZH-yue") == "https://zh-yue.wikipedia.org/w/api.php"


@pytest.mark.parametrize("language", ["", "   ", "e", "русский", "en us", "../x", "en_US"])
def test_validate_language_rejects_invalid_codes(language: str) -> None:
    with pytest.raises(ValueError, match="язык"):
        validate_language(language)


def test_validate_language_rejects_non_string() -> None:
    with pytest.raises(ValueError, match="язык"):
        validate_language(123)  # type: ignore[arg-type]


def test_validation_errors_are_localized_in_english() -> None:
    with pytest.raises(ValueError, match="Language code must be a string"):
        validate_language(123, ui_language="en")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Enter a language code"):
        validate_language("  ", ui_language="en")
    with pytest.raises(ValueError, match="Invalid language code"):
        validate_language("en us", ui_language="en")

    with pytest.raises(SourceError, match="Enter a source URL"):
        validate_url("", ui_language="en")
    with pytest.raises(SourceError, match="Enter a source URL"):
        validate_url(123, ui_language="en")  # type: ignore[arg-type]
    with pytest.raises(SourceError, match="must start with http"):
        validate_url("ftp://example.com/text", ui_language="en")
    with pytest.raises(SourceError, match="Enter a local file path"):
        validate_file_path("  ", ui_language="en")
    with pytest.raises(SourceError, match="File not found"):
        validate_local_file("/definitely/missing.txt", ui_language="en")
    with pytest.raises(ValueError, match="Offset must be an integer"):
        select_target("abcdef", 60, offset=1.5, ui_language="en")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Duration must be from 30 to 600"):
        required_chars(10, ui_language="en")

    with pytest.raises(ValueError, match="Длительность должна быть от 30 до 600"):
        required_chars(10, ui_language="ru")


@pytest.mark.parametrize(
    ("duration", "expected"),
    [(30, 450), (60, 900), (90, 1350), (300, 4500), (600, MAX_TARGET_CHARS)],
)
def test_required_chars(duration: int, expected: int) -> None:
    assert required_chars(duration) == expected


def test_required_chars_rejects_invalid_duration() -> None:
    with pytest.raises(ValueError):
        required_chars(45)


def test_truncate_at_word_prefers_word_boundaries() -> None:
    text = "abc def ghi"
    assert truncate_at_word(text, 100) == text
    assert truncate_at_word(text, 8) == "abc def"
    assert truncate_at_word(text, 7) == "abc def"
    assert truncate_at_word(text, 6) == "abc"
    assert truncate_at_word(text, 5) == "abc"
    assert truncate_at_word("abcdefghij", 5) == "abcde"
    assert truncate_at_word(text, 0) == ""
    assert truncate_at_word("", 5) == ""


def test_select_target_uses_word_boundary_and_respects_duration() -> None:
    source = ("Слово " * 3000).strip()
    target = select_target(source, 30)
    assert target
    assert len(target) <= required_chars(30)
    assert source.startswith(target)
    assert source[len(target)] == " "
    assert not target.endswith("Слов")

    short = select_target("  Короткий\u00a0текст  ", 60)
    assert short == "Короткий текст"


def test_select_target_for_ten_minutes() -> None:
    source = ("Длинный текст для проверки запаса. " * 500).strip()
    target = select_target(source, 600)
    assert len(target) <= MAX_TARGET_CHARS
    assert len(target) > 8000
    assert source.startswith(target)
    assert source[len(target)] == " "


def test_select_target_with_offset_continues_from_exact_position() -> None:
    source = ("abcdefghij klmnopqrst " * 80).strip()
    normalized = normalize_text(source)
    continued = select_target(source, 30, offset=3)
    assert continued == select_target_from_normalized(normalized, 30, offset=3)
    assert continued.startswith("defghij klmnopqrst")
    assert len(continued) <= required_chars(30)
    assert select_target(source, 30, offset=len(normalized)) == ""
    assert select_target("  ab—cd  ", 60, offset=3) == "cd"


@pytest.mark.parametrize("offset", [-1, True, 1.5, "3"])
def test_select_target_rejects_invalid_offset(offset: object) -> None:
    with pytest.raises(ValueError):
        select_target("abcdef", 60, offset=offset)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# HTML extraction
# ---------------------------------------------------------------------------


def test_extract_text_from_html_prefers_article_and_removes_chrome() -> None:
    html = """
    <html>
      <head><title>Заголовок страницы</title><style>.x { color: red; }</style></head>
      <body>
        <header>Шапка сайта</header>
        <nav>Навигация</nav>
        <main>
          <article>
            <h1>Заголовок</h1>
            <p>Первый абзац текста.</p>
            <p>Второй абзац с <sup class="reference">[1]</sup>ссылкой.</p>
            <script>alert("x")</script>
            <table><tr><td>Таблица</td></tr></table>
            <form>Поиск</form>
            <button>Кнопка</button>
          </article>
        </main>
        <aside>Реклама</aside>
        <footer>Подвал</footer>
      </body>
    </html>
    """
    assert extract_text_from_html(html) == (
        "Заголовок Первый абзац текста. Второй абзац с ссылкой."
    )


def test_extract_text_from_html_cleans_wikipedia_like_markup() -> None:
    html = """
    <html><body>
      <div id="content">
        <h1>Заголовок</h1>
        <div class="mw-parser-output">
          <p>Первый абзац.</p>
          <div class="mw-editsection">править</div>
          <table class="infobox"><tr><td>Инфобокс</td></tr></table>
          <p>Второй абзац с <sup class="reference">[1]</sup>сноской.</p>
          <ol class="references"><li>Источник</li></ol>
          <div class="navbox">Навигация</div>
        </div>
      </div>
    </body></html>
    """
    assert extract_text_from_html(html) == "Заголовок Первый абзац. Второй абзац с сноской."


def test_extract_text_from_html_falls_back_to_body() -> None:
    html = """
    <html><body>
      <div><p>Простой текст без семантических тегов, но его достаточно для извлечения.</p></div>
    </body></html>
    """
    assert extract_text_from_html(html) == (
        "Простой текст без семантических тегов, но его достаточно для извлечения."
    )


def test_clean_wikipedia_extract_removes_headings_and_stress_marks() -> None:
    raw = (
        "Бесчи́нье — деревня в районе.\n"
        "== История ==\n"
        "Село основано в 1783 году.\n"
        "=== География ===\n"
        "Рядом протекает река.\n"
        "== См. также ==\n"
    )
    assert clean_wikipedia_extract(raw) == (
        "Бесчинье - деревня в районе. Село основано в 1783 году. Рядом протекает река."
    )
    assert clean_wikipedia_extract("  == Только заголовок ==  ") == ""
    assert clean_wikipedia_extract("") == ""
    assert clean_wikipedia_extract("Ёлка — «тест» …") == 'Елка - "тест" ...'


def test_extract_text_from_html_returns_empty_for_empty_page() -> None:
    assert extract_text_from_html("") == ""
    assert extract_text_from_html("<html><body><script>alert(1)</script></body></html>") == ""


def test_extract_text_from_html_normalizes_only_the_selected_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    original = normalize_text

    def counting_normalize(raw: str) -> str:
        calls.append(raw)
        return original(raw)

    monkeypatch.setattr("typspeed.texts.normalize_text", counting_normalize)
    html = """
    <html><body>
      <main><p>Короткий основной блок.</p></main>
      <article><p>Самый длинный содержательный блок страницы, который должен быть выбран
      для извлечения текста.</p></article>
      <div id="content"><p>Ещё один альтернативный блок текста.</p></div>
    </body></html>
    """
    assert extract_text_from_html(html) == (
        "Самый длинный содержательный блок страницы, который должен быть выбран "
        "для извлечения текста."
    )
    assert len(calls) == 1
    assert calls[0].startswith("Самый длинный")


# ---------------------------------------------------------------------------
# Custom URL loading
# ---------------------------------------------------------------------------


def test_fetch_url_text_plain_text() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            content="  Привет\nмир  ".encode(),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )

    with make_client(handler) as client:
        document = fetch_url_text("https://example.com/text.txt", client=client)

    assert document == TextDocument(
        text="Привет мир",
        title="example.com",
        source_url="https://example.com/text.txt",
    )
    assert len(requests) == 1
    assert requests[0].headers["user-agent"] == USER_AGENT
    assert "text/html" in requests[0].headers["accept"]


def test_fetch_url_text_html_article() -> None:
    html = """
    <html><body>
      <nav>Меню</nav>
      <article>
        <h1>Статья</h1>
        <p>Достаточно длинный текст статьи, чтобы он был выбран как основной контент страницы.</p>
      </article>
      <footer>Подвал</footer>
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=html.encode("utf-8"),
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    with make_client(handler) as client:
        document = fetch_url_text("https://example.org/news/page", client=client)

    assert document.text == (
        "Статья Достаточно длинный текст статьи, чтобы он был выбран как основной контент страницы."
    )
    assert document.title == "example.org"
    assert document.source_url == "https://example.org/news/page"


def test_fetch_url_text_detects_meta_charset() -> None:
    html = (
        '<html><head><meta charset="windows-1251"></head><body><article>'
        "<p>Это русский текст в кодировке Windows-1251, достаточно длинный для проверки.</p>"
        "</article></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=html.encode("cp1251"),
            headers={"Content-Type": "text/html"},
        )

    with make_client(handler) as client:
        document = fetch_url_text("https://example.ru/article", client=client)

    assert "русский текст в кодировке Windows-1251" in document.text


def test_fetch_url_text_without_content_type_detects_html() -> None:
    html = (
        "<!doctype html><html><body><article><p>"
        "Текст без заголовка Content-Type, но с явным HTML-документом и достаточной длиной."
        "</p></article></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=html.encode("utf-8"))

    with make_client(handler) as client:
        document = fetch_url_text("https://example.com/page", client=client)

    assert document.text.startswith("Текст без заголовка Content-Type")


def test_fetch_url_text_follows_redirects_and_uses_final_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "https://example.com/final"})
        return httpx.Response(
            200,
            content=b"Final text content.",
            headers={"Content-Type": "text/plain"},
        )

    with make_client(handler) as client:
        document = fetch_url_text("https://example.com/start", client=client)

    assert document.text == "Final text content."
    assert document.source_url == "https://example.com/final"


def test_fetch_url_text_does_not_close_injected_client() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"text", headers={"Content-Type": "text/plain"})

    with make_client(handler) as client:
        fetch_url_text("https://example.com/text", client=client)
        assert client.is_closed is False


def test_fetch_url_text_truncates_long_pool() -> None:
    long_text = ("слово " * 5000).strip()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=long_text.encode(), headers={"Content-Type": "text/plain"}
        )

    with make_client(handler) as client:
        document = fetch_url_text("https://example.com/long.txt", client=client)

    assert len(document.text) <= POOL_MAX_CHARS
    assert len(document.text) > POOL_MAX_CHARS - 10
    assert not document.text.endswith("сло")


def test_fetch_url_text_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, content=b"not found", headers={"Content-Type": "text/plain"})

    with make_client(handler) as client, pytest.raises(SourceError, match="404"):
        fetch_url_text("https://example.com/missing", client=client)


def test_fetch_url_text_rejects_unsupported_content_type() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b'{"text": "hello"}',
            headers={"Content-Type": "application/json"},
        )

    with make_client(handler) as client, pytest.raises(SourceError, match="текст или HTML"):
        fetch_url_text("https://example.com/data.json", client=client)


def test_fetch_url_text_rejects_oversized_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"a" * 100,
            headers={"Content-Type": "text/plain"},
        )

    with make_client(handler) as client, pytest.raises(SourceError, match=r"лимит 50 Б"):
        fetch_url_text("https://example.com/big", client=client, max_bytes=50)
    with make_client(handler) as client, pytest.raises(SourceError, match=r"\(50 B limit\)"):
        fetch_url_text(
            "https://example.com/big",
            client=client,
            max_bytes=50,
            ui_language="en",
        )


def test_fetch_url_text_rejects_binary_and_empty_content() -> None:
    def binary(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"abc\x00def", headers={"Content-Type": "text/plain"})

    with make_client(binary) as client, pytest.raises(SourceError, match="двоичные"):
        fetch_url_text("https://example.com/bin", client=client)

    def empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"  \n ", headers={"Content-Type": "text/plain"})

    with make_client(empty) as client, pytest.raises(SourceError, match="пустой"):
        fetch_url_text("https://example.com/empty", client=client)


def test_fetch_url_text_html_without_readable_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"<html><body><script>only()</script></body></html>",
            headers={"Content-Type": "text/html"},
        )

    with make_client(handler) as client, pytest.raises(SourceError, match="извлечь текст"):
        fetch_url_text("https://example.com/js-only", client=client)


def test_fetch_url_text_timeout_and_connection_errors() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with make_client(timeout) as client, pytest.raises(SourceError, match="таймаут"):
        fetch_url_text("https://example.com/slow", client=client, timeout=3)

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with make_client(unreachable) as client, pytest.raises(SourceError, match="подключиться"):
        fetch_url_text("https://example.com/down", client=client)


def test_fetch_url_text_validates_url_before_request() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        nonlocal called
        called = True
        return httpx.Response(200, content=b"text")

    with make_client(handler) as client, pytest.raises(SourceError):
        fetch_url_text("ftp://example.com/text", client=client)
    assert called is False


# ---------------------------------------------------------------------------
# Local file loading
# ---------------------------------------------------------------------------


def test_validate_file_path_normalizes_and_expands_user(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    assert validate_file_path("  ~/texts/test.txt  ") == str(tmp_path / "texts" / "test.txt")
    assert validate_file_path("notes/test.txt") == str(tmp_path / "notes" / "test.txt")


@pytest.mark.parametrize("raw", ["", "   ", "bad\x00path"])
def test_validate_file_path_rejects_invalid_paths(raw: str) -> None:
    with pytest.raises(SourceError):
        validate_file_path(raw)


def test_validate_file_path_rejects_non_string() -> None:
    with pytest.raises(SourceError):
        validate_file_path(123)  # type: ignore[arg-type]


def test_validate_local_file_requires_existing_regular_file(tmp_path: Path) -> None:
    passage = tmp_path / "passage.txt"
    passage.write_text("текст", encoding="utf-8")
    assert validate_local_file(f" {passage} ") == str(passage)

    with pytest.raises(SourceError, match="не найден"):
        validate_local_file(str(tmp_path / "missing.txt"))
    with pytest.raises(SourceError, match="не на файл"):
        validate_local_file(str(tmp_path))


def test_fetch_file_text_reads_normalizes_and_keeps_filename(tmp_path: Path) -> None:
    passage = tmp_path / "passage.txt"
    passage.write_text("  Ёлка — «тест»\n\n  Привет  ", encoding="utf-8")

    document = fetch_file_text(str(passage))

    assert document == TextDocument(text='Елка - "тест" Привет', title="passage.txt")
    assert document.source_url is None


def test_fetch_file_text_expands_user_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    passage = tmp_path / "tilde.txt"
    passage.write_text("Текст из домашнего каталога", encoding="utf-8")

    assert fetch_file_text("~/tilde.txt").text == "Текст из домашнего каталога"


def test_fetch_file_text_supports_utf8_bom_and_utf16(tmp_path: Path) -> None:
    utf8_bom = tmp_path / "bom.txt"
    utf8_bom.write_bytes(b"\xef\xbb\xbf" + "Привет мир".encode())
    assert fetch_file_text(str(utf8_bom)).text == "Привет мир"

    utf16 = tmp_path / "utf16.txt"
    utf16.write_bytes("Привет мир".encode("utf-16"))
    assert fetch_file_text(str(utf16)).text == "Привет мир"


def test_fetch_file_text_truncates_long_pool(tmp_path: Path) -> None:
    passage = tmp_path / "long.txt"
    passage.write_text(("слово " * 5000).strip(), encoding="utf-8")

    document = fetch_file_text(str(passage))

    assert len(document.text) <= POOL_MAX_CHARS
    assert len(document.text) > POOL_MAX_CHARS - 10
    assert not document.text.endswith("сло")


def test_fetch_file_text_rejects_missing_and_directory(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="не найден"):
        fetch_file_text(str(tmp_path / "missing.txt"))
    with pytest.raises(SourceError, match="не на файл"):
        fetch_file_text(str(tmp_path))


def test_fetch_file_text_rejects_oversized_file(tmp_path: Path) -> None:
    passage = tmp_path / "big.txt"
    passage.write_text("a" * 100, encoding="utf-8")

    with pytest.raises(SourceError, match=r"лимит 50 Б"):
        fetch_file_text(str(passage), max_bytes=50)
    with pytest.raises(SourceError, match=r"\(50 B limit\)"):
        fetch_file_text(str(passage), max_bytes=50, ui_language="en")
    with pytest.raises(SourceError, match=r"лимит 80 Б"):
        fetch_file_text(str(passage), max_bytes=80)


def test_fetch_file_text_rejects_binary_and_empty_content(tmp_path: Path) -> None:
    binary = tmp_path / "binary.dat"
    binary.write_bytes(b"abc\x00def")
    with pytest.raises(SourceError, match="двоичные"):
        fetch_file_text(str(binary))

    empty = tmp_path / "empty.txt"
    empty.write_text("  \n\t ", encoding="utf-8")
    with pytest.raises(SourceError, match="текста"):
        fetch_file_text(str(empty))


def test_fetch_file_text_handles_read_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    passage = tmp_path / "passage.txt"
    passage.write_text("текст", encoding="utf-8")

    def fail_open(self: Path, *args: object, **kwargs: object) -> object:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "open", fail_open)

    with pytest.raises(SourceError, match="Не удалось прочитать"):
        fetch_file_text(str(passage))


# ---------------------------------------------------------------------------
# Wikipedia loading
# ---------------------------------------------------------------------------


def wiki_response(title: str, extract: str, page_id: int = 1) -> httpx.Response:
    payload = {
        "query": {
            "pages": [
                {
                    "pageid": page_id,
                    "title": title,
                    "extract": extract,
                    "fullurl": f"https://ru.wikipedia.org/wiki/{page_id}",
                }
            ]
        }
    }
    return httpx.Response(200, json=payload)


def test_fetch_wikipedia_text_accumulates_pages_and_uses_expected_params() -> None:
    requests: list[httpx.Request] = []
    responses = [
        wiki_response("Первая", "А" * 20, page_id=1),
        wiki_response("Вторая", "Б" * 30, page_id=2),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return responses[len(requests) - 1]

    with make_client(handler) as client:
        document = fetch_wikipedia_text(
            client=client,
            api_url="https://ru.wikipedia.org/w/api.php",
            needed_chars=45,
            max_attempts=4,
        )

    assert document.text == "А" * 20 + " " + "Б" * 24
    assert document.title == "Первая"
    assert document.source_url == "https://ru.wikipedia.org/wiki/1"
    assert len(requests) == 2

    request = requests[0]
    assert request.headers["user-agent"] == USER_AGENT
    params = request.url.params
    assert params["action"] == "query"
    assert params["generator"] == "random"
    assert params["grnnamespace"] == "0"
    assert params["grnlimit"] == "5"
    assert params["prop"] == "extracts|info"
    assert params["inprop"] == "url"
    assert params["explaintext"] == "1"
    assert params["exlimit"] == "max"
    assert params["format"] == "json"
    assert params["formatversion"] == "2"
    assert "exchars" not in params


def test_fetch_wikipedia_text_reads_multiple_pages_from_one_response() -> None:
    payload = {
        "query": {
            "pages": [
                {
                    "pageid": 1,
                    "title": "Первая",
                    "extract": "А" * 20,
                    "fullurl": "https://ru.wikipedia.org/wiki/1",
                },
                {
                    "pageid": 2,
                    "title": "Вторая",
                    "extract": "Б" * 30,
                    "fullurl": "https://ru.wikipedia.org/wiki/2",
                },
            ]
        }
    }
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=payload)

    with make_client(handler) as client:
        document = fetch_wikipedia_text(
            client=client,
            needed_chars=45,
            max_attempts=4,
        )

    assert calls == 1
    assert document.title == "Первая"
    assert document.source_url == "https://ru.wikipedia.org/wiki/1"
    assert document.text == "А" * 20 + " " + "Б" * 24


def test_fetch_wikipedia_text_enforces_total_timeout() -> None:
    now = [0.0]
    calls = 0

    def clock() -> float:
        return now[0]

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        now[0] += 6.0
        return wiki_response(f"Страница {calls}", "текст")

    with (
        make_client(handler) as client,
        pytest.raises(SourceError, match=r"за 10 с"),
    ):
        fetch_wikipedia_text(
            client=client,
            needed_chars=100,
            max_attempts=10,
            total_timeout=10.0,
            monotonic=clock,
        )
    assert calls == 2


def test_fetch_wikipedia_text_selects_wikipedia_language() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return wiki_response("Кошка", "Кошка — домашнее животное, одно из самых популярных.")

    with make_client(handler) as client:
        document = fetch_wikipedia_text(client=client, needed_chars=52)

    assert requests[0].url.host == "en.wikipedia.org"
    assert document.text == "Кошка - домашнее животное, одно из самых популярных."

    with make_client(handler) as client:
        fetch_wikipedia_text(client=client, language="ru", needed_chars=52)
    assert requests[1].url.host == "ru.wikipedia.org"

    with make_client(handler) as client:
        fetch_wikipedia_text(client=client, api_url="https://example.org/api.php", needed_chars=52)
    assert requests[2].url.host == "example.org"


def test_fetch_wikipedia_text_skips_duplicate_titles() -> None:
    responses = [
        wiki_response("Дубль", "А" * 20),
        wiki_response("Дубль", "В" * 20),
        wiki_response("Новая", "Б" * 30),
    ]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        response = responses[calls]
        calls += 1
        return response

    with make_client(handler) as client:
        document = fetch_wikipedia_text(client=client, needed_chars=45, max_attempts=5)

    assert calls == 3
    assert document.title == "Дубль"
    assert document.text.startswith("А" * 20 + " " + "Б" * 24)
    assert "В" * 5 not in document.text


def test_fetch_wikipedia_text_skips_empty_extracts() -> None:
    responses = [
        wiki_response("Пустая", "   "),
        wiki_response("Полная", "Текст статьи " * 5),
    ]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        response = responses[calls]
        calls += 1
        return response

    with make_client(handler) as client:
        document = fetch_wikipedia_text(client=client, needed_chars=30, max_attempts=3)

    assert calls == 2
    assert document.title == "Полная"
    assert document.text.startswith("Текст статьи Текст статьи")


def test_fetch_wikipedia_text_raises_when_not_enough_text() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return wiki_response(f"Страница {calls}", "текст")

    with make_client(handler) as client, pytest.raises(SourceError, match="достаточно текста"):
        fetch_wikipedia_text(client=client, needed_chars=100, max_attempts=3)
    assert calls == 3


def test_fetch_wikipedia_text_raises_when_no_text_at_all() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return wiki_response(f"Пустая {calls}", "  ")

    with make_client(handler) as client, pytest.raises(SourceError, match="не вернула текст"):
        fetch_wikipedia_text(client=client, needed_chars=50, max_attempts=2)
    assert calls == 2


def test_fetch_wikipedia_text_api_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps(
                {"error": {"code": "badrequest", "info": "Некорректный запрос"}}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )

    with make_client(handler) as client, pytest.raises(SourceError, match="Некорректный запрос"):
        fetch_wikipedia_text(client=client, needed_chars=50)


def test_fetch_wikipedia_text_invalid_json_and_http_error() -> None:
    def invalid_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=b"<html>oops</html>", headers={"Content-Type": "text/html"}
        )

    with (
        make_client(invalid_json) as client,
        pytest.raises(SourceError, match="некорректный ответ"),
    ):
        fetch_wikipedia_text(client=client, needed_chars=50)

    def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, content=b"unavailable")

    with make_client(server_error) as client, pytest.raises(SourceError, match="503"):
        fetch_wikipedia_text(client=client, needed_chars=50)


def test_fetch_wikipedia_text_network_errors() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with make_client(timeout) as client, pytest.raises(SourceError, match="таймаут"):
        fetch_wikipedia_text(client=client, needed_chars=50)

    def connect_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with make_client(connect_error) as client, pytest.raises(SourceError, match="подключиться"):
        fetch_wikipedia_text(client=client, needed_chars=50)


def test_fetch_wikipedia_text_rejects_invalid_needed_chars() -> None:
    with httpx.Client() as client:
        with pytest.raises(ValueError):
            fetch_wikipedia_text(client=client, needed_chars=0)
        with pytest.raises(ValueError):
            fetch_wikipedia_text(client=client, needed_chars=10, max_attempts=0)
        with pytest.raises(ValueError):
            fetch_wikipedia_text(client=client, needed_chars=10, total_timeout=0)


def test_source_fetch_errors_are_localized_in_english(tmp_path: Path) -> None:
    def not_found(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, content=b"not found", headers={"Content-Type": "text/plain"})

    with (
        make_client(not_found) as client,
        pytest.raises(SourceError, match="Server returned error 404"),
    ):
        fetch_url_text("https://example.com/missing", client=client, ui_language="en")

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with make_client(timeout) as client, pytest.raises(SourceError, match="timed out after 3 s"):
        fetch_url_text(
            "https://example.com/slow",
            client=client,
            timeout=3,
            ui_language="en",
        )

    missing = tmp_path / "missing.txt"
    with pytest.raises(SourceError, match="File not found"):
        fetch_file_text(str(missing), ui_language="en")

    binary = tmp_path / "binary.dat"
    binary.write_bytes(b"abc\x00def")
    with pytest.raises(SourceError, match="binary data"):
        fetch_file_text(str(binary), ui_language="en")

    def missing_page(request: httpx.Request) -> httpx.Response:
        return wiki_response("Пустая", "  ")

    with (
        make_client(missing_page) as client,
        pytest.raises(SourceError, match="did not return article text"),
    ):
        fetch_wikipedia_text(client=client, needed_chars=50, max_attempts=1, ui_language="en")

    def api_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps({"error": {"code": "badrequest"}}).encode(),
            headers={"Content-Type": "application/json"},
        )

    with (
        make_client(api_error) as client,
        pytest.raises(SourceError, match="Wikipedia returned an error: badrequest"),
    ):
        fetch_wikipedia_text(client=client, needed_chars=50, ui_language="en")
