"""``HermesSecretReader``: reads named secrets from the Hermes secret source (lane plugin implements)."""

from __future__ import annotations


class HermesSecretReader:
    """``SecretReader`` over the Hermes runtime's secrets (never logs values)."""

    def get(self, name: str) -> str | None:
        """See ``SecretReader.get``."""
        raise NotImplementedError("Hermes secret reading is not implemented yet")
