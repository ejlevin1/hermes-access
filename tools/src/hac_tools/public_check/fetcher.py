"""urllib adapter for the Fetcher port."""

import urllib.request

from hac_tools.public_check.install_gitleaks import InstallError

_TIMEOUT_S = 60


class UrllibFetcher:
    """Downloads over https only."""

    def get(self, url: str) -> bytes:
        """Return the body of an https URL."""
        if not url.startswith("https://"):
            msg = f"install-gitleaks: refusing non-https URL {url}"
            raise InstallError(msg)
        with urllib.request.urlopen(url, timeout=_TIMEOUT_S) as response:
            return response.read()
