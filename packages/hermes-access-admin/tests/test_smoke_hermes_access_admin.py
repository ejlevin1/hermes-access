import importlib.metadata

import hermes_access_admin


def test_package_imports_and_has_version() -> None:
    version = hermes_access_admin.__version__
    assert isinstance(version, str)
    assert version == importlib.metadata.version("hermes-access-admin")
    assert version != "0.0.0+unknown"
