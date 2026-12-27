# Typspeed

**Typing Speed Tester for the terminal: two panes, online texts, adjustable duration, and CPM metrics.**

[![PyPI version](https://img.shields.io/pypi/v/typing-speed-tester.svg)](https://pypi.org/project/typing-speed-tester/)
[![Python versions](https://img.shields.io/pypi/pyversions/typing-speed-tester.svg)](https://pypi.org/project/typing-speed-tester/)
[![CI](https://github.com/mandalay-rp/typing-speed-tester/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mandalay-rp/typing-speed-tester/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/mandalay-rp/typing-speed-tester/blob/main/LICENSE)

**English** | [Русский](https://github.com/mandalay-rp/typing-speed-tester/blob/main/README.ru.md)

Typspeed is the short name of **Typing Speed Tester**, a terminal typing trainer distributed on PyPI as
[`typing-speed-tester`](https://pypi.org/project/typing-speed-tester/). It shows the text to type and your
input in two separate panes, loads passages from open online sources, lets you choose the duration of every
test, and reports typing speed in **characters per minute (CPM)**.

The interface is currently in Russian. The command-line help is in Russian as well; this README and
[README.ru.md](https://github.com/mandalay-rp/typing-speed-tester/blob/main/README.ru.md) document the
same application in English and Russian.

## Highlights

- **Two-pane typing workspace** — the target text and your actual input live in separate bordered panes.
  Correct characters turn green, mistakes are marked in red, the current position is highlighted, and both
  panes scroll automatically to keep the cursor visible.
- **Flexible test duration** — from 30 seconds to 10 minutes in 30-second steps (1 minute by default).
  Change it with the `−30 с` / `+30 с` buttons, the `←` / `→` keys, or the mouse.
- **Built-in online source** — a random article from Russian Wikipedia, fetched through the MediaWiki API
  and cleaned for typing.
- **Custom URL source** — load plain text or a server-rendered HTML page from any open `http(s)` resource,
  from the URL field in the UI or with `--url`. Readable content is extracted from HTML automatically.
- **Typing metrics** — live Net CPM and accuracy in the header; final Net CPM, Gross CPM, accuracy, elapsed
  time, and character counts in the results window.
- **Standard typing-test behaviour** — the timer starts on the first printable character, `Backspace`
  fixes mistakes, typos are allowed and highlighted, pasting is ignored, and `Esc` ends the test early.
- **Persistent settings** — duration, source mode, and custom URL are stored in a TOML configuration file.
- **Python 3.10+**, managed with `uv`, with a CI matrix for Python 3.10–3.14 and PyPI Trusted Publishing.

## Screenshots

| Ready to type | Test in progress |
| --- | --- |
| ![Typspeed ready screen](https://raw.githubusercontent.com/mandalay-rp/typing-speed-tester/main/docs/demo-ready.svg) | ![Typspeed test in progress](https://raw.githubusercontent.com/mandalay-rp/typing-speed-tester/main/docs/demo-running.svg) |

The screenshots use an excerpt from the Russian Wikipedia article
[«Кошка»](https://ru.wikipedia.org/wiki/Кошка) (CC BY-SA). Colors in your terminal depend on its palette.

## Requirements

- **Python 3.10 or newer.** `uv` can install a suitable interpreter automatically.
- A terminal with Unicode and color support; truecolor is recommended.
- A terminal of at least 60×20 cells is recommended. The two panes are side by side at widths of 100 columns
  and more; on narrower terminals they stack vertically.
- Internet access for the built-in Wikipedia source and custom URLs. There is no offline fallback text.

## Installation

The package and both console scripts require Python 3.10+.

### uv (recommended)

```bash
uv tool install typing-speed-tester
typspeed
```

Run without a permanent installation:

```bash
uvx --from typing-speed-tester typspeed
# The package also exposes a "typing-speed-tester" console script:
uvx typing-speed-tester
```

### pipx

```bash
pipx install typing-speed-tester
typspeed
```

### pip

```bash
pip install typing-speed-tester
typspeed
```

After installation the main command is `typspeed`; `typing-speed-tester` and `python -m typspeed` are
equivalent entry points.

### From source

```bash
git clone https://github.com/mandalay-rp/typing-speed-tester.git
cd typing-speed-tester
uv sync
uv run typspeed
```

## Usage

Start a test with the saved settings (on the first launch: a random Russian Wikipedia article, 1 minute):

```bash
typspeed
```

Common one-run options:

```bash
typspeed --time 90
typspeed --time 300 --url https://www.gutenberg.org/cache/epub/1342/pg1342.txt
typspeed --url https://example.com/article
```

| Option | Description |
| --- | --- |
| `--time СЕК` | Test duration for this run: 30–600 seconds, a multiple of 30 (step 30). |
| `--url URL` | Load the text from this `http://` or `https://` URL for this run. |
| `--version` | Print `Typspeed <version>` and exit. |
| `-h`, `--help` | Show command-line help and exit. |

`--time` and `--url` override the stored configuration for the current run only. They are not written to the
configuration file automatically; see [Configuration](#configuration) for details.

When Typspeed starts, it shows a loading indicator while the text is fetched. Once the text is ready, start
typing: the countdown begins with the first printable character. At the end of the test a results window
appears with final metrics and actions for the next test.

### Interface labels

The UI is in Russian; the English README refers to the labels as follows:

| Russian label | Meaning |
| --- | --- |
| `Текст для набора` | Target text pane |
| `Ваш ввод` | Your input pane |
| `Время` / `Осталось` | Selected duration / time remaining |
| `Точность` | Accuracy |
| `Загрузить` | Load the URL from the input field |
| `Википедия` | Load a new random Wikipedia article |
| `Повторить` | Retry the last failed load or retry the same text in the results window |
| `Новый текст` / `Закрыть` | New text / close the results window |
| `Верных` / `Нажатий` / `Текст` | Correct characters / printable keystrokes / target length in the results summary |

## Controls

### Before the test (ready state)

| Control | Action |
| --- | --- |
| Any printable character | Start the countdown and enter the first character. |
| `←` / `→` | Decrease / increase the duration by 30 seconds (from 30 seconds to 10 minutes). Works while the typing workspace has focus. |
| `−30 с` / `+30 с` buttons | Same as `←` / `→`; the buttons can also be clicked with the mouse. They are skipped by `Tab`. |
| `F5` | Load new text from the current source: a new random Wikipedia article or a fresh download of the current custom URL. |
| `Tab` / `Shift+Tab` | Move focus between the typing workspace, the URL field, and the source buttons. |
| `Ctrl+Q` | Quit Typspeed. |

### URL field

| Control | Action |
| --- | --- |
| Printable characters | Edit the URL. On focus, the existing text is selected so typing replaces it. |
| `Enter` | Validate the URL and load it (same as the `Загрузить` button). |
| `Esc` | Return focus to the typing workspace when a text is ready and nothing is loading. |
| `←` / `→` | Move the text cursor inside the URL; they do not change the duration. |

Clicking the `−30 с` / `+30 с` buttons still changes the duration while the URL field is focused and then moves
focus back to the typing workspace. The `Википедия` button switches the source back to a random Wikipedia
article.

### During the test

| Control | Action |
| --- | --- |
| Printable characters, including `Space` | Enter text. Spaces are significant and must be typed. |
| `Backspace` | Delete the last typed character from the input buffer. |
| `Esc` | Finish the test early and show the results using the actual elapsed time. |
| `Ctrl+R` | Restart the test immediately with the same text and an empty input buffer. |
| `Ctrl+Q` | Quit Typspeed. |

While a test is running, the time and source controls are hidden, pasting from the clipboard is ignored, and
`Tab` does not move focus away from the typing workspace.

### Results window

| Control | Action |
| --- | --- |
| `Enter` | Close the results and load the next text from the current source. |
| `Ctrl+R` | Close the results and retry the same text. |
| `Esc` | Close the results and return to the same text, reset and ready to type. |
| `Новый текст` / `Повторить` / `Закрыть` buttons | Mouse equivalents of `Enter` / `Ctrl+R` / `Esc`. |

## Text sources

### Built-in Wikipedia source

The default source loads a random article from Russian Wikipedia via the MediaWiki API
(`https://ru.wikipedia.org/w/api.php`, namespace 0). Typspeed requests full plain-text extracts, removes
section headings such as `== История ==`, strips Russian stress marks that cannot be typed on a normal
keyboard, and normalizes whitespace. If an article is short, additional random articles are fetched until
enough text is collected (up to 9,000 characters, enough for a 10-minute test at up to 900 CPM).

The title of the first loaded article is shown in the header, for example `Wikipedia RU · «Кошка»`.
Wikipedia texts are distributed under the terms of the Wikimedia Foundation; see
[Wikipedia:Copyrights](https://en.wikipedia.org/wiki/Wikipedia:Copyrights) for attribution and reuse rules.

### Custom URL source

Enter an `http://` or `https://` URL in the URL field and press `Enter` or click `Загрузить`, or pass
`--url URL` on the command line. Typspeed downloads the resource with a 10-second timeout, follows redirects,
and applies a 2 MB size limit. Supported response types:

- `text/html` and `application/xhtml+xml` — readable prose is extracted. Scripts, styles, navigation,
  headers, footers, sidebars, forms, buttons, tables, figures, and reference lists are removed; the largest
  meaningful block among `article`, `main`, `[role="main"]`, `.mw-parser-output`, and `#content` is preferred,
  with the page body as a fallback.
- `text/*` (for example `text/plain` or `text/markdown`) — used as plain text with whitespace normalization.
- A response without a `Content-Type` header — treated as HTML when it starts like an HTML document,
  otherwise as plain text.

Character encoding is taken from the HTTP header, a `<meta charset>` / `http-equiv` declaration, or a BOM;
UTF-8 with replacement is used as the last resort. Typspeed rejects JSON, PDF, images, binary data, empty
responses, and pages from which no readable text can be extracted. Sites that render their content only with
JavaScript, require login, or sit behind a paywall are not supported.

If loading a new source fails while an earlier text is already loaded, the old text stays available for
typing and an error banner with a `Повторить` button appears. On the first load, a full error panel is shown
with the URL field, the `Повторить` button, and the `Википедия` button. There is no offline bundled text.

### How the target passage is selected

All source text is normalized to Unicode NFC, whitespace runs (including line breaks and non-breaking spaces)
become single spaces, and invisible/control characters are removed. For a test of `duration_seconds`, Typspeed
reserves text for a very fast typist at **900 CPM** (15 characters per second):

| Duration | Reserved target length |
| --- | --- |
| 30 s | 450 characters |
| 60 s | 900 characters |
| 90 s | 1,350 characters |
| 300 s | 4,500 characters |
| 600 s | 9,000 characters |

The target is cut at the nearest word boundary within that budget. Changing the duration re-slices the
already loaded text without another network request. If a custom text is shorter than the selected duration
(and therefore shorter than the reserve), the test finishes when the text is exhausted, and the actual
elapsed time is used for all metrics. The built-in Wikipedia source accumulates enough text for a full
10-minute test.

### Reloading and switching sources

- `F5` (ready state) and `Enter` / `Новый текст` (results window) reload the **current** source: a new random
  Wikipedia article or the current URL again. The URL field contents that were not submitted are not used.
- `Википедия` always loads a random Wikipedia article and switches the saved source mode to `wikipedia`.
- `Загрузить` / `Enter` in the URL field loads the typed URL and switches the saved source mode to `url`.
- `Повторить` in an error banner/panel retries the last failed action. In URL mode it uses the current URL
  field contents, so you can fix a typo and press `Повторить` instead of `Загрузить`.

## Metrics

All metrics are calculated relative to the target text of the current test.

| Metric | Formula | Meaning |
| --- | --- | --- |
| **Net CPM** | `correct_final / (elapsed_seconds / 60)` | Correct characters remaining in the final input buffer per minute. This is the primary speed metric. |
| **Gross CPM** | `typed_total / (elapsed_seconds / 60)` | All printable keystrokes made during the test per minute, including mistakes that were later erased with `Backspace`. |
| **Accuracy** | `correct_keystrokes / typed_total × 100%` | Share of printable keystrokes that matched the expected target character at the moment they were typed. |

Definitions:

- **Positional comparison.** Character `i` of your input is compared with character `i` of the target.
  Replacing one character with a wrong one marks only that position as incorrect. A missing or extra
  character shifts all following positions, so they are counted as incorrect until the error is removed with
  `Backspace` (which deletes only from the end of the input).
- **`typed_total`** counts every printable character entered, including characters later deleted.
- **`correct_final`** is the number of positions `i` where the final input still equals the target.
- **`correct_keystrokes`** is the number of printable keystrokes that were correct at the moment of typing.
  Fixing a mistake with `Backspace` does not erase it from accuracy, and `Backspace` itself is not counted as
  a keystroke.
- **`elapsed_seconds`** is the full selected duration when the countdown reaches zero, or the actual elapsed
  time when the text is completed or `Esc` is pressed early. A timeout finishes exactly at the deadline; a
  character pressed after the deadline is ignored and not counted.
- If the measured elapsed time is zero (for example, an extremely short text typed instantly), Net CPM and
  Gross CPM are reported as `0.0`. With no keystrokes, accuracy is `100.0%`.

Example: in a 60-second test you make 240 printable keystrokes, five of which are wrong at the moment of
typing and remain uncorrected. Net CPM is `235.0`, Gross CPM is `240.0`, and accuracy is `97.9%`. If you
instead erase a wrong character and retype it correctly, the final buffer may be fully correct, but
`typed_total` and accuracy still remember the erased keystroke; Gross CPM and accuracy stay lower than a
clean run.

The header shows the countdown, rounded live Net CPM, and accuracy. The results window shows Net CPM,
Gross CPM, accuracy, and elapsed time as `M:SS.s`, followed by a summary line with correct characters out of
the final input length, printable keystrokes, and target length.

## Configuration

Settings are stored as TOML using the platform's user configuration directory
(`platformdirs.user_config_dir("typspeed", appauthor=False)`):

| Platform | Path |
| --- | --- |
| Linux | `~/.config/typspeed/config.toml` (or `$XDG_CONFIG_HOME/typspeed/config.toml`) |
| macOS | `~/Library/Application Support/typspeed/config.toml` |
| Windows | `%LOCALAPPDATA%\typspeed\config.toml` |

Set the `TYPSPEED_CONFIG_DIR` environment variable to use another directory:

```bash
TYPSPEED_CONFIG_DIR="$PWD/.typspeed-config" typspeed
```

Example configuration file:

```toml
duration_seconds = 90
source_mode = "wikipedia"
custom_url = "https://example.com/article"
```

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `duration_seconds` | integer | `60` | Test duration from 30 to 600 seconds, a multiple of 30. |
| `source_mode` | string | `"wikipedia"` | Source used at startup: `"wikipedia"` or `"url"`. |
| `custom_url` | string | `""` | Last successfully loaded custom URL. It is kept when switching back to Wikipedia. |

When settings are written:

- **Duration changes** made with `←` / `→` or the `±30 с` buttons are saved immediately, including when they
  happen on the initial error screen.
- **Source changes** are saved after a successful load: `Википедия` stores `source_mode = "wikipedia"`;
  loading a URL through the URL field, `Загрузить`, `Enter`, or an edited retry stores
  `source_mode = "url"` and the loaded URL in `custom_url`.
- Reloading the current source (`F5`, `Новый текст`), retrying the same text, and failed loads do not change
  the saved settings.
- `--time` and `--url` apply to the current run only and do not modify the file by themselves. If you later
  change only the duration in the UI, only `duration_seconds` is saved; a CLI URL override is not written.
  Explicitly loading a URL or switching to Wikipedia in the UI saves that source.
- Invalid or unreadable configuration values fall back to defaults field by field. If writing the file fails,
  Typspeed continues to work and shows a warning notification instead of crashing.

## Limitations and troubleshooting

- **No network / source unavailable.** Loading errors are shown in Russian with an explanation (timeout,
  connection failure, HTTP status, unsupported content type, 2 MB limit, empty page, or no readable text).
  Fix the URL and press `Загрузить` or `Повторить`. Previous text is preserved when reloading fails.
- **JavaScript-only sites, logins, paywalls, JSON, PDFs, and binaries** are not supported. Use a direct link to
  plain text (for example a raw file on GitHub or Project Gutenberg) or to a server-rendered HTML page.
- **Wikipedia text** is always in Russian; for other languages or your own passages use a custom URL whose
  content is plain text or server-rendered HTML.
- **Keyboard layout.** Typspeed compares characters literally, including letter case and punctuation. Switch
  your keyboard layout to match the target text; there is no automatic layout translation.
- **Pasting is disabled** while typing so that tests measure typing rather than clipboard operations.
- **Narrow terminals.** Below 100 columns the panes stack vertically. A terminal of at least 60×20 cells is
  recommended for readable panes, complete controls, and the results window.
- **Interface language.** UI labels and error messages are in Russian. Source code, package metadata, CLI
  flags, and release tooling are in English.

## Development

Development uses [uv](https://docs.astral.sh/uv/) for Python installation, dependency management, locking,
running commands, building, and publishing. The project targets Python 3.10+; `.python-version` pins Python
3.10 for local development and `uv` can install it automatically.

```bash
git clone https://github.com/mandalay-rp/typing-speed-tester.git
cd typing-speed-tester

uv sync                       # creates .venv and installs runtime + dev dependencies
uv run typspeed               # run the application from the checkout
uv run pytest                 # run the test suite
uv run ruff check .           # lint
uv run ruff format --check .  # check formatting (use "uv run ruff format ." to apply)
```

Test against another interpreter, for example Python 3.14:

```bash
uv run --python 3.14 pytest
```

Runtime dependencies are declared in `pyproject.toml`: `textual`, `httpx`, `beautifulsoup4`, `platformdirs`,
`tomli-w`, and `tomli` on Python 3.10. Development dependencies live in the `dev` dependency group:
`pytest`, `pytest-asyncio`, and `ruff`. `uv.lock` is committed for reproducible environments.

### Project layout

```text
pyproject.toml                 package metadata, dependencies, build backend, tool config
uv.lock                        locked dependency graph
.python-version                local development Python pin (3.10)
README.md / README.ru.md       English and Russian documentation
CHANGELOG.md                   release history
LICENSE                        MIT license
docs/                          SVG screenshots used in the READMEs
.github/workflows/ci.yml       tests on Python 3.10–3.14, lint, build, smoke tests
.github/workflows/publish.yml  tag-triggered PyPI Trusted Publishing
src/typspeed/
  __init__.py                  package version
  __main__.py                  python -m typspeed entry point
  cli.py                       argument parsing, --time/--url overrides, main()
  app.py                       Textual application, phases, worker-latched loading, timer
  widgets.py                   typing panes, line rendering, header, result modal
  typing.py                    pure typing session, metrics, formatting
  texts.py                     Wikipedia/URL loading, HTML extraction, normalization, slicing
  config.py                    TOML configuration load/save and sanitization
  typspeed.tcss                Textual CSS
tests/
  test_typing.py               session state machine and metric formulas
  test_texts.py                URLs, HTML extraction, encoding, Wikipedia, errors (httpx.MockTransport)
  test_widgets.py              wrapping and per-character pane rendering
  test_config.py               config round-trip, sanitization, env override, failures
  test_cli.py                  argument validation, overrides, main() lifecycle
  test_app.py                  headless Textual Pilot scenarios
  smoke_test.py                installed wheel/sdist smoke test
```

### Testing and building

The tests do not access the real network: HTTP responses are mocked with `httpx.MockTransport`, and all
timer scenarios use an injected clock. UI tests run headless with `App.run_test()` and `Pilot`.

```bash
uv build --no-sources
uv run --isolated --no-project --with dist/*.whl tests/smoke_test.py
uv run --isolated --no-project --with dist/*.tar.gz tests/smoke_test.py
```

`uv build --no-sources` produces a pure-Python wheel and a source distribution in `dist/`. The smoke test
checks package metadata, the packaged CSS resource, `--version`, and `--help`.

## Publishing to PyPI

The project is prepared for **PyPI Trusted Publishing** through GitHub Actions OIDC. No API token or
repository secret is required. The release workflow is `.github/workflows/publish.yml`; it runs on version tags
such as `v0.1.0`:

1. The `build` job checks that the tag matches the version in `pyproject.toml`, installs dependencies with
   `uv sync --locked`, runs Ruff and `pytest`, builds the distributions with `uv build --no-sources`, runs the
   smoke tests against both the wheel and the sdist, and uploads `dist/` as an artifact.
2. The `publish` job runs in the GitHub environment `pypi`, downloads the artifact, generates PEP 740
   attestations, and publishes with `uv publish` using a short-lived Trusted Publishing token.

### One-time PyPI setup

Before the first tagged release, add a **pending trusted publisher** on PyPI at
<https://pypi.org/manage/account/publishing/> (or in the project's publishing settings after the project
exists):

| Field | Value |
| --- | --- |
| PyPI Project Name | `typing-speed-tester` |
| Owner | `mandalay-rp` |
| Repository name | `typing-speed-tester` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

In the GitHub repository open **Settings → Environments**, create an environment named `pypi`, and
optionally add required reviewers or a deployment branch/tag policy for extra release protection.

### Release checklist

1. Update `CHANGELOG.md` and bump the version (for example with `uv version --bump patch` or
   `uv version 0.1.0`). Commit the version change and updated `uv.lock`. For the very first release the version
   is already `0.1.0`: skip the bump and create the `v0.1.0` tag directly.
2. Create and push a version tag from `main`:

   ```bash
   uv version --bump patch
   git add pyproject.toml uv.lock CHANGELOG.md
   git commit -m "Release v0.1.1"
   git tag -a v0.1.1 -m "v0.1.1"
   git push origin main --follow-tags
   ```

   The example assumes the next patch version; use the actual version from `uv version`. Annotated or
   lightweight tags both work. The tag must match the `pyproject.toml` version exactly; otherwise the build job
   fails before anything is published. Supported tag forms are `vX.Y.Z`, `vX.Y.ZrcN`, and `vX.Y.ZaN` / `vX.Y.ZbN`.
3. Watch the workflow under
   [Actions](https://github.com/mandalay-rp/typing-speed-tester/actions/workflows/publish.yml) and verify the
   new release on <https://pypi.org/project/typing-speed-tester/>.
4. Optionally verify a fresh install: `uv tool install --force typing-speed-tester`, then `typspeed --version`.

Manual fallback using a PyPI API token (do not commit the token):

```bash
uv build --no-sources
UV_PUBLISH_TOKEN="pypi-..." uv publish
```

The PyPI long description is taken from `README.md` (English). `README.ru.md` is linked from it and rendered
on GitHub.

## License

Typspeed is released under the [MIT License](https://github.com/mandalay-rp/typing-speed-tester/blob/main/LICENSE).
Copyright (c) 2026 Alex Jurow.

## Acknowledgements

- [Textual](https://textual.textualize.io/) and [Rich](https://github.com/Textualize/rich) — terminal UI.
- [HTTPX](https://www.python-httpx.org/) and [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) —
  HTTP client and HTML extraction.
- [platformdirs](https://github.com/platformdirs/platformdirs), [tomli](https://github.com/hukkin/tomli), and
  [tomli-w](https://github.com/hukkin/tomli-w) — configuration storage.
- [uv](https://docs.astral.sh/uv/), [Ruff](https://docs.astral.sh/ruff/), and [pytest](https://pytest.org/) —
  development tooling.
- Russian Wikipedia and the Wikimedia community for the default typing texts. Article texts are available
  under CC BY-SA; see [Wikipedia:Copyrights](https://en.wikipedia.org/wiki/Wikipedia:Copyrights).

Project repository: <https://github.com/mandalay-rp/typing-speed-tester> · Issues and suggestions:
<https://github.com/mandalay-rp/typing-speed-tester/issues>
