"""Fetching, reading, cleaning, and slicing typing text from text sources."""

from __future__ import annotations

import math
import os
import re
import stat
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import httpx
from anyascii import anyascii
from bs4 import BeautifulSoup

from . import __version__
from .localization import translate
from .typing import validate_duration

USER_AGENT = f"Typspeed/{__version__} (+https://github.com/mandalay-rp/typing-speed-tester)"
DEFAULT_LANGUAGE = "en"
WIKIPEDIA_API_URL_TEMPLATE = "https://{language}.wikipedia.org/w/api.php"
WIKIPEDIA_API_URL = WIKIPEDIA_API_URL_TEMPLATE.format(language=DEFAULT_LANGUAGE)
WIKIPEDIA_PAGE_LIMIT = 5
WIKIPEDIA_API_PARAMS: dict[str, str] = {
    "action": "query",
    "generator": "random",
    "grnnamespace": "0",
    "grnlimit": str(WIKIPEDIA_PAGE_LIMIT),
    "prop": "extracts|info",
    "inprop": "url",
    "explaintext": "1",
    "exlimit": "max",
    "format": "json",
    "formatversion": "2",
}

# The target is sized for a very fast typist (900 CPM) so a test never runs
# out of text because of the reserve. Custom texts may still be shorter.
CHARS_PER_MINUTE_RESERVE = 900
MAX_TARGET_CHARS = 9000
POOL_MAX_CHARS = 20000
MAX_URL_BYTES = 2_000_000
MAX_FILE_BYTES = 2_000_000
REQUEST_TIMEOUT_SECONDS = 10.0
WIKIPEDIA_MAX_ATTEMPTS = 10
WIKIPEDIA_TOTAL_TIMEOUT_SECONDS = 30.0

_HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_META_CHARSET_RE = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([a-zA-Z0-9._-]+)""",
    re.IGNORECASE,
)
_META_CONTENT_CHARSET_RE = re.compile(
    rb"""<meta[^>]+content\s*=\s*["'][^"']*charset\s*=\s*([a-zA-Z0-9._-]+)""",
    re.IGNORECASE,
)
_HTML_START_RE = re.compile(
    r"^\s*(?:<!doctype\s+html|<html\b|<head\b|<body\b|<article\b|<main\b|<div\b|<p\b)",
    re.IGNORECASE,
)
_WIKI_HEADING_RE = re.compile(r"(?m)^[ \t]*={1,6}[^=\n]+={1,6}[ \t]*$")
_LANGUAGE_CODE_RE = re.compile(r"^[a-z]{2,12}(?:-[a-z0-9]{2,12})*$")

# Characters that are awkward or impossible to type on a regular keyboard are
# replaced with simple ASCII/Cyrillic equivalents before text is shown.
_CHAR_REPLACEMENTS: dict[str, str] = {
    # Cyrillic yo is commonly typed as ye.
    "ё": "е",
    "Ё": "Е",
    # Double quotation marks and primes.
    "«": '"',
    "»": '"',
    "“": '"',
    "”": '"',
    "„": '"',
    "‟": '"',
    "″": '"',
    "‶": '"',
    # Single quotation marks, apostrophes, and primes.
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "′": "'",
    "‵": "'",
    # Hyphens, dashes, and minus signs become a plain short hyphen.
    "‐": "-",
    "‑": "-",
    "‒": "-",
    "–": "-",
    "—": "-",
    "―": "-",
    "−": "-",
    "﹘": "-",
    "﹣": "-",
    "－": "-",
    # Typographic ellipsis and bullets.
    "…": "...",
    "•": "-",
    "‣": "-",
    "◦": "-",
    "▪": "-",
    "▫": "-",
    "∙": "-",
    "·": "-",
    # Common fractions and operators.
    "½": "1/2",
    "⅓": "1/3",
    "⅔": "2/3",
    "¼": "1/4",
    "¾": "3/4",
    "⅛": "1/8",
    "×": "x",
    "÷": "/",
    "±": "+/-",
    "≤": "<=",
    "≥": ">=",
    "≠": "!=",
    "≈": "~",
    "⁄": "/",
    "∕": "/",
    "→": "->",
    "←": "<-",
    "↔": "<->",
    "⇒": "=>",
    "⇐": "<=",
    # Superscript and subscript digits/signs.
    "⁰": "0",
    "¹": "1",
    "²": "2",
    "³": "3",
    "⁴": "4",
    "⁵": "5",
    "⁶": "6",
    "⁷": "7",
    "⁸": "8",
    "⁹": "9",
    "⁺": "+",
    "⁻": "-",
    "⁼": "=",
    "⁽": "(",
    "⁾": ")",
    "₀": "0",
    "₁": "1",
    "₂": "2",
    "₃": "3",
    "₄": "4",
    "₅": "5",
    "₆": "6",
    "₇": "7",
    "₈": "8",
    "₉": "9",
    "₊": "+",
    "₋": "-",
    "₌": "=",
    "₍": "(",
    "₎": ")",
    # Typographic ligatures.
    "ﬀ": "ff",
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
    "ﬅ": "st",
    "ﬆ": "st",
    # Latin letters without a plain ASCII decomposition.
    "æ": "ae",
    "Æ": "AE",
    "œ": "oe",
    "Œ": "OE",
    "ß": "ss",
    "ẞ": "SS",
    "ø": "o",
    "Ø": "O",
    "ł": "l",
    "Ł": "L",
    "đ": "d",
    "Đ": "D",
    "ð": "d",
    "Ð": "D",
    "þ": "th",
    "Þ": "Th",
    "ı": "i",
    "İ": "I",
}

_REMOVE_TAGS = (
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "canvas",
    "iframe",
    "form",
    "button",
    "input",
    "select",
    "textarea",
    "nav",
    "header",
    "footer",
    "aside",
    "dialog",
    "menu",
    "table",
    "figure",
)
_REMOVE_SELECTORS = (
    "[hidden]",
    '[aria-hidden="true"]',
    '[role="navigation"]',
    '[role="banner"]',
    '[role="contentinfo"]',
    '[role="complementary"]',
    '[role="search"]',
    ".advertisement",
    ".ads",
    ".cookie-banner",
    ".breadcrumbs",
    ".mw-editsection",
    "sup.reference",
    ".navbox",
    ".vertical-navbox",
    ".mw-references-wrap",
    ".references",
    "ol.references",
    ".reflist",
    ".infobox",
    ".catlinks",
    "#toc",
)
_CONTENT_SELECTORS = (
    "article",
    "main",
    '[role="main"]',
    ".mw-parser-output",
    "#content",
)


class SourceError(Exception):
    """A source loading failure with a message suitable for the UI."""


@dataclass(frozen=True)
class TextDocument:
    """A cleaned text pool ready to be sliced into test targets."""

    text: str
    title: str
    source_url: str | None = None


def validate_language(language: str, *, ui_language: object = "auto") -> str:
    """Validate and normalize a Wikipedia language code (for example ``en`` or ``ru``)."""
    if not isinstance(language, str):
        raise ValueError(translate(ui_language, "texts.language.not_string"))
    code = language.strip().lower()
    if not code:
        raise ValueError(translate(ui_language, "texts.language.empty"))
    if not _LANGUAGE_CODE_RE.fullmatch(code):
        raise ValueError(translate(ui_language, "texts.language.invalid"))
    return code


def wikipedia_api_url(language: str = DEFAULT_LANGUAGE, *, ui_language: object = "auto") -> str:
    """Return the MediaWiki API URL for the given language edition of Wikipedia."""
    return WIKIPEDIA_API_URL_TEMPLATE.format(
        language=validate_language(language, ui_language=ui_language)
    )


def validate_url(url: str, *, ui_language: object = "auto") -> str:
    """Validate and normalize a custom source URL."""
    if not isinstance(url, str):
        raise SourceError(translate(ui_language, "error.url_required"))
    candidate = url.strip()
    if not candidate:
        raise SourceError(translate(ui_language, "error.url_required"))
    if any(char.isspace() for char in candidate):
        raise SourceError(translate(ui_language, "texts.url.spaces"))
    try:
        parsed = urlparse(candidate)
    except ValueError as exc:
        raise SourceError(translate(ui_language, "texts.url.invalid")) from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise SourceError(translate(ui_language, "texts.url.scheme_domain"))
    return candidate


def validate_file_path(path: str, *, ui_language: object = "auto") -> str:
    """Validate a local source path and return an absolute, normalized path."""
    if not isinstance(path, str):
        raise SourceError(translate(ui_language, "error.file_required"))
    candidate = path.strip()
    if not candidate:
        raise SourceError(translate(ui_language, "error.file_required"))
    if "\x00" in candidate:
        raise SourceError(translate(ui_language, "texts.file_path.invalid_char"))
    try:
        return os.path.abspath(os.path.expanduser(candidate))
    except (OSError, RuntimeError, ValueError) as exc:
        raise SourceError(translate(ui_language, "texts.file_path.invalid")) from exc


def validate_local_file(path: str, *, ui_language: object = "auto") -> str:
    """Validate a local path and make sure it points to an existing file."""
    candidate = validate_file_path(path, ui_language=ui_language)
    file_path = Path(candidate)
    try:
        info = file_path.stat()
    except FileNotFoundError as exc:
        raise SourceError(translate(ui_language, "texts.file.not_found", path=candidate)) from exc
    except OSError as exc:
        raise SourceError(
            translate(
                ui_language,
                "texts.file.open_failed",
                error=exc.strerror or exc,
            )
        ) from exc
    if not stat.S_ISREG(info.st_mode):
        raise SourceError(translate(ui_language, "texts.file.not_a_file"))
    return candidate


def _ascii_letter_decomposition(char: str) -> str | None:
    """Return plain ASCII letters for a compatibility/decomposable Latin letter."""
    decomposed = unicodedata.normalize("NFKD", char)
    stripped = "".join(
        part
        for part in decomposed
        if not unicodedata.combining(part) and not unicodedata.category(part).startswith("M")
    )
    if stripped and stripped.isascii() and stripped.isalpha():
        return stripped
    return None


def _is_basic_cyrillic(char: str) -> bool:
    """Return whether a character belongs to the modern Russian Cyrillic alphabet."""
    code = ord(char)
    return 0x0410 <= code <= 0x044F or code in {0x0401, 0x0451}


def _transliterate_character(char: str) -> str:
    """Romanize one character with AnyAscii, dropping emoji and placeholders."""
    transliterated = anyascii(char).strip().replace("?", "")
    if not transliterated or ":" in transliterated:
        # AnyAscii encodes emoji/pictographs as ``:shortcode:`` tokens.
        return ""
    if not transliterated.isascii() or not transliterated.isprintable():
        return ""
    return transliterated


@lru_cache(maxsize=4096)
def _simplify_character(char: str) -> str:
    replacement = _CHAR_REPLACEMENTS.get(char)
    if replacement is not None:
        return replacement
    if char.isascii():
        return char
    category = unicodedata.category(char)
    if category.startswith("M"):
        return ""
    if category.startswith("L"):
        if _is_basic_cyrillic(char):
            return char
        decomposed = _ascii_letter_decomposition(char)
        if decomposed is not None:
            return decomposed
        return _transliterate_character(char)
    # Other non-ASCII characters (symbols, emoji, non-ASCII digits, exotic
    # punctuation) are romanized when AnyAscii can produce a typeable ASCII
    # equivalent, and removed otherwise.
    return _transliterate_character(char)


def normalize_text(raw: str) -> str:
    """Normalize text for typing.

    The text is normalized to NFC, whitespace is collapsed, control and
    invisible characters are removed, and hard-to-type characters are replaced
    with simple keyboard equivalents (``ё`` -> ``е``, curly quotes -> straight
    quotes, long dashes -> ``-``, ellipsis -> ``...``, Latin accents removed).
    Only plain Latin and modern Russian Cyrillic letters are kept directly;
    other letters and typeable symbols are transliterated to ASCII and emoji
    or untransliterable characters are deleted.
    """
    if not raw:
        return ""
    normalized = unicodedata.normalize("NFC", raw)
    characters: list[str] = []
    for char in normalized:
        if char.isspace():
            characters.append(" ")
            continue
        if unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"}:
            continue
        characters.append(_simplify_character(char))
    text = re.sub(r" +", " ", "".join(characters)).strip()
    return unicodedata.normalize("NFC", text)


def clean_wikipedia_extract(raw: str) -> str:
    """Prepare a Wikipedia plain-text extract for typing.

    Section headings (``== History ==``) are removed, and stress marks used in
    Russian lead paragraphs are stripped. Hard-to-type characters are then
    simplified by :func:`normalize_text`.
    """
    without_headings = _WIKI_HEADING_RE.sub(" ", raw)
    without_stress = without_headings.replace("\u0301", "").replace("\u0300", "")
    return normalize_text(without_stress)


def extract_text_from_html(html: str) -> str:
    """Extract readable prose from a server-rendered HTML page."""
    if not html or not html.strip():
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.find_all(_REMOVE_TAGS):
        if not getattr(node, "decomposed", False):
            node.decompose()
    for node in soup.select(", ".join(_REMOVE_SELECTORS)):
        if not getattr(node, "decomposed", False):
            node.decompose()

    best_raw = ""
    for node in soup.select(", ".join(_CONTENT_SELECTORS)):
        candidate = node.get_text(" ", strip=True)
        if len(candidate) > len(best_raw):
            best_raw = candidate

    best_text = normalize_text(best_raw)
    if len(best_text) < 80:
        root = soup.body if soup.body is not None else soup
        body_text = normalize_text(root.get_text(" ", strip=True))
        if len(body_text) > len(best_text):
            best_text = body_text
    return best_text


def required_chars(duration_seconds: int, *, ui_language: object = "auto") -> int:
    """How many characters are reserved for a test of the given duration."""
    duration = validate_duration(duration_seconds, ui_language=ui_language)
    return math.ceil(duration / 60.0 * CHARS_PER_MINUTE_RESERVE)


def truncate_at_word(text: str, limit: int) -> str:
    """Truncate text to at most ``limit`` characters, preferring a word boundary."""
    if limit <= 0 or not text:
        return ""
    if len(text) <= limit:
        return text
    window = text[:limit]
    if text[limit] == " ":
        # The slice ends exactly at a word boundary.
        return window.rstrip() or window
    cut = window.rfind(" ")
    result = window[:cut].rstrip() if cut >= max(1, limit // 2) else window.rstrip()
    if not result:
        result = text[:limit].strip()
    return result


def select_target_from_normalized(
    cleaned: str,
    duration_seconds: int,
    *,
    offset: int = 0,
    ui_language: object = "auto",
) -> str:
    """Select a target passage from normalized text starting at a character offset."""
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise ValueError(translate(ui_language, "texts.offset.not_int"))
    if offset < 0:
        raise ValueError(translate(ui_language, "texts.offset.negative"))
    if offset >= len(cleaned):
        return ""
    return truncate_at_word(
        cleaned[offset:],
        required_chars(duration_seconds, ui_language=ui_language),
    )


def select_target(
    text: str,
    duration_seconds: int,
    *,
    offset: int = 0,
    ui_language: object = "auto",
) -> str:
    """Select the target passage for a test duration from a cleaned text pool.

    ``offset`` continues through the same normalized pool from the given
    character position.
    """
    cleaned = normalize_text(text)
    return select_target_from_normalized(
        cleaned,
        duration_seconds,
        offset=offset,
        ui_language=ui_language,
    )


def _decode_body(
    data: bytes,
    header_charset: str | None,
    *,
    binary_key: str,
    ui_language: object = "auto",
) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:4096]:
        raise SourceError(translate(ui_language, binary_key))

    encoding = header_charset
    if not encoding:
        head = data[:4096]
        match = _META_CHARSET_RE.search(head) or _META_CONTENT_CHARSET_RE.search(head)
        if match:
            encoding = match.group(1).decode("ascii", errors="ignore")
    encoding = encoding or "utf-8"
    try:
        return data.decode(encoding, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _friendly_http_error(
    exc: httpx.HTTPError,
    timeout: float,
    *,
    ui_language: object = "auto",
) -> SourceError:
    if isinstance(exc, httpx.TimeoutException):
        return SourceError(translate(ui_language, "texts.http.timeout", timeout=timeout))
    if isinstance(exc, httpx.TooManyRedirects):
        return SourceError(translate(ui_language, "texts.http.redirects"))
    return SourceError(translate(ui_language, "texts.http.connection"))


def _make_client(timeout: float) -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout),
        headers={"User-Agent": USER_AGENT},
    )


def _format_byte_limit(max_bytes: int, *, ui_language: object = "auto") -> str:
    """Format a byte limit with localized units for error messages."""
    if max_bytes >= 1_000_000:
        amount = f"{max_bytes / 1_000_000:g}"
        unit = translate(ui_language, "units.mb")
    elif max_bytes >= 1_000:
        amount = f"{max_bytes / 1_000:g}"
        unit = translate(ui_language, "units.kb")
    else:
        amount = str(max_bytes)
        unit = translate(ui_language, "units.bytes")
    return f"{amount} {unit}"


def _too_large_error(
    key: str,
    max_bytes: int,
    *,
    ui_language: object = "auto",
) -> SourceError:
    return SourceError(
        translate(
            ui_language,
            key,
            limit=_format_byte_limit(max_bytes, ui_language=ui_language),
        )
    )


def fetch_url_text(
    url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    max_bytes: int = MAX_URL_BYTES,
    ui_language: object = "auto",
) -> TextDocument:
    """Download a custom source URL and return cleaned plain text.

    The function is synchronous so it can be executed in a worker thread by the
    UI. Pass an ``httpx.Client`` (for example with a ``MockTransport``) for tests
    or custom networking configuration.
    """
    validated_url = validate_url(url, ui_language=ui_language)
    owns_client = client is None
    active_client = client if client is not None else _make_client(timeout)
    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html, application/xhtml+xml, text/plain;q=0.9, */*;q=0.1",
    }
    try:
        with active_client.stream(
            "GET", validated_url, headers=request_headers, timeout=timeout
        ) as response:
            if response.status_code >= 400:
                raise SourceError(
                    translate(
                        ui_language,
                        "texts.url.http_error",
                        status=response.status_code,
                    )
                )
            content_type = response.headers.get("content-type", "")
            media_type = content_type.split(";", 1)[0].strip().lower()
            is_html_type = media_type in _HTML_MEDIA_TYPES
            is_plain_type = media_type.startswith("text/") and not is_html_type
            is_missing_type = media_type == ""
            if not (is_html_type or is_plain_type or is_missing_type):
                raise SourceError(translate(ui_language, "texts.url.unsupported_content"))

            content_length = response.headers.get("content-length", "")
            if content_length.isdigit() and int(content_length) > max_bytes:
                raise _too_large_error("texts.url.too_large", max_bytes, ui_language=ui_language)

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise _too_large_error(
                        "texts.url.too_large",
                        max_bytes,
                        ui_language=ui_language,
                    )
                chunks.append(chunk)

            final_url = str(response.url)
            header_charset = response.charset_encoding
            data = b"".join(chunks)
    except SourceError:
        raise
    except httpx.HTTPError as exc:
        raise _friendly_http_error(exc, timeout, ui_language=ui_language) from exc
    finally:
        if owns_client:
            active_client.close()

    decoded = _decode_body(
        data,
        header_charset,
        binary_key="texts.url.binary",
        ui_language=ui_language,
    )
    if is_html_type or (is_missing_type and _HTML_START_RE.match(decoded[:1024])):
        text = extract_text_from_html(decoded)
        if not text:
            raise SourceError(translate(ui_language, "texts.url.extract_failed"))
    else:
        text = normalize_text(decoded)
        if not text:
            raise SourceError(translate(ui_language, "texts.url.empty_text"))
    text = truncate_at_word(text, POOL_MAX_CHARS)
    parsed = urlparse(final_url)
    title = parsed.hostname or parsed.netloc or urlparse(validated_url).netloc
    return TextDocument(text=text, title=title, source_url=final_url)


def fetch_file_text(
    path: str,
    *,
    max_bytes: int = MAX_FILE_BYTES,
    ui_language: object = "auto",
) -> TextDocument:
    """Read a local plain-text file and return cleaned text for typing."""
    validated = validate_file_path(path, ui_language=ui_language)
    file_path = Path(validated)
    try:
        info = file_path.stat()
    except FileNotFoundError as exc:
        raise SourceError(translate(ui_language, "texts.file.not_found", path=validated)) from exc
    except OSError as exc:
        raise SourceError(
            translate(
                ui_language,
                "texts.file.open_failed",
                error=exc.strerror or exc,
            )
        ) from exc
    if not stat.S_ISREG(info.st_mode):
        raise SourceError(translate(ui_language, "texts.file.not_a_file"))
    if info.st_size > max_bytes:
        raise _too_large_error("texts.file.too_large", max_bytes, ui_language=ui_language)
    try:
        with file_path.open("rb") as handle:
            data = handle.read(max_bytes + 1)
    except OSError as exc:
        raise SourceError(
            translate(
                ui_language,
                "texts.file.read_failed",
                error=exc.strerror or exc,
            )
        ) from exc
    if len(data) > max_bytes:
        raise _too_large_error("texts.file.too_large", max_bytes, ui_language=ui_language)

    decoded = _decode_body(
        data,
        None,
        binary_key="texts.file.binary",
        ui_language=ui_language,
    )
    text = normalize_text(decoded)
    if not text:
        raise SourceError(translate(ui_language, "texts.file.empty_text"))
    return TextDocument(
        text=truncate_at_word(text, POOL_MAX_CHARS),
        title=file_path.name,
        source_url=None,
    )


def _parse_wikipedia_pages(
    payload: object,
    *,
    ui_language: object = "auto",
) -> list[dict[str, object]]:
    if not isinstance(payload, dict):
        raise SourceError(translate(ui_language, "texts.wikipedia.invalid_response"))
    error = payload.get("error")
    if isinstance(error, dict):
        info = str(
            error.get("info")
            or error.get("code")
            or translate(ui_language, "texts.wikipedia.unknown_error")
        )
        raise SourceError(translate(ui_language, "texts.wikipedia.api_error", info=info))
    query = payload.get("query")
    if not isinstance(query, dict):
        return []
    pages = query.get("pages")
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not isinstance(pages, list):
        return []
    return [page for page in pages if isinstance(page, dict)]


def fetch_wikipedia_text(
    *,
    client: httpx.Client | None = None,
    language: str = DEFAULT_LANGUAGE,
    api_url: str | None = None,
    needed_chars: int = MAX_TARGET_CHARS,
    max_attempts: int = WIKIPEDIA_MAX_ATTEMPTS,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    total_timeout: float = WIKIPEDIA_TOTAL_TIMEOUT_SECONDS,
    monotonic: Callable[[], float] = time.monotonic,
    ui_language: object = "auto",
) -> TextDocument:
    """Fetch random Wikipedia articles until enough plain text is collected.

    Articles are loaded from the Wikipedia edition selected by ``language``
    (English by default). Pass ``api_url`` to override the endpoint entirely.
    """
    if needed_chars < 1:
        raise ValueError("needed_chars must be positive")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if total_timeout <= 0:
        raise ValueError("total_timeout must be positive")
    endpoint = (
        api_url if api_url is not None else wikipedia_api_url(language, ui_language=ui_language)
    )
    owns_client = client is None
    active_client = client if client is not None else _make_client(timeout)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    parts: list[str] = []
    seen_titles: set[str] = set()
    total = 0
    first_title = ""
    first_url: str | None = None
    deadline = monotonic() + total_timeout
    try:
        for _ in range(max_attempts):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise SourceError(
                    translate(
                        ui_language,
                        "texts.wikipedia.timeout",
                        timeout=total_timeout,
                    )
                )
            request_timeout = min(timeout, remaining)
            try:
                response = active_client.get(
                    endpoint,
                    params=WIKIPEDIA_API_PARAMS,
                    headers=headers,
                    timeout=request_timeout,
                )
            except httpx.HTTPError as exc:
                raise _friendly_http_error(
                    exc,
                    request_timeout,
                    ui_language=ui_language,
                ) from exc
            if response.status_code >= 400:
                raise SourceError(
                    translate(
                        ui_language,
                        "texts.wikipedia.http_error",
                        status=response.status_code,
                    )
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise SourceError(
                    translate(ui_language, "texts.wikipedia.invalid_response")
                ) from exc

            for page in _parse_wikipedia_pages(payload, ui_language=ui_language):
                title = str(page.get("title") or "").strip()
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                extract = clean_wikipedia_extract(str(page.get("extract") or ""))
                if not extract:
                    continue
                parts.append(extract)
                total += len(extract)
                if not first_title:
                    first_title = title
                    raw_url = page.get("fullurl")
                    first_url = str(raw_url) if raw_url else None
                if total >= needed_chars:
                    break
            if total >= needed_chars:
                break
    finally:
        if owns_client:
            active_client.close()

    if not parts or not first_title:
        raise SourceError(translate(ui_language, "texts.wikipedia.no_article"))
    if total < needed_chars:
        raise SourceError(translate(ui_language, "texts.wikipedia.not_enough"))
    combined = truncate_at_word(" ".join(parts), needed_chars)
    return TextDocument(text=combined, title=first_title, source_url=first_url)
