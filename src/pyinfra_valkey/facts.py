import re

from pyinfra.api import FactBase

BINARY_DIR = "/usr/local/bin"
SERVER_BINARY_PATH = f"{BINARY_DIR}/valkey-server"

_VERSION_MATCHER = re.compile(r"Valkey server v=(?P<version>\S+)")


class ValkeyVersion(FactBase):
    """
    Returns the currently installed Valkey server version (eg ``9.2.2``), or ``None`` if Valkey is
    not installed.
    """

    def command(self) -> str:
        return f"{SERVER_BINARY_PATH} --version 2>&1"

    def requires_command(self) -> str:
        return SERVER_BINARY_PATH

    def process(self, output) -> str | None:
        match = _VERSION_MATCHER.search("\n".join(output))
        return match.group("version") if match else None
