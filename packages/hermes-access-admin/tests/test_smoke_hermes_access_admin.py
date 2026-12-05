import hermes_access_admin


def test_package_imports_and_has_version() -> None:
    assert isinstance(hermes_access_admin.__version__, str)
    assert hermes_access_admin.__version__
