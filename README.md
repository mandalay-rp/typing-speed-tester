# Typspeed

**Typing Speed Tester for the terminal: target text pane, online and local texts, adjustable duration, and CPM metrics.**

[![PyPI version](https://img.shields.io/pypi/v/typing-speed-tester.svg)](https://pypi.org/project/typing-speed-tester/)
[![Python versions](https://img.shields.io/pypi/pyversions/typing-speed-tester.svg)](https://pypi.org/project/typing-speed-tester/)
[![CI](https://github.com/mandalay-rp/typing-speed-tester/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mandalay-rp/typing-speed-tester/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/mandalay-rp/typing-speed-tester/blob/main/LICENSE)
![Downloads (month)](https://img.shields.io/pypi/dm/typing-speed-tester?label=Downloads)


**English** | [Русский](https://github.com/mandalay-rp/typing-speed-tester/blob/main/README.ru.md)

Typspeed is the short name of **Typing Speed Tester**, a terminal typing trainer distributed on PyPI as
[`typing-speed-tester`](https://pypi.org/project/typing-speed-tester/). It shows the text to type in one
bordered pane, loads passages from open online sources or local text files, lets you choose the duration
of every test, and reports typing speed in **characters per minute (CPM)**.

The interface, dialogs, error messages, and command-line help are localized into Russian and English.
They default to the system locale — Russian for users whose primary system language is Russian, English
for everyone else — and can be overridden with the `ui_language` configuration key (`"auto"`, `"ru"`, or
`"en"`). The terminal UI works out of the box; an optional desktop GUI built with PySide6/Qt Widgets is
available through the `gui` extra (`typspeed-gui`) and shares the same typing engine, sources, statistics,
and configuration files. This README and
[README.ru.md](https://github.com/mandalay-rp/typing-speed-tester/blob/main/README.ru.md) document the
same application in English and Russian.

![Animated preview of Typspeed: typing in the English interface and the results window](https://raw.githubusercontent.com/mandalay-rp/typing-speed-tester/main/docs/demo.gif)

## Highlights

- **Focused typing workspace** — the target text is shown in one bordered pane. Correct characters turn
  green, mistakes are marked in red, the current position is highlighted, and the pane scrolls automatically
  to keep the cursor visible.
- **Short CLI aliases** — every option has a short form: `-t` for `--time`, `-l` for `--lang`, `-u` for
  `--url`, `-f` for `--file`, and `-v` for `--version`.
- **Flexible test duration** — from 30 seconds to 10 minutes with 30-second controls in the UI (1 minute
  by default). Change it with the `−30 s` / `+30 s` buttons (`−30 с` / `+30 с` in Russian), the `←` / `→`
  keys, or the mouse. On the command line `--time` accepts whole minutes from 1 to 10, with no 30-second step.
- **Built-in online source** — a random Wikipedia article in the selected language (English by default),
  fetched through the MediaWiki API and cleaned for typing.
- **Language selection** — `--lang` / `--language` (or the `language` configuration key) chooses the
  Wikipedia edition, for example `en` or `ru`.
- **Custom URL source** — load plain text or a server-rendered HTML page from any open `http(s)` resource,
  from the URL field in the UI or with `--url`. Readable content is extracted from HTML automatically.
- **Local file source** — load any plain-text file from the file path field in the UI or with `--file` / `-f`.
  Paths may be absolute, relative, or start with `~`; UTF-8 (with or without BOM) and UTF-16 with BOM are
  supported.
- **Typeable text** — hard-to-type characters are replaced with simple keyboard equivalents before typing:
  `ё` → `е`, curly and angle quotes → straight `"` / `'`, long dashes → `-`, `…` → `...`, Latin accents
  and ligatures are simplified, extended Latin and Cyrillic letters and other alphabets are transliterated
  to ASCII or deleted when no transliteration exists, and emoji are removed.
- **Typing metrics** — live Net CPM, accuracy, and target progress in the header; final Net CPM, Gross CPM,
  accuracy, elapsed time, character counts, and progress in the results window.
- **Standard typing-test behaviour** — the timer starts on the first printable character, `Backspace`
  fixes mistakes, typos are allowed and highlighted, pasting is ignored, and `Esc` ends the test early.
- **Continue from where you stopped** — the results window defaults to `Продолжить` (`Continue`), which
  starts the next run at the last typed position in the document instead of the beginning and wraps to the
  start after the end of the text.
- **Statistics and progress** — a locally stored history of completed tests (`F2`) with summary metrics, a
  Net CPM progress chart, change versus previous and first tests, and recent results. Nothing is uploaded.
- **Localized interface** — all visible UI text, dialogs, error messages, time units, and CLI help/errors
  support Russian and English. Russian is selected when the primary system language is Russian and English
  otherwise; the `ui_language` configuration key can force `"ru"` or `"en"` instead of `"auto"`.
- **Persistent settings** — duration, source mode, custom URL, local file path, Wikipedia language, and
  interface language are stored in a TOML configuration file; test statistics are stored separately in
  `stats.toml`.
- **Optional desktop GUI** — install the `gui` extra and run `typspeed-gui` for a native PySide6 window with
  the same typing, sources, results, statistics, and configuration. It adds a file chooser (`Browse…`),
  cancellable loading from a button, a settings dialog with live interface-language preview, and desktop /
  application-menu shortcut creation (`--install-shortcut` or the settings dialog).
- **Python 3.10+**, managed with `uv`, with a CI matrix for Python 3.10–3.14.

## Screenshots

| Ready to type | Test in progress |
| --- | --- |
| ![Typspeed ready screen](https://raw.githubusercontent.com/mandalay-rp/typing-speed-tester/main/docs/demo-ready.svg) | ![Typspeed test in progress](https://raw.githubusercontent.com/mandalay-rp/typing-speed-tester/main/docs/demo-running.svg) |

The screenshots show the Russian interface and use an excerpt from the Russian Wikipedia article
[«Кошка»](https://ru.wikipedia.org/wiki/Кошка) (CC BY-SA), loaded with `-l ru`. Colors in your terminal
depend on its palette.

## Requirements

- **Python 3.10 or newer.** `uv` can install a suitable interpreter automatically.
- A terminal with Unicode and color support; truecolor is recommended.
- A terminal of at least 60×20 cells is recommended for comfortable reading of the target text, controls,
  and results window.
- Internet access for the built-in Wikipedia source and custom URLs. Local files work offline. There is no
  offline fallback text.
- For the optional desktop GUI, a graphical session and the `gui` extra (`PySide6-Essentials`). On minimal
  Linux systems Qt also needs the usual desktop libraries, for example `libegl1`, `libxkbcommon0`,
  `libfontconfig1`, `libdbus-1-3`, and `libgl1`.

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

### Desktop GUI (optional)

The desktop GUI is an optional extra that pulls in `PySide6-Essentials`. Install it with the `gui` extra:

```bash
uv tool install "typing-speed-tester[gui]"
typspeed-gui

# or with pipx:
pipx install "typing-speed-tester[gui]"
typspeed-gui

# or with pip:
pip install "typing-speed-tester[gui]"
typspeed-gui
```

Run it without a permanent installation:

```bash
uvx --from "typing-speed-tester[gui]" typspeed-gui
```

To launch the GUI from a desktop or application-menu shortcut instead of a terminal, create one once:

```bash
typspeed-gui --install-shortcut
```

On Linux this adds a `.desktop` entry to the applications menu and, when a desktop directory exists, a
launcher on the desktop together with an SVG icon; on macOS it creates `~/Applications/Typspeed.app`; on
Windows it creates `Typspeed.lnk` on the desktop, using `pythonw.exe` when available so no console window
appears. The same shortcut can be created or removed from the settings dialog (`Ctrl+,`) with the
**Create shortcut** / **Remove shortcut** buttons, and `typspeed-gui --remove-shortcut` removes it from the
command line. The shortcut launches the GUI with the Python environment that created it, so install the
`gui` extra into the environment that will run the GUI. `--install-shortcut` and `--remove-shortcut` exit
without opening the GUI; without PySide6 they print the localized installation hint and exit with status 2.

`typspeed-gui` accepts the same one-run options as `typspeed` (`-t`/`--time`, `-l`/`--lang`/`--language`,
`-u`/`--url`, `-f`/`--file`, `-v`/`--version`, `-h`/`--help`), and `python -m typspeed.gui` is equivalent to
`typspeed-gui`. `--version` and `--help` work even when the `gui` extra is not installed. Running
`typspeed-gui` without PySide6 prints a localized installation hint and exits with status 2 instead of a
traceback. The terminal interface is part of the base install and does not need Qt.

#### Ready-made packages

Ready-to-run desktop GUI packages are attached to the [GitHub Releases](https://github.com/mandalay-rp/typing-speed-tester/releases):

| Platform | Artifact | Notes |
| --- | --- | --- |
| Windows x64 | `Typspeed-<version>-windows-x64-setup.exe` | Installer: installs per-user (by default to `%LOCALAPPDATA%\Programs\Typspeed`), creates Start menu and optional desktop shortcuts, and includes an uninstaller. No administrator rights are required. |
| Windows x64 | `Typspeed-<version>-windows-x64-portable.zip` | Portable build: extract the archive and run `Typspeed.exe`. No installation or administrator rights are required. |
| macOS arm64 | `Typspeed-<version>-macos-arm64.dmg` | Disk image with `Typspeed.app` and an `Applications` shortcut; drag the app to Applications. |
| Linux x86_64 | `Typspeed-<version>-linux-x86_64.AppImage` | Portable executable: make it executable and run it. |
| Linux amd64 | `Typspeed-<version>-linux-amd64.deb` | Debian/Ubuntu package that installs `/opt/typspeed/Typspeed`, `/usr/bin/typspeed-gui`, the menu entry, and icons. |

These packages bundle only the desktop GUI, not the terminal `typspeed` command. They are unsigned: there is
no Windows Authenticode certificate and no Apple Developer ID or notarization, so Windows SmartScreen and
macOS Gatekeeper may warn about an unknown publisher. Use **Open** from the context menu on macOS or
**More info → Run anyway** on Windows to start them. The Linux builds target Ubuntu 22.04 or newer (glibc
2.35+). Shortcut creation and removal from the settings dialog also work in the packaged builds.

### From source

```bash
git clone https://github.com/mandalay-rp/typing-speed-tester.git
cd typing-speed-tester
uv sync
uv run typspeed
```

To work on or run the desktop GUI from the checkout, install the extra:

```bash
uv sync --extra gui
uv run --extra gui typspeed-gui
```

## Usage

Start a test with the saved settings (on the first launch: a random English Wikipedia article, 1 minute):

```bash
typspeed
```

Common one-run options:

```bash
typspeed -t 2
typspeed -t 5 -l ru
typspeed -l ru -u https://example.com/article
typspeed -t 10 -u https://www.gutenberg.org/cache/epub/1342/pg1342.txt
typspeed -f ~/texts/article.txt
typspeed -t 2 -f ./sample.txt
```

| Option | Description |
| --- | --- |
| `-t MIN`, `--time MIN` | Test duration for this run in whole minutes: from 1 to 10, with no 30-second step. |
| `-l CODE`, `--lang CODE`, `--language CODE` | Wikipedia language code for the typed text, for example `en` or `ru` (English by default). |
| `-u URL`, `--url URL` | Load the text from this `http://` or `https://` URL for this run. |
| `-f PATH`, `--file PATH` | Load the text from this local file for this run. Paths are validated and resolved before startup. |
| `-v`, `--version` | Print `Typspeed <version>` and exit. |
| `-h`, `--help` | Show command-line help and exit. |

CLI help and validation errors follow the active interface language; the Russian help displays `МИН`,
`КОД`, and `ПУТЬ` as metavariables. `--time`, `--lang`, `--url`, and `--file` override the stored
configuration for the current run only. They are not written to the configuration file automatically; see
[Configuration](#configuration) for details. `--url` and `--file` are mutually exclusive.

When Typspeed starts, it shows a loading indicator while the text is fetched. `Esc` cancels the active load;
if an earlier text was already loaded, it stays available. Once the text is ready, start typing: the
countdown begins with the first printable character. At the end of the test a results window appears with
final metrics and actions for the next test.

### Interface language and labels

All visible interface text and dialogs are translated at runtime. The language is resolved once at
startup from the `ui_language` configuration key: `"auto"` (the default) detects the system language
using the `LC_ALL`, `LC_MESSAGES`, `LANGUAGE`, and `LANG` environment variables and the Python locale
falling back to English; Russian is selected for a Russian primary locale and English for all others.
`"ru"` and `"en"` force the corresponding language regardless of the system locale. The same language is
used for the interactive interface and for command-line help and error messages. The separate `language`
configuration key still controls the Wikipedia edition only.

The labels used in the English interface and their Russian equivalents are:

| English label | Russian label | Meaning |
| --- | --- | --- |
| `Text to type` | `Текст для набора` | Target text pane |
| `Time` / `Time left` | `Время` / `Осталось` | Selected duration / time remaining / total practice time in statistics |
| `Accuracy` / `Progress` | `Точность` / `Прогресс` | Accuracy / current target progress percentage |
| `Net CPM` / `Gross CPM` | `Чистые символы/мин` / `Все нажатия/мин` | Correct characters per minute / all printable keystrokes per minute |
| `Load` / `Open` | `Загрузить` / `Открыть` | Load the URL field / load the local file path field |
| `Wikipedia` | `Википедия` | Load a new random Wikipedia article |
| `Retry` | `Повторить` | Retry the last failed load |
| `Continue` / `New text` | `Продолжить` / `Новый текст` | Continue the same text from the last typed position / load the next text |
| `Close` / `Statistics` | `Закрыть` / `Статистика` | Close a results or statistics window / open statistics from results |
| `Statistics and progress` | `Статистика и прогресс` | Statistics window title |
| `Tests` / `Average Net CPM` / `Best Net CPM` / `Average accuracy` | `Тестов` / `Средняя чистая скорость` / `Лучшая чистая скорость` / `Средняя точность` | Statistics summary cards |
| `Change` / `Net CPM progress` | `Динамика` / `Динамика чистой скорости` | Net CPM change versus the previous test / progress chart heading |
| `Recent results` | `Последние результаты` | Recent results table heading |
| `Correct` / `Keystrokes` / `Text` / `Progress` | `Верных` / `Нажатий` / `Текст` / `Прогресс` | Values in the results summary line |

The results, loading, and error screens, validation messages, source labels, statistics time units,
history columns, and configuration/statistics write warnings are localized as well. Where the rest of
this README shows Russian UI labels in backticks, the English label is given in parentheses after it.

## Controls

### Before the test (ready state)

| Control | Action |
| --- | --- |
| Any printable character | Start the countdown and enter the first character. |
| `←` / `→` | Decrease / increase the duration by 30 seconds (from 30 seconds to 10 minutes). Works while the typing workspace has focus. |
| `−30 s` / `+30 s` buttons | Same as `←` / `→`; the buttons can also be clicked with the mouse. They are skipped by `Tab`. The Russian UI labels them `−30 с` / `+30 с`. |
| `F2` | Open the `Статистика и прогресс` (`Statistics and progress`) window with saved results, summary metrics, and progress. |
| `F5` | Load new text from the current source: a new random Wikipedia article, a fresh download of the current custom URL, or the current local file read again. |
| `Tab` / `Shift+Tab` | Move focus between the typing workspace, the URL field, the local file field, and the source buttons. |
| `Ctrl+Q` | Quit Typspeed. |

### URL and file fields

| Control | Action |
| --- | --- |
| Printable characters | Edit the URL or local file path. On focus, the existing text is selected so typing replaces it. |
| `Enter` | Validate the URL or local file and load it (same as `Загрузить` (`Load`) for the URL field and `Открыть` (`Open`) for the file field). |
| `Esc` | Cancel the active load, or return focus to the typing workspace when a text is ready and nothing is loading. |
| `←` / `→` | Move the text cursor inside the active field; they do not change the duration. |

Clicking the `−30 s` / `+30 s` buttons still changes the duration while the URL or file field is focused and
then moves focus back to the typing workspace. The `Википедия` (`Wikipedia`) button switches the source back
to a random Wikipedia article.

### During the test

| Control | Action |
| --- | --- |
| Printable characters, including `Space` | Enter text. Spaces are significant and must be typed. |
| `Backspace` | Delete the last typed character from the input buffer. |
| `Esc` | Finish the test early and show the results using the actual elapsed time. |
| `Ctrl+R` | Restart the current target passage immediately from its beginning with an empty input buffer. |
| `Ctrl+Q` | Quit Typspeed. |

While a test is running, the time and source controls are hidden, pasting from the clipboard is ignored,
`F2` is disabled, and `Tab` does not move focus away from the typing workspace.

### Results window

| Control | Action |
| --- | --- |
| `Enter` | Close the results and continue the same text from the last typed position (default action). |
| `Ctrl+R` | Same as `Enter`: continue the same text from the last typed position. |
| `F5` | Close the results and load the next text from the current source. |
| `F2` | Open the `Статистика и прогресс` (`Statistics and progress`) window; closing it returns to the results window. |
| `Esc` | Close the results and continue the same text from the last typed position, ready to type. |
| `Продолжить` (`Continue`, primary button) / `Новый текст` (`New text`) / `Статистика` (`Statistics`) / `Закрыть` (`Close`) buttons | Mouse equivalents of `Enter` / `F5` / `F2` / `Esc`; `Ctrl+R` also continues. |

The last typed position is the length of the final input buffer after any `Backspace` edits. Mistakes still
count as typed characters because the cursor passed them. Each continuation starts a new target passage at
that position in the normalized source text using the current duration's reserve. When the end of the loaded
text is reached, continuation wraps back to its beginning. `Продолжить` (`Continue`) is the default primary
action in the results window, while `Новый текст` (`New text`) reloads the current source. Changing the
duration keeps the current continuation position; reloading or switching the source (`F5`, `Новый текст`
(`New text`), `Загрузить` (`Load`), `Открыть` (`Open`), or `Википедия` (`Wikipedia`)) starts the newly
loaded text from the beginning.

### Statistics and progress

Every completed test — whether the timer expired, the text was typed to the end, or `Esc` finished it early —
is added once to the local history. `Ctrl+R` restarts during a running test and failed loads are not recorded.
Press `F2` in the ready or error state, or in the results window, to open the `Статистика и прогресс`
(`Statistics and progress`) window (`F2` is unavailable while a test is running or text is loading). The
window shows:

- **Summary cards** — the number of completed tests, total practice time, average and best Net CPM, average
  accuracy, and the Net CPM change compared with the previous test (`Динамика` / `Change`).
- **Net CPM progress chart** — the last eight tests as filled bars scaled to the best recent result, with the
  test number, date and time, Net CPM, accuracy, and elapsed time.
- **Trend line** — the Net CPM change compared with the previous test and with the first stored test.
- **Recent results table** — the last ten tests, newest first, with date and time, Net CPM, accuracy, and
  the source label (Wikipedia, URL, or local file name, truncated to fit the window).

Use the mouse wheel, `↑` / `↓`, `PageUp` / `PageDown`, or `Home` / `End` to scroll the window. `Esc`, `F2`,
or the `Закрыть` (`Close`) button closes it.

Statistics are stored locally in `stats.toml` next to `config.toml` (the same configuration directory and
`TYPSPEED_CONFIG_DIR` override described in [Configuration](#configuration)), keeping the newest 500 tests.
The file is written atomically after each finished test and is never uploaded anywhere. If it cannot be
written, Typspeed shows a warning and keeps working; the new result remains available in the current
session. Malformed entries in the file are skipped on load.

## Desktop GUI

`typspeed-gui` opens a native window built with PySide6 (Qt Widgets) in a dark theme. The GUI is an optional
front end over the same engine as the terminal application: it reads and writes the same `config.toml` and
`stats.toml`, honours `TYPSPEED_CONFIG_DIR`, uses the same text sources, slicing, metrics, timer, early
finish, restart, continuation, and statistics rules, and follows the same interface language. One-run
`--time`, `--lang`, `--url`, and `--file` overrides work the same way as in `typspeed`.

The window has a header with the source label and live **Time** / **Time left**, **Net CPM**, **Accuracy**,
and **Progress** values; a typing area with word wrapping, colored highlighting (correct characters green,
mistakes red, a wrong character over a target space on a red background, and the current position shown as a
block cursor) and automatic vertical scrolling; a controls panel with the `−30 s` / `+30 s` buttons, URL and
file fields, and source buttons; and a footer with the shortcut hint and the `Settings` button. Notifications
such as configuration or statistics write warnings appear as a temporary message in the footer.

Text sources, URL/file validation, error messages, retry behavior, source labels, and the results and
statistics windows match the terminal application. The GUI adds:

- **Loading with a Cancel button.** On the first load, a loading page with progress indicator and `Cancel`
  button is shown (`Esc` also cancels). When reloading while an earlier text is already loaded, a notice bar
  with `Cancel` appears above the controls and the old text is kept; cancelling restores it for typing.
  A failed initial load shows a full error page with `Retry`; a failed reload shows an error notice bar with
  `Retry` and keeps the old text.
- **`Browse…`** next to the local file field. It opens the system file dialog with a text-file filter, fills
  the file field with the chosen path, and does not load the file until `Open` or `Enter` is pressed.
- **Settings dialog** (`Ctrl+,` or the `Settings` button, available in the ready and error states while not
  loading). It edits the interface language (`Auto (system language)`, `Russian`, or `English`) and the
  Wikipedia language code. Changing the interface language previews it immediately in the dialog and main
  window; `Save` validates the Wikipedia code, applies the language, and writes both settings to
  `config.toml`. `Cancel`, `Esc`, or closing the dialog restores the previous language without saving. An
  invalid Wikipedia language code shows an inline validation error and does not close the dialog. The
  Wikipedia language applies the next time text is loaded from Wikipedia. The dialog also has
  **Create shortcut** / **Remove shortcut** buttons that create or remove a desktop/application-menu
  launcher for the current Python environment and show the created paths or any error inline. The TUI still
  reads `ui_language` at startup.
- **Results and statistics dialogs** with the same metrics, summary cards, Net CPM progress chart (drawn
  directly with `QPainter`), trend line, and recent-results table as the TUI. The statistics dialog shows a
  localized empty state when no tests have been completed yet.

### GUI controls

| Control | Action |
| --- | --- |
| Any printable character | Start the countdown and enter the character. |
| `Backspace` | Delete the last typed character from the input buffer. |
| `Esc` | Cancel the active load; during a test, finish it early and show results; in the ready state with a text field focused, return focus to the typing area; close a dialog. |
| `Ctrl+R` | Restart the current target passage during a running test. |
| `F5` | Load new text from the current source in the ready state and from the results dialog. |
| `F2` | Open statistics in the ready or error state and from the results dialog (unavailable while running or loading). |
| `←` / `→` or `−30 s` / `+30 s` | Decrease / increase the duration by 30 seconds (from 30 seconds to 10 minutes). Arrow keys are disabled while a URL or file field has focus; the buttons still work and return focus to typing. |
| `Tab` / `Shift+Tab` | Move focus between the typing area and the URL/file fields (and the `Retry` button when shown). During a test, focus stays in the typing area. |
| `Ctrl+,` | Open the settings dialog. |
| `Ctrl+Q` | Quit Typspeed (application-wide shortcut). |
| In the results dialog: `Enter` / `Ctrl+R`, `F5`, `F2`, `Esc` | Continue the same text, load a new text, open statistics, or close the dialog and continue the text from the last typed position. |
| In the statistics dialog: `Esc`, `F2`, or `Close` | Close the dialog. |

Pasting is ignored in the GUI as well; the typing view accepts only single printable characters (after NFC
normalization) and `Backspace`. While a load is in progress, text fields, source buttons, duration controls,
and typing input are disabled.

## Text sources

### Built-in Wikipedia source

The default source loads a random article from Wikipedia in the selected language via the MediaWiki API
(`https://<lang>.wikipedia.org/w/api.php`, namespace 0). English (`en`) is used by default; choose another
edition with `--lang ru`, `typspeed --lang de`, or the `language` configuration key. Typspeed requests full
plain-text extracts, removes section headings such as `== History ==` or `== История ==`, strips stress marks
that cannot be typed on a normal keyboard, and normalizes whitespace and hard-to-type characters. Each API
request asks for up to five random articles, and all returned pages are used if needed. Typspeed collects
enough text for the selected duration plus a 1-minute continuation reserve (capped at 9,000 characters),
with a 30-second total loading deadline that can also be cancelled with `Esc`.

The title of the first loaded article is shown in the header together with the edition code, for example
`Wikipedia EN · "Cat"` in the English UI or `Wikipedia EN · «Cat»` in the Russian UI; with `--lang ru`, the
labels become `Wikipedia RU · "Кошка"` or `Wikipedia RU · «Кошка»` respectively. Wikipedia texts are
distributed under the terms of the Wikimedia Foundation; see
[Wikipedia:Copyrights](https://en.wikipedia.org/wiki/Wikipedia:Copyrights) for attribution and reuse rules.

### Custom URL source

Enter an `http://` or `https://` URL in the URL field and press `Enter` or click `Загрузить` (`Load`), or pass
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
typing and an error banner with a `Повторить` (`Retry`) button appears. On the first load, a full error panel
is shown with the controls, the `Повторить` (`Retry`) button, and the `Википедия` (`Wikipedia`) button. There
is no offline bundled text.

### Local file source

Enter an absolute or relative path, or a path starting with `~`, in the local file field and press `Enter` or
click `Открыть` (`Open`), or pass `--file PATH` / `-f PATH` on the command line. The path is resolved to an
absolute path (`~` expands to the home directory). The file must be a regular, readable plain-text file no
larger than 2 MB; missing files, directories, binary data, and empty files are rejected with a localized error
message. The header shows the source as `File · <file name>` in English or `Файл · <file name>` in Russian,
for example `File · article.txt` or `Файл · article.txt`.

Local files are read directly from disk without network access. UTF-8 (with or without BOM) and UTF-16 with
BOM are supported; other encodings are decoded as UTF-8 with replacement, so save files as UTF-8 or UTF-16 for
best results. Text is normalized and simplified with the same rules as other sources, and long files are
trimmed to 20,000 characters at a word boundary (enough for a full 10-minute test at high speed). The file is
read again on every reload, so changes saved to the file are picked up by `F5` and `Новый текст` (`New text`).

If reading or validating a local file fails while an earlier text is already loaded, the old text stays
available for typing and an error banner with `Повторить` (`Retry`) appears. On the first load, a full error
panel is shown and the file field is focused so the path can be corrected.

### How the target passage is selected

All source text is normalized to Unicode NFC, whitespace runs (including line breaks and non-breaking spaces)
become single spaces, and invisible/control characters are removed. Hard-to-type characters are replaced with
simple keyboard equivalents before the text is shown:

- Russian `ё` / `Ё` become `е` / `Е`.
- Angle and typographic double quotes (`«»`, `“”`, `„‟`, `″`) become straight `"`; curly single quotes and
  apostrophes (`‘’‚‛′`) become `'`.
- Long dashes and minus signs (`—`, `–`, `−`, `‒`, `―`, etc.) become a short hyphen `-`.
- `…` becomes `...`, common fractions become `1/2`-style sequences, superscript/subscript digits become
  regular digits, and ligatures such as `ﬁ` become `fi`.
- Latin diacritics are stripped (`café` → `cafe`, `naïve` → `naive`), compatibility forms such as fullwidth
  or mathematical letters become plain ASCII (`Ａ` → `A`, `𝐁` → `B`), and Latin letters without ASCII
  decomposition are simplified (`æ` → `ae`, `ß` → `ss`, `ø` → `o`).
- Plain Latin and modern Russian Cyrillic letters are kept as-is. Other letters are transliterated to ASCII
  using AnyAscii romanization (for example `ƛ` → `l`, `Ѣ` → `E`, `Ελληνικά` → `Ellinika`, `こんにちは` →
  `konnichiha`, `你好` → `NiHao`) and deleted when no transliteration is available.
- Remaining non-ASCII symbols are replaced with typeable ASCII when AnyAscii provides a safe equivalent
  (`№` → `No`, `°` → `deg`, `€` → `EUR`, `©` → `(C)`, non-ASCII digits → `0`–`9`), and emoji or other
  unsupported symbols are removed.

For a test of `duration_seconds`, Typspeed reserves text for a very fast typist at **900 CPM** (15 characters
per second):

| Duration | Reserved target length |
| --- | --- |
| 30 s | 450 characters |
| 60 s | 900 characters |
| 90 s | 1,350 characters |
| 300 s | 4,500 characters |
| 600 s | 9,000 characters |

The target is cut at the nearest word boundary within that budget. Changing the duration re-slices the
already loaded text without another network request and keeps the current continuation position. If a custom
text is shorter than the selected duration (and therefore shorter than the reserve), the test finishes when
the text is exhausted, and the actual elapsed time is used for all metrics. The built-in Wikipedia source
accumulates enough text for a full 10-minute test.

When the same text is continued after a results window, the next target starts at the last typed position in
the normalized pool and uses the same reserve rule from there. The final input buffer length determines the
position, so `Backspace` moves it back while uncorrected mistakes still count as typed positions. If the
position reaches the end of the pool, the next target starts again from the beginning.

### Reloading and switching sources

- `F5` (ready state and results window) and `Новый текст` (`New text`) in the results window reload the
  **current** source: a new random Wikipedia article, the current URL again, or the current local file read
  again. URL and file field contents that were not submitted are not used, and the continuation position
  resets to the beginning of the loaded text.
- `Enter` / `Ctrl+R` / `Продолжить` (`Continue`) / `Esc` in the results window continue the currently loaded
  text from the last typed position without reloading the source.
- `Википедия` (`Wikipedia`) always loads a random Wikipedia article in the current language and switches the
  saved source mode to `wikipedia`.
- `Загрузить` (`Load`) / `Enter` in the URL field loads the typed URL and switches the saved source mode to
  `url`.
- `Открыть` (`Open`) / `Enter` in the file field loads the typed local file and switches the saved source mode
  to `file`.
- `Повторить` (`Retry`) in an error banner/panel retries the last failed action. In URL mode it uses the
  current URL field contents, and in file mode the current file field contents, so you can fix a typo and press
  `Повторить` (`Retry`) instead of `Загрузить` (`Load`) or `Открыть` (`Open`).
- The saved URL and local file path are kept independently when switching between sources.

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

The header shows the countdown, rounded live Net CPM, accuracy, and target progress percentage. The results
window shows Net CPM, Gross CPM, accuracy, and elapsed time as `M:SS.s`, followed by a summary line with
correct characters out of the final input length, printable keystrokes, target length, and progress.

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
source_mode = "file"
custom_url = "https://example.com/article"
custom_file = "/home/user/texts/article.txt"
language = "en"
ui_language = "auto"
```

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `duration_seconds` | integer | `60` | Test duration from 30 to 600 seconds, a multiple of 30. |
| `source_mode` | string | `"wikipedia"` | Source used at startup: `"wikipedia"`, `"url"`, or `"file"`. |
| `custom_url` | string | `""` | Last successfully loaded custom URL. It is kept when switching to other sources. |
| `custom_file` | string | `""` | Last successfully loaded local file path, stored as an absolute path. It is kept when switching to other sources. |
| `language` | string | `"en"` | Wikipedia language code used for built-in texts, for example `"en"` or `"ru"`. |
| `ui_language` | string | `"auto"` | Interface and CLI language: `"auto"` (detect from the system locale — Russian for a Russian primary locale, otherwise English), `"ru"`, or `"en"`. Invalid values fall back to `"auto"`. |

Completed-test history is stored separately in `stats.toml` in the same directory as `config.toml`; it is
not part of the settings file and is described in [Statistics and progress](#statistics-and-progress).

`ui_language` is read at startup to choose the interface and CLI language; in the terminal application,
change it in the configuration file and restart Typspeed to switch languages. In the desktop GUI, `Ctrl+,`
or the `Settings` button opens a settings dialog where the interface language can be previewed live and
saved without restarting; `Save` also updates `language` (the Wikipedia edition). The setting is preserved
when other settings are saved.

When settings are written:

- **Duration changes** made with `←` / `→` or the `±30 s` buttons are saved immediately, including when they
  happen on the initial error screen.
- **The GUI settings dialog** writes `ui_language` and `language` only when `Save` is pressed; `Cancel`,
  `Esc`, or closing the dialog reverts the language preview and writes nothing.
- **Source changes** are saved after a successful load: `Википедия` (`Wikipedia`) stores
  `source_mode = "wikipedia"`; loading a URL through the URL field, `Загрузить` (`Load`), `Enter`, or an
  edited retry stores `source_mode = "url"` and the loaded URL in `custom_url`; loading a local file through
  the file field, `Открыть` (`Open`), `Enter`, or an edited retry stores `source_mode = "file"` and the loaded
  path in `custom_file`.
- Reloading the current source (`F5`, `Новый текст` (`New text`)), continuing the same text, and failed loads
  do not change the saved settings.
- `--time`, `--lang`, `--url`, and `--file` apply to the current run only and do not modify the file by
  themselves. If you later change only the duration in the UI, only `duration_seconds` is saved; CLI overrides
  for language, URL, or file path are not written. Explicitly loading a URL or local file, or switching to
  Wikipedia, saves that source.
- Invalid or unreadable configuration values fall back to defaults field by field. If writing the file fails,
  Typspeed continues to work and shows a warning notification instead of crashing.

## Limitations and troubleshooting

- **No network / source unavailable.** Loading errors are shown in the active interface language with an
  explanation (timeout, connection failure, HTTP status, unsupported content type, 2 MB limit, empty page, or
  no readable text). Fix the URL or file path and press `Загрузить` (`Load`) / `Открыть` (`Open`) or
  `Повторить` (`Retry`). Previous text is preserved when reloading fails.
- **Local files.** Only regular plain-text files up to 2 MB are supported; directories, missing files,
  binaries, and empty files are rejected. UTF-8 is recommended (with or without BOM); UTF-16 with BOM also
  works. Other encodings may show replacement characters. A configured file that was later moved or deleted
  opens with an error panel focused on the file field so the path can be corrected.
- **JavaScript-only sites, logins, paywalls, JSON, PDFs, and binaries** are not supported for custom URLs. Use
  a direct link to plain text (for example a raw file on GitHub or Project Gutenberg), a server-rendered HTML
  page, or download the text and use the local file source.
- **Wikipedia language.** Built-in Wikipedia texts use the English edition by default. Pass `--lang CODE` or
  set `language` in the configuration to pick another edition (for example `ru`); this is separate from
  `ui_language` and does not affect custom URLs or local files, whose text is used as provided after
  normalization and character replacement.
- **Keyboard layout.** Typspeed compares characters literally, including letter case and punctuation. Switch
  your keyboard layout to match the target text; there is no automatic layout translation.
- **Pasting is disabled** while typing so that tests measure typing rather than clipboard operations.
- **Narrow terminals.** A terminal of at least 60×20 cells is recommended for readable text, complete
  controls, and the results window.
- **Desktop GUI availability.** `typspeed-gui` requires the optional `gui` extra (`PySide6-Essentials`) and a
  graphical session. Without the extra, the command prints a localized installation hint and exits with
  status 2; `--version` and `--help` still work. The terminal interface never needs Qt.
- **Interface language.** UI labels, dialogs, loading/validation/configuration/statistics errors, and CLI
  help are available in Russian and English. By default (`ui_language = "auto"`) Russian is selected for a
  Russian system locale and English for all other locales; set `ui_language = "ru"` or `ui_language = "en"` in
  `config.toml` to override the system locale. The setting applies to both modes, so Russian users can force
  English and non-Russian users can force Russian. Source code, package metadata, docstrings, this README, and
  `CHANGELOG.md` are in English.

## Development

Development uses [uv](https://docs.astral.sh/uv/) for Python installation, dependency management, locking,
running commands, building, and publishing. The project targets Python 3.10+; `.python-version` pins Python
3.10 for local development and `uv` can install it automatically.

```bash
git clone https://github.com/mandalay-rp/typing-speed-tester.git
cd typing-speed-tester

uv sync                       # creates .venv and installs runtime + dev dependencies
uv run typspeed               # run the terminal application from the checkout
uv run pytest                 # run the test suite (GUI tests are skipped without PySide6)
uv run ruff check .           # lint
uv run ruff format --check .  # check formatting (use "uv run ruff format ." to apply)
```

To run and test the desktop GUI from the checkout:

```bash
uv sync --extra gui --group gui-tests
uv run --extra gui --group gui-tests typspeed-gui
QT_QPA_PLATFORM=offscreen uv run --extra gui --group gui-tests pytest
```

Test against another interpreter, for example Python 3.14:

```bash
uv run --python 3.14 pytest
```

Runtime dependencies are declared in `pyproject.toml`: `textual`, `httpx`, `beautifulsoup4`, `anyascii`,
`platformdirs`, `tomli-w`, and `tomli` on Python 3.10. `PySide6-Essentials` is the optional `gui` extra. Core development dependencies live in the `dev` dependency
group (`pytest`, `pytest-asyncio`, and `ruff`); `pytest-qt` is kept in the separate `gui-tests` group so that
`uv sync` without the GUI extra never loads a Qt-dependent pytest plugin. `uv.lock` is committed for
reproducible environments.

### Releases

Each new application version gets a GitHub release at the matching `v<version>` tag (for example `v0.1.6`);
a suffixed variant such as `v0.4.0-GUI` may be used for a build of the same package version. The
[`Release`](.github/workflows/release.yml) workflow runs on version tags, verifies that the tag matches
`pyproject.toml` (allowing a `-SUFFIX` after the version), builds and smoke-tests the distributions, extracts
the matching `CHANGELOG.md` section, and creates the GitHub release with the wheel and source distribution
attached. It then builds native GUI packages on Ubuntu 22.04 (AppImage and `.deb`), macOS arm64 (DMG), and
Windows x64 (portable zip and Inno Setup installer), smoke-tests each package, and attaches them to the same release. A push to `main`
also creates the release for the current package version if a matching tag already exists and the release is
missing, and attaches native packages when an existing release does not have them yet. To rebuild and attach
packages to an existing release manually, run the workflow via **Run workflow** (`workflow_dispatch`) with the
release tag.

### Project layout

```text
pyproject.toml                 package metadata, dependencies, build backend, tool config
uv.lock                        locked dependency graph
.python-version                local development Python pin (3.10)
README.md / README.ru.md       English and Russian documentation
CHANGELOG.md                   release history
LICENSE                        MIT license
docs/                          SVG screenshots used in the READMEs
.github/workflows/ci.yml       tests on Python 3.10–3.14, GUI tests, lint, build, smoke tests
.github/workflows/release.yml  GitHub release creation and native GUI packages for version tags
packaging/
  launcher.py                  frozen PyInstaller entry point
  typspeed.spec                PyInstaller specification for the GUI bundle
  typspeed.iss                 Inno Setup definition for the Windows installer
  build.py                     AppImage/.deb, DMG, Windows zip/installer builder
src/typspeed/
  __init__.py                  package version
  __main__.py                  python -m typspeed entry point
  cli.py                       argument parsing, short aliases, --time/--lang/--url/--file overrides, main()
  app.py                       Textual application, phases, worker-latched loading, timer, statistics
  widgets.py                   typing pane, line rendering, header, result and statistics modals
  typing.py                    pure typing session, metrics, formatting
  stats.py                     persistent test history, summaries, progress formatting
  texts.py                     Wikipedia/URL/local file loading, HTML extraction, normalization, slicing
  localization.py              Russian/English translations, system locale detection, UI language resolution
  config.py                    TOML configuration load/save and sanitization
  typspeed.tcss                Textual CSS
  gui/
    __init__.py                optional desktop GUI package
    __main__.py                typspeed-gui / python -m typspeed.gui entry point and missing-Qt hint
    runtime.py                 QApplication bootstrap and event loop
    controller.py              UI-independent GUI controller mirroring the TUI rules
    main_window.py             main PySide6 window, actions, background loading, dialogs
    typing_view.py             custom-painted text view with wrapping, highlights, and cursor
    dialogs.py                 results, statistics chart/dialog, and settings dialogs
    shortcut.py                desktop/application-menu shortcut creation and removal
    assets/typspeed.{svg,png,ico,icns}  shortcut, window, and package icons
    style.py                   dark Qt stylesheet and palette
tests/
  test_typing.py               session state machine and metric formulas
  test_texts.py                URLs, local files, HTML extraction, encoding, Wikipedia, errors
  test_widgets.py              wrapping, pane rendering, progress and history rendering
  test_config.py               config round-trip, sanitization, env override, failures
  test_localization.py         locale detection, language resolution, translation formatting
  test_stats.py                statistics persistence, summaries, progress and time formatting
  test_cli.py                  argument validation, overrides, main() lifecycle
  test_app.py                  headless Textual Pilot scenarios
  gui/
    test_controller.py         GUI controller logic without importing Qt
    test_main_window.py        Qt main-window scenarios (loading, typing, dialogs, settings)
    test_dialogs.py            results, statistics, and settings dialog behavior
    test_typing_view.py        typing view model, painting roles, input, and focus lock
    test_entry.py              typspeed-gui flags, missing Qt hint, one-run overrides
    test_shortcut.py           shortcut creation and removal on Linux, macOS, and Windows
  smoke_test.py                installed wheel/sdist smoke test
```

### Testing and building

The tests do not access the real network: HTTP responses are mocked with `httpx.MockTransport`, and all
timer scenarios use an injected clock. TUI tests run headless with `App.run_test()` and `Pilot`; GUI tests
use `pytest-qt` and are skipped when PySide6 is not installed. GUI tests can run without a display with
`QT_QPA_PLATFORM=offscreen`. The CI workflow runs the base tests on Python 3.10–3.14 and a separate GUI job
with the `gui` extra.

```bash
uv build --no-sources
uv run --isolated --no-project --with dist/*.whl tests/smoke_test.py
uv run --isolated --no-project --with dist/*.tar.gz tests/smoke_test.py

# Native GUI package for the current platform (output in dist/):
uv run --extra gui --with "pyinstaller>=6.16,<7" python packaging/build.py
```

`uv build --no-sources` produces a pure-Python wheel and a source distribution in `dist/`. The smoke test
checks package metadata, the packaged CSS resource, the `typspeed-gui` console script, `--version` and
`--help` for both `typspeed` and `typspeed-gui`, and — when PySide6 is absent from the isolated environment —
the localized missing-dependency hint and exit code 2 from `python -m typspeed.gui`.

## License

Typspeed is released under the [MIT License](https://github.com/mandalay-rp/typing-speed-tester/blob/main/LICENSE).
Copyright (c) 2026 Alex Jurow.

## Acknowledgements

- [Textual](https://textual.textualize.io/) and [Rich](https://github.com/Textualize/rich) — terminal UI.
- [PySide6](https://doc.qt.io/qtforpython-6/) / [Qt](https://www.qt.io/) — optional desktop GUI.
- [HTTPX](https://www.python-httpx.org/) and [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) —
  HTTP client and HTML extraction.
- [AnyAscii](https://anyascii.com/) — Unicode-to-ASCII transliteration for unsupported letters and symbols.
- [platformdirs](https://github.com/platformdirs/platformdirs), [tomli](https://github.com/hukkin/tomli), and
  [tomli-w](https://github.com/hukkin/tomli-w) — configuration storage.
- [uv](https://docs.astral.sh/uv/), [Ruff](https://docs.astral.sh/ruff/), and [pytest](https://pytest.org/) —
  development tooling.
- Wikipedia and the Wikimedia community for the default typing texts. Article texts are available under
  CC BY-SA; see [Wikipedia:Copyrights](https://en.wikipedia.org/wiki/Wikipedia:Copyrights).

Project repository: <https://github.com/mandalay-rp/typing-speed-tester> · Issues and suggestions:
<https://github.com/mandalay-rp/typing-speed-tester/issues>
