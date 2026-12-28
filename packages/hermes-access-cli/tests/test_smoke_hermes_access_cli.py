import importlib.metadata

import hermes_access_cli


def test_package_imports_and_has_version() -> None:
    version = hermes_access_cli.__version__
    assert isinstance(version, str)
    assert version == importlib.metadata.version("hermes-access-cli")
    assert version != "0.0.0+unknown"
