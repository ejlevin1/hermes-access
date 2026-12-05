import hermes_access_plugin


def test_plugin_package_imports_and_has_version() -> None:
    assert isinstance(hermes_access_plugin.__version__, str)
    assert hermes_access_plugin.__version__
