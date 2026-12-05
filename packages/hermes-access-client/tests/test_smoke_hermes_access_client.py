import hermes_access_client


def test_package_imports_and_has_version() -> None:
    assert isinstance(hermes_access_client.__version__, str)
    assert hermes_access_client.__version__
