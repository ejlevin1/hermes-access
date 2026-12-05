import hermes_access_cli


def test_package_imports_and_has_version() -> None:
    assert isinstance(hermes_access_cli.__version__, str)
    assert hermes_access_cli.__version__
