from collections.abc import Mapping, Sequence
from importlib import resources
from importlib.resources.abc import Traversable
from types import MappingProxyType
from typing import Final

from pyinfra.api import deploy
from pyinfra.context import host
from pyinfra.facts.server import Arch
from pyinfra.operations import apt, files, server, systemd

from pyinfra_valkey.facts import BINARY_DIR, SERVER_BINARY_PATH, ValkeyVersion

CONFIG_DIR: Final[str] = "/etc/valkey"
CONFIG_PATH: Final[str] = f"{CONFIG_DIR}/valkey.conf"
DATA_DIR: Final[str] = "/var/lib/valkey"
UNIT_PATH: Final[str] = "/etc/systemd/system/valkey.service"
DOWNLOAD_DIR: Final[str] = "/tmp/valkey"
DOWNLOAD_URL: Final[str] = "https://download.valkey.io/releases"

# Valkey publishes builds for Ubuntu jammy and noble only. The jammy build needs glibc >= 2.34,
# so it also runs on Debian 12/13 and Ubuntu 24.04; the noble one needs glibc 2.38 and breaks on
# Debian 12. Always use the jammy build.
BUILD_DISTRO: Final[str] = "jammy"
BINARIES: Final[tuple[str, ...]] = (
    "valkey-server",
    "valkey-sentinel",
    "valkey-check-aof",
    "valkey-check-rdb",
    "valkey-cli",
    "valkey-benchmark",
)
_ARCHES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "x86_64": "x86_64",
        "amd64": "x86_64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }
)

DEFAULT_VERSION: Final[str] = "9.2.2"
DEFAULT_SYSTEM_USER: Final[str] = "valkey"
DEFAULT_SYSTEM_GROUP: Final[str] = "valkey"
# Host packages Valkey and this deploy need: curl + ca-certificates to download the release over
# HTTPS, tar + gzip to unpack it, openssl for libssl.so.3/libcrypto.so.3 (it depends on libssl3
# or libssl3t64, whichever the distro ships) and libsystemd0 for libsystemd.so.0.
DEFAULT_PACKAGES: Final[tuple[str, ...]] = (
    "ca-certificates",
    "curl",
    "tar",
    "gzip",
    "openssl",
    "libsystemd0",
)
DEFAULT_CONFIG = MappingProxyType(
    {
        "bind": "127.0.0.1 -::1",
        "port": 6379,
        "protected-mode": "yes",
        "daemonize": "no",
        "supervised": "systemd",
        "logfile": '""',
        "dir": DATA_DIR,
    }
)

_TEMPLATES: Final[Traversable] = resources.files("pyinfra_valkey") / "templates"


def _release_arch() -> str:
    machine = host.get_fact(Arch)
    try:
        return _ARCHES[machine]
    except KeyError:
        raise ValueError(
            f"Valkey has no release build for architecture {machine!r}"
        ) from None


@deploy("Install Valkey")
def install(
    version: str = DEFAULT_VERSION,
    system_user: str = DEFAULT_SYSTEM_USER,
    system_group: str = DEFAULT_SYSTEM_GROUP,
    config: Mapping | None = None,
    packages: Sequence[str] = DEFAULT_PACKAGES,
):
    apt.packages(
        name="Install Valkey dependencies",
        packages=list(packages),
        update=True,
        cache_time=3600,
    )

    server.group(
        name="Create Valkey system group",
        group=system_group,
        system=True,
    )

    server.user(
        name="Create Valkey system user",
        user=system_user,
        group=system_group,
        home=DATA_DIR,
        system=True,
        ensure_home=False,
        create_home=False,
        shell="/usr/sbin/nologin",
    )

    files.directory(
        name="Create Valkey configuration directory",
        path=CONFIG_DIR,
        user="root",
        group=system_group,
        mode=750,
    )

    files.directory(
        name="Create Valkey data directory",
        path=DATA_DIR,
        user=system_user,
        group=system_group,
        mode=750,
    )

    upgrade = host.get_fact(ValkeyVersion) != version
    if upgrade:
        release = f"valkey-{version}-{BUILD_DISTRO}-{_release_arch()}"
        archive = f"{release}.tar.gz"

        files.directory(
            name="Prepare local download path",
            path=DOWNLOAD_DIR,
            mode=755,
            present=True,
        )

        files.download(
            name="Download Valkey release",
            src=f"{DOWNLOAD_URL}/{archive}",
            dest=f"{DOWNLOAD_DIR}/{archive}",
        )

        files.download(
            name="Download Valkey release checksum",
            src=f"{DOWNLOAD_URL}/{archive}.sha256",
            dest=f"{DOWNLOAD_DIR}/{archive}.sha256",
        )

        server.shell(
            name="Verify and unarchive Valkey release",
            commands=[
                f"cd {DOWNLOAD_DIR} && sha256sum -c {archive}.sha256",
                f"tar -xzf {DOWNLOAD_DIR}/{archive} -C {DOWNLOAD_DIR}",
            ],
        )

        server.shell(
            name="Install Valkey binaries",
            commands=[
                f"install -m 755 {DOWNLOAD_DIR}/{release}/bin/{binary} {BINARY_DIR}/{binary}"
                for binary in BINARIES
            ],
        )

        files.directory(name="Clear download path", path=DOWNLOAD_DIR, present=False)

    config_op = files.template(
        name="Copy Valkey configuration file",
        src=str(_TEMPLATES / "valkey.conf.j2"),
        dest=CONFIG_PATH,
        user="root",
        group=system_group,
        mode=640,
        valkey_config=config if config is not None else DEFAULT_CONFIG,
    )

    unit_op = files.template(
        name="Copy Valkey systemd unit file",
        src=str(_TEMPLATES / "valkey.service.j2"),
        dest=UNIT_PATH,
        valkey_system_user=system_user,
        valkey_system_group=system_group,
        valkey_server_binary=SERVER_BINARY_PATH,
        valkey_config_path=CONFIG_PATH,
        valkey_data_dir=DATA_DIR,
    )

    systemd.daemon_reload(
        name="Reload systemd daemon",
        _if=lambda: unit_op.did_change(),
    )

    systemd.service(
        name="Enable and start the Valkey service",
        service="valkey.service",
        running=True,
        enabled=True,
    )

    # A datastore must not bounce on every run: restart only when the binary, configuration or
    # unit actually changed.
    systemd.service(
        name="Restart the Valkey service",
        service="valkey.service",
        restarted=True,
        _if=lambda: upgrade or config_op.did_change() or unit_op.did_change(),
    )


@deploy("Uninstall Valkey")
def uninstall(
    system_user: str = DEFAULT_SYSTEM_USER,
    system_group: str = DEFAULT_SYSTEM_GROUP,
    purge_data: bool = False,
):
    systemd.service(
        name="Stop and disable the Valkey service",
        service="valkey.service",
        running=False,
        enabled=False,
    )

    files.file(
        name="Remove Valkey systemd unit file",
        path=UNIT_PATH,
        present=False,
    )

    systemd.daemon_reload(name="Reload systemd daemon")

    for binary in BINARIES:
        files.file(
            name=f"Remove {binary} binary",
            path=f"{BINARY_DIR}/{binary}",
            present=False,
        )

    files.directory(
        name="Remove Valkey configuration directory",
        path=CONFIG_DIR,
        present=False,
    )

    if purge_data:
        files.directory(
            name="Remove Valkey data directory",
            path=DATA_DIR,
            present=False,
        )

    server.user(
        name="Remove Valkey system user",
        user=system_user,
        present=False,
    )

    server.group(
        name="Remove Valkey system group",
        group=system_group,
        present=False,
    )
