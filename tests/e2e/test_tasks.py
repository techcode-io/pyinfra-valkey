from tests.e2e.conftest import podman_exec, run_pyinfra

BINARIES = (
    "valkey-server",
    "valkey-sentinel",
    "valkey-check-aof",
    "valkey-check-rdb",
    "valkey-cli",
    "valkey-benchmark",
)


def assert_podman_exec(container: str, command: str, expected: int = 0) -> None:
    result = podman_exec(container, command)
    assert result.returncode == expected, result.stdout + result.stderr


def assert_pyinfra(container: str, script: str) -> str:
    result = run_pyinfra(container, script)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def valkey_cli(container: str, *args: str) -> str:
    return podman_exec(container, f"valkey-cli {' '.join(args)}").stdout.strip()


def test_install_then_uninstall(systemd_container: str) -> None:
    assert_pyinfra(systemd_container, "tasks_install.py")

    for binary in BINARIES:
        assert_podman_exec(systemd_container, f"test -x /usr/local/bin/{binary}")
    assert_podman_exec(systemd_container, "test -f /etc/valkey/valkey.conf")
    assert_podman_exec(systemd_container, "test -f /etc/systemd/system/valkey.service")
    assert_podman_exec(systemd_container, "test -d /var/lib/valkey")
    assert_podman_exec(systemd_container, "id valkey")
    assert (
        podman_exec(systemd_container, "systemctl is-enabled valkey").stdout.strip()
        == "enabled"
    )
    assert (
        podman_exec(systemd_container, "systemctl is-active valkey").stdout.strip()
        == "active"
    )
    assert valkey_cli(systemd_container, "ping") == "PONG"
    assert valkey_cli(systemd_container, "set", "pyinfra", "valkey") == "OK"
    assert valkey_cli(systemd_container, "get", "pyinfra") == "valkey"
    # Persist the key so the data directory has something to keep across uninstall.
    assert valkey_cli(systemd_container, "save") == "OK"
    pid = podman_exec(
        systemd_container, "systemctl show -p MainPID --value valkey"
    ).stdout.strip()

    # Reinstalling the same version skips the download (the ValkeyVersion fact matches) and,
    # with nothing changed, must not restart the datastore.
    reinstall = assert_pyinfra(systemd_container, "tasks_install.py")
    assert "Download Valkey release" not in reinstall
    assert (
        podman_exec(
            systemd_container, "systemctl show -p MainPID --value valkey"
        ).stdout.strip()
        == pid
    )

    assert_pyinfra(systemd_container, "tasks_uninstall.py")

    for binary in BINARIES:
        assert_podman_exec(
            systemd_container, f"test -e /usr/local/bin/{binary}", expected=1
        )
    assert_podman_exec(systemd_container, "test -e /etc/valkey", expected=1)
    assert_podman_exec(
        systemd_container, "test -e /etc/systemd/system/valkey.service", expected=1
    )
    assert_podman_exec(systemd_container, "id valkey", expected=1)
    # Data is kept unless purge_data=True.
    assert_podman_exec(systemd_container, "test -f /var/lib/valkey/dump.rdb")

    assert_pyinfra(systemd_container, "tasks_uninstall_purge.py")
    assert_podman_exec(systemd_container, "test -e /var/lib/valkey", expected=1)
