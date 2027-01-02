# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Native desktop GUI packages attached to GitHub releases: `Typspeed-<version>-windows-x64-setup.exe` (per-user Inno Setup installer), `Typspeed-<version>-windows-x64-portable.zip` (portable PyInstaller build), `Typspeed-<version>-macos-arm64.dmg` (ad-hoc signed app bundle), `Typspeed-<version>-linux-x86_64.AppImage`, and `Typspeed-<version>-linux-amd64.deb`. The packages include only the desktop GUI and no terminal `typspeed` command, include 256px PNG/ICO/ICNS icons derived from the existing SVG icon, and are unsigned.
- `packaging/` with a frozen launcher, PyInstaller specification, Inno Setup installer script, and a platform-dispatch build script; `.github/workflows/release.yml` now builds, smoke-tests, and uploads the packages on release tags, attaches missing packages when a release already exists, and accepts `workflow_dispatch` with an existing tag. Added `--install-shortcut`/`--remove-shortcut` support for frozen builds (including AppImage paths and copying a macOS app bundle).

### Changed

- The GUI sets its application window icon from the packaged `typspeed.png` asset, and shortcut creation from the main window lets the shortcut module resolve frozen executables itself.

## [0.4.1] - 2027-01-02

### Added

- Desktop and application-menu shortcut creation: `typspeed-gui --install-shortcut` and `--remove-shortcut`, plus **Create shortcut** / **Remove shortcut** buttons in the settings dialog. Linux gets a `.desktop` entry in the applications menu and on the desktop (when present) with a packaged SVG icon, macOS gets `~/Applications/Typspeed.app`, and Windows gets `Typspeed.lnk` on the desktop using `pythonw.exe` when available. Shortcut commands require the `gui` extra and exit with the localized hint when it is missing.
- Shortcut tests for Linux, macOS, and Windows in `tests/gui/test_shortcut.py`; entry-point tests cover the new flags, missing-Qt handling, and error output, and the distribution smoke test checks the packaged shortcut icon and flags.

### Changed

- Localization catalog extended with shortcut command/button/status/error keys in Russian and English, and the `typspeed-gui` help epilog mentions `--install-shortcut`.
- README, README.ru, `pyproject.toml` metadata (`0.4.1`), and `uv.lock` updated for the shortcut release.

## [0.4.0] - 2027-01-02

### Added

- Optional desktop GUI for the existing package: install the `gui` extra (`PySide6-Essentials>=6.12,<7`) and run `typspeed-gui` (or `python -m typspeed.gui`). It shares `config.toml`, `stats.toml`, `TYPSPEED_CONFIG_DIR`, text sources, normalization, slicing, metrics, timer, early finish, restart, continuation, statistics, and the Russian/English interface with the terminal application.
- Full GUI parity with the TUI: Wikipedia, custom URL, and local file sources; background loading; the same loading, error, retry, and notice states; timer starting on the first printable character; `Backspace`; `Esc` early finish; `Ctrl+R` restart; `F5` new text; `F2` statistics; `←`/`→` and `−30 s` / `+30 s` duration controls; `Ctrl+Q` quit; same-text continuation with wrapping and attempt recording; and localized results, statistics, loading, error, and validation text.
- GUI-specific additions: a `Browse…` (`Обзор…`) file chooser that fills the local file field, a `Cancel` button for loading on both the initial loading page and the reload notice bar, a settings dialog (`Ctrl+,` or the `Settings` button) with live interface-language preview (`auto`/`ru`/`en`, reverted on cancel/close) and validated Wikipedia language selection, and a custom-painted PySide6 typing view with word wrapping, per-character highlighting, block cursor, and auto-scroll.
- `typspeed-gui` command-line entry point reusing the `typspeed` flags (`-t`/`--time`, `-l`/`--lang`/`--language`, `-u`/`--url`, `-f`/`--file`, `-v`/`--version`, `-h`/`--help`) as one-run overrides; `--version` and `--help` work without Qt, and a missing `PySide6` dependency prints a localized installation hint with exit code 2 instead of a traceback.
- GUI test suite (`tests/gui/`) covering the UI-independent controller, Qt main-window scenarios, dialogs, the typing view, and the entry point, using `pytest-qt` with `QT_QPA_PLATFORM=offscreen`; tests are skipped when PySide6 is not installed. Added a GUI CI job and extended the distribution smoke test for the `typspeed-gui` entry point and missing-dependency hint.

### Changed

- `cli.build_parser()` now accepts `prog`, `description_key`, and `epilog_key` arguments so the GUI entry point can share the terminal parser with its own program name and localized help text.
- Localization catalog extended with GUI keys (browse button, settings dialog, footer hint, file-dialog strings, missing-dependency hint, and empty-chart message); Russian/English parity is enforced by tests.
- Release workflow accepts suffixed variant tags such as `v0.4.0-GUI` for the version in `pyproject.toml`, uses the resolved package version for the `CHANGELOG.md` entry, and titles the release after the tag.
- README, README.ru, `pyproject.toml` metadata (`0.4.0`, `gui` extra, `typspeed-gui` script, `pytest-qt` in the separate `gui-tests` dependency group so base installs never load a Qt-dependent pytest plugin), `uv.lock`, and CI updated for the optional desktop GUI.

## [0.3.0] - 2026-12-29

### Added

- Cancelling the active text load with `Esc`, both on initial load and when reloading; an earlier loaded text stays available if a reload is cancelled.
- Faster Wikipedia loading with multi-page API requests, all returned pages used as needed, a 30-second total loading deadline, and duration-aware text collection with a one-minute continuation reserve.
- Stronger text cleaning: extended Latin and Cyrillic letters and typeable symbols are transliterated to ASCII, emoji and untransliterable characters are removed, and localized URL/file size errors show the actual configured byte limit.

### Changed

- Typing-pane updates reuse cached line wrapping, build visible strips lazily, invalidate only affected lines, and use a narrower refresh while typing.
- Typing metrics maintain final correct/incorrect counters incrementally instead of rescanning the input buffer.
- HTML extraction batches selector passes and normalizes only the selected content candidate.
- Configuration and statistics files share one atomic-write helper that safely closes the temporary descriptor if opening the file handle fails.

### Fixed

- URL validation now handles non-string values consistently, and direct URL overrides passed to `apply_cli_overrides` are validated.

## [0.2.0] - 2026-12-28

### Added

- In-app statistics and progress: completed tests are saved locally to `stats.toml` next to `config.toml` (up to 500 attempts), and the new `Статистика и прогресс` window shows the number of tests, total practice time, average and best Net CPM, average accuracy, Net CPM change versus the previous and first tests, a recent Net CPM bar chart, and a recent-results table.
- Live target progress percentage in the header and in the results summary.
- `F2` shortcut for opening statistics in the ready, error, and results states, plus a `Статистика` button in the results window; `Esc`, `F2`, or `Закрыть` closes the statistics window.
- In-app localization for Russian and English: all visible interface text, dialogs, loading and error states, source labels, time units, validation/config/statistics messages, and command-line help/errors follow the active interface language. The language defaults to the system locale (Russian for a Russian primary locale, English otherwise) and can be overridden with the `ui_language` configuration key (`"auto"`, `"ru"`, or `"en"`).
- `ui_language` configuration key, preserved across settings saves; the existing `language` key continues to select the Wikipedia edition independently.

### Changed

- Every completed test (timeout, text completion, or early finish) is recorded once automatically; running-test restarts and failed loads are not recorded. Statistics write failures show a warning without interrupting the flow, and malformed stored entries are skipped on load.
- The results window now defaults to continuing the same text from the last typed position: `Enter` and the primary `Продолжить` / `Continue` button continue the current text, while `F5` / `Новый текст` (`New text`) loads the next text; `Ctrl+R` remains a continue shortcut.
- Interface helpers and error messages accept the resolved UI language, and keyboard-binding descriptions, CLI metavariables, and statistics/result labels are localized per instance.
- Russian interface metrics now use clearer labels: `Чистые символы/мин` instead of `Net CPM`, `Все нажатия/мин` instead of `Gross CPM`, and `Средняя чистая скорость` / `Лучшая чистая скорость` / `Динамика чистой скорости` in statistics; English labels are unchanged.
- Documentation and tests updated for statistics, persistence, progress display, the new statistics window, interface localization, the `ui_language` setting, the results-window default action, and the Russian metric labels.

## [0.1.7] - 2026-12-28

### Added

- Same-text continuation: continuing the same text from the results window starts the next run at the last typed position in the normalized source text instead of the beginning, advances through the text on repeated continuations, and wraps to the start after the end. The final input buffer determines the position, so `Backspace` moves it back while uncorrected mistakes still count as typed positions; changing the duration keeps the position, and reloading or switching sources resets it.
- GitHub release workflow that verifies version tags, builds and smoke-tests the wheel and source distribution, and creates a GitHub release with the matching changelog entry and artifacts.

### Changed

- The results window's same-text action and button are now labelled `Продолжить` (still bound to `Ctrl+R`), and `Esc` / `Закрыть` also continue from the last typed position. Documentation and tests updated for continuation behaviour.

## [0.1.6] - 2026-12-28

### Changed

- Letters outside the Latin and Cyrillic alphabets are now transliterated to Latin with AnyAscii or deleted when no transliteration exists; compatibility Latin forms such as fullwidth and mathematical letters are simplified to ASCII.
- Added `anyascii` as a runtime dependency and updated documentation and tests for the new text-cleaning rule.

## [0.1.5] - 2026-12-28

### Added

- Local text file source through the file path field in the UI (`Открыть`) and the `-f` / `--file` command-line option; paths may be absolute, relative, or start with `~`, and UTF-8 (with or without BOM) and UTF-16 with BOM files up to 2 MB are supported.
- `custom_file` configuration key and `file` source mode; the saved URL and local file path are kept independently when switching sources.
- `--url` and `--file` are mutually exclusive command-line options.

### Changed

- Error hints, source labels (`Файл · <file name>`), controls, documentation, and tests updated for the local file source.
- Configuration persistence, one-run CLI overrides, source reloading (`F5`, `Новый текст`), and retry behaviour now cover local files.

## [0.1.4] - 2026-12-27

### Removed

- The second UI pane («Ваш ввод») and the `-i` / `--input-pane` command-line option; Typspeed now always uses a single target-text pane.

### Changed

- Simplified the typing workspace rendering, CSS, tests, and documentation for the single-pane interface.

## [0.1.3] - 2026-12-27

### Added

- Optional input pane (`-i` / `--input-pane`) showing the user's typed text; it is enabled for the current run only and is not saved to the configuration.
- Short aliases for every command-line option: `-t` / `--time`, `-l` / `--lang` / `--language`, `-u` / `--url`, `-i` / `--input-pane`, `-v` / `--version`, and `-h` / `--help`.

### Changed

- The typing workspace now shows only a single target-text pane by default; the second pane is opt-in with `-i` / `--input-pane`. The target pane still highlights correct characters, errors, and the cursor, and scrolls automatically.
- Updated README files and tests for the single-pane default, optional input pane, and short CLI aliases.

## [0.1.2] - 2026-12-27

### Added

- Wikipedia language selection with `--lang` / `--language` and the `language` configuration key; English (`en`) is now the default.
- Character normalization for typing replaces hard-to-type characters with keyboard-friendly equivalents: `ё` → `е`, curly and angle quotes → straight quotes, long dashes and minus signs → `-`, `…` → `...`, fractions/operators, superscripts/subscripts, ligatures, and Latin diacritics are simplified.

### Changed

- `--time` now takes whole minutes from 1 to 10 instead of seconds with a 30-second step. The UI duration controls keep their 30-second step.
- The built-in Wikipedia source defaults to the English edition and uses the header label `Wikipedia <LANG>`.
- Documentation and tests updated for language selection, minute-based `--time`, and text normalization.

## [0.1.0] - 2026-12-27

### Added

- Terminal typing speed tester **Typspeed** built with Textual.
- Side-by-side target and input panes with per-character highlighting, error marks, cursor tracking, and automatic scrolling.
- Adjustable test duration from 30 seconds to 10 minutes in 30-second steps (60 seconds by default), with mouse buttons and keyboard shortcuts.
- Random Russian Wikipedia articles as the built-in text source using the MediaWiki API.
- Custom HTTP(S) text and HTML sources via the URL field or `--url`, with readable-content extraction, charset detection, redirects, timeout, and size limits.
- Live Net CPM and accuracy in the header; final Net CPM, Gross CPM, accuracy, elapsed time, and character counts in the results modal.
- Navigation and shortcuts for restarting, loading new text, finishing early, and switching between the typing workspace and the URL field.
- Persistent TOML settings for duration, source mode, and custom URL.
- Packaging with `uv`, Python 3.10+ support, GitHub Actions CI matrix for Python 3.10–3.14, and automated tests.
- English and Russian README files.
