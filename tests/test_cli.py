import pytest

from harrow import __version__
from harrow.cli import main


def test_version_flag_reports_installed_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"hs {__version__}"
