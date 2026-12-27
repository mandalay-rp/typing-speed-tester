# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
- Packaging with `uv`, Python 3.10+ support, PyPI Trusted Publishing workflow, CI matrix for Python 3.10–3.14, and automated tests.
- English and Russian README files.
