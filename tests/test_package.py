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


def test_download_models_fetches_what_is_missing(tmp_path, monkeypatch, capsys) -> None:
    from throughline import __main__ as cli
    from throughline.paths import AppPaths
    from throughline.services import factory

    fetched: list[str] = []

    class Store:
        def ensure(self, spec):  # type: ignore[no-untyped-def]
            fetched.append(spec.repo_id)
            return tmp_path

    monkeypatch.setattr(factory.PipelineBuilder, "store", property(lambda _self: Store()))
    monkeypatch.setattr(
        factory.PipelineBuilder,
        "missing_models",
        lambda self: factory.required_models(self._settings),
    )
    paths = AppPaths(tmp_path / "data", tmp_path / "cache", tmp_path / "logs")
    assert cli.download_models(paths) == 0
    assert len(fetched) == 2
    assert "All models are downloaded." in capsys.readouterr().out


def test_download_models_reports_a_failed_download(tmp_path, monkeypatch, capsys) -> None:
    from throughline import __main__ as cli
    from throughline.errors import ModelUnavailableError
    from throughline.paths import AppPaths
    from throughline.services import factory

    class Store:
        def ensure(self, spec):  # type: ignore[no-untyped-def]
            raise ModelUnavailableError("Couldn't download the speech model (140 MB).")

    monkeypatch.setattr(factory.PipelineBuilder, "store", property(lambda _self: Store()))
    monkeypatch.setattr(
        factory.PipelineBuilder,
        "missing_models",
        lambda self: factory.required_models(self._settings),
    )
    paths = AppPaths(tmp_path / "data", tmp_path / "cache", tmp_path / "logs")
    assert cli.download_models(paths) == 1
    assert "Couldn't download" in capsys.readouterr().out
