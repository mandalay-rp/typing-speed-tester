"""Fetching, cleaning, and slicing typing text from online sources."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from . import __version__
from .typing import validate_duration

USER_AGENT = f"Typspeed/{__version__} (+https://github.com/mandalay-rp/typing-speed-tester)"
WIKIPEDIA_API_URL = "https://ru.wikipedia.org/w/api.php"
WIKIPEDIA_API_PARAMS: dict[str, str] = {
    "action": "query",
    "generator": "random",
    "grnnamespace": "0",
    "grnlimit": "1",
    "prop": "extracts|info",
    "inprop": "url",
    "explaintext": "1",
    "format": "json",
    "formatversion": "2",
}

# The target is sized for a very fast typist (900 CPM) so a test never runs
# out of text because of the reserve. Custom texts may still be shorter.
CHARS_PER_MINUTE_RESERVE = 900
MAX_TARGET_CHARS = 9000
POOL_MAX_CHARS = 20000
MAX_URL_BYTES = 2_000_000
REQUEST_TIMEOUT_SECONDS = 10.0
WIKIPEDIA_MAX_ATTEMPTS = 10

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

_REMOVE_SELECTORS = (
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


def validate_url(url: str) -> str:
    """Validate and normalize a custom source URL."""
    candidate = (url or "").strip()
    if not candidate:
        raise SourceError("Введите URL источника.")
    if any(char.isspace() for char in candidate):
        raise SourceError("URL не должен содержать пробелы.")
    try:
        parsed = urlparse(candidate)
    except ValueError as exc:
        raise SourceError("Некорректный URL.") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise SourceError("URL должен начинаться с http:// или https:// и содержать домен.")
    return candidate


def normalize_text(raw: str) -> str:
    """Normalize text for typing: NFC, single spaces, no control/invisible characters."""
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
        characters.append(char)
    text = re.sub(r" +", " ", "".join(characters)).strip()
    return unicodedata.normalize("NFC", text)


def clean_wikipedia_extract(raw: str) -> str:
    """Prepare a Wikipedia plain-text extract for typing.

    Section headings (``== History ==``) are removed, and stress marks used in
    Russian lead paragraphs are stripped because they cannot be typed on a
    normal keyboard.
    """
    without_headings = _WIKI_HEADING_RE.sub(" ", raw)
    without_stress = without_headings.replace("\u0301", "").replace("\u0300", "")
    return normalize_text(without_stress)


def extract_text_from_html(html: str) -> str:
    """Extract readable prose from a server-rendered HTML page."""
    if not html or not html.strip():
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for selector in _REMOVE_SELECTORS:
        for node in soup.select(selector):
            if not getattr(node, "decomposed", False):
                node.decompose()

    best_text = ""
    for selector in _CONTENT_SELECTORS:
        for node in soup.select(selector):
            candidate = normalize_text(node.get_text(" ", strip=True))
            if len(candidate) > len(best_text):
                best_text = candidate

    if len(best_text) < 80:
        root = soup.body if soup.body is not None else soup
        body_text = normalize_text(root.get_text(" ", strip=True))
        if len(body_text) > len(best_text):
            best_text = body_text
    return best_text


def required_chars(duration_seconds: int) -> int:
    """How many characters are reserved for a test of the given duration."""
    duration = validate_duration(duration_seconds)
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


def select_target(text: str, duration_seconds: int) -> str:
    """Select the target passage for a test duration from a cleaned text pool."""
    cleaned = normalize_text(text)
    return truncate_at_word(cleaned, required_chars(duration_seconds))


def _decode_body(data: bytes, header_charset: str | None) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:4096]:
        raise SourceError("URL вернул двоичные данные, а не текст.")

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


def _friendly_http_error(exc: httpx.HTTPError, timeout: float) -> SourceError:
    if isinstance(exc, httpx.TimeoutException):
        return SourceError(f"Не удалось загрузить текст: истёк таймаут ({timeout:g} с).")
    if isinstance(exc, httpx.TooManyRedirects):
        return SourceError("Слишком много перенаправлений при загрузке URL.")
    return SourceError("Не удалось подключиться к источнику. Проверьте интернет-соединение и URL.")


def _make_client(timeout: float) -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout),
        headers={"User-Agent": USER_AGENT},
    )


def fetch_url_text(
    url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    max_bytes: int = MAX_URL_BYTES,
) -> TextDocument:
    """Download a custom source URL and return cleaned plain text.

    The function is synchronous so it can be executed in a worker thread by the
    UI. Pass an ``httpx.Client`` (for example with a ``MockTransport``) for tests
    or custom networking configuration.
    """
    validated_url = validate_url(url)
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
                raise SourceError(f"Сервер вернул ошибку {response.status_code}.")
            content_type = response.headers.get("content-type", "")
            media_type = content_type.split(";", 1)[0].strip().lower()
            is_html_type = media_type in _HTML_MEDIA_TYPES
            is_plain_type = media_type.startswith("text/") and not is_html_type
            is_missing_type = media_type == ""
            if not (is_html_type or is_plain_type or is_missing_type):
                raise SourceError("URL должен возвращать текст или HTML-страницу.")

            content_length = response.headers.get("content-length", "")
            if content_length.isdigit() and int(content_length) > max_bytes:
                raise SourceError("Страница слишком большая (лимит 2 МБ).")

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise SourceError("Страница слишком большая (лимит 2 МБ).")
                chunks.append(chunk)

            final_url = str(response.url)
            header_charset = response.charset_encoding
            data = b"".join(chunks)
    except SourceError:
        raise
    except httpx.HTTPError as exc:
        raise _friendly_http_error(exc, timeout) from exc
    finally:
        if owns_client:
            active_client.close()

    decoded = _decode_body(data, header_charset)
    if is_html_type or (is_missing_type and _HTML_START_RE.match(decoded[:1024])):
        text = extract_text_from_html(decoded)
        if not text:
            raise SourceError("Не удалось извлечь текст со страницы.")
    else:
        text = normalize_text(decoded)
        if not text:
            raise SourceError("Источник вернул пустой текст.")
    text = truncate_at_word(text, POOL_MAX_CHARS)
    parsed = urlparse(final_url)
    title = parsed.hostname or parsed.netloc or urlparse(validated_url).netloc
    return TextDocument(text=text, title=title, source_url=final_url)


def _parse_wikipedia_pages(payload: object) -> list[dict[str, object]]:
    if not isinstance(payload, dict):
        raise SourceError("Википедия вернула некорректный ответ.")
    error = payload.get("error")
    if isinstance(error, dict):
        info = str(error.get("info") or error.get("code") or "неизвестная ошибка")
        raise SourceError(f"Википедия вернула ошибку: {info}.")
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
    api_url: str = WIKIPEDIA_API_URL,
    needed_chars: int = MAX_TARGET_CHARS,
    max_attempts: int = WIKIPEDIA_MAX_ATTEMPTS,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> TextDocument:
    """Fetch random Russian Wikipedia articles until enough plain text is collected."""
    if needed_chars < 1:
        raise ValueError("needed_chars must be positive")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    owns_client = client is None
    active_client = client if client is not None else _make_client(timeout)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    parts: list[str] = []
    seen_titles: set[str] = set()
    total = 0
    first_title = ""
    first_url: str | None = None
    try:
        for _ in range(max_attempts):
            try:
                response = active_client.get(
                    api_url, params=WIKIPEDIA_API_PARAMS, headers=headers, timeout=timeout
                )
            except httpx.HTTPError as exc:
                raise _friendly_http_error(exc, timeout) from exc
            if response.status_code >= 400:
                raise SourceError(f"Википедия вернула ошибку {response.status_code}.")
            try:
                payload = response.json()
            except ValueError as exc:
                raise SourceError("Википедия вернула некорректный ответ.") from exc

            for page in _parse_wikipedia_pages(payload):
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
                break
            if total >= needed_chars:
                break
    finally:
        if owns_client:
            active_client.close()

    if not parts or not first_title:
        raise SourceError("Википедия не вернула текст статьи. Попробуйте ещё раз.")
    if total < needed_chars:
        raise SourceError("Не удалось получить достаточно текста из Википедии. Попробуйте ещё раз.")
    combined = truncate_at_word(" ".join(parts), needed_chars)
    return TextDocument(text=combined, title=first_title, source_url=first_url)
