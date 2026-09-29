from importlib.metadata import version

import pytest

from deslopify.cli import main


def test_version_flag_prints_the_installed_version(capsys):
    with pytest.raises(SystemExit) as exit:
        main(["--version"])

    assert exit.value.code == 0
    assert capsys.readouterr().out == f"deslopify {version('deslopify')}\n"
