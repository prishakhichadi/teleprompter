from throughline import __version__, branding


def test_version_is_set() -> None:
    assert __version__


def test_branding_is_consistent() -> None:
    assert branding.APP_NAME.lower() == branding.APP_ID


def test_main_survives_missing_std_streams(monkeypatch) -> None:
    import sys

    import pytest

    from throughline import __main__

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit) as exit_info:
        __main__.main(["--version"])
    assert exit_info.value.code == 0
