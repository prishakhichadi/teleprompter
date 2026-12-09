from throughline import __version__, branding


def test_version_is_set() -> None:
    assert __version__


def test_branding_is_consistent() -> None:
    assert branding.APP_NAME.lower() == branding.APP_ID
