"""Tests for atomic file writing helpers."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from typspeed.storage import atomic_write_text


def test_atomic_write_text_creates_parent_and_replaces_content(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "data.toml"
    atomic_write_text(path, "first\n", prefix=".data-")
    assert path.read_text(encoding="utf-8") == "first\n"

    atomic_write_text(path, "second\n", prefix=".data-")
    assert path.read_text(encoding="utf-8") == "second\n"
    assert list(path.parent.glob(".data-*.tmp")) == []


def test_atomic_write_text_closes_descriptor_if_fdopen_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.toml"
    descriptors: list[int] = []

    def fail_fdopen(fd: int, *args: object, **kwargs: object) -> object:
        descriptors.append(fd)
        raise OSError("fdopen failed")

    monkeypatch.setattr(os, "fdopen", fail_fdopen)

    with pytest.raises(OSError, match="fdopen failed"):
        atomic_write_text(path, "payload", prefix=".data-")

    assert len(descriptors) == 1
    with pytest.raises(OSError):
        os.fstat(descriptors[0])
    assert not path.exists()
    assert list(tmp_path.glob(".data-*.tmp")) == []


def test_atomic_write_text_removes_temp_file_when_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.toml"

    def fail_replace(source: object, destination: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        atomic_write_text(path, "payload", prefix=".data-")

    assert not path.exists()
    assert list(tmp_path.glob(".data-*.tmp")) == []
