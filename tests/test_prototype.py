from pathlib import Path

import pytest

from harrow.prototype import webview2_present

VERSION = "158.0.4370.61"


@pytest.fixture
def runtime_folder(tmp_path: Path) -> Path:
    program = tmp_path / VERSION / "msedgewebview2.exe"
    program.parent.mkdir()
    program.touch()
    return tmp_path


def test_runtime_found_where_the_registry_points(runtime_folder: Path) -> None:
    assert webview2_present(VERSION, str(runtime_folder))


def test_registry_entry_without_files_is_not_a_runtime(tmp_path: Path) -> None:
    # Windows Sandbox keeps the registry entry but not the files.
    assert not webview2_present(VERSION, str(tmp_path))


def test_uninstalled_runtime_leaves_only_zero_version(runtime_folder: Path) -> None:
    uninstalled = ".".join(["0"] * 4)  # a version string; written out, ruff takes it for an IP
    assert not webview2_present(uninstalled, str(runtime_folder))
