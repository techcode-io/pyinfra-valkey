<h1 align="center">Pyinfra Valkey</h1>

<p align="center">
  <i align="center">Install and uninstall Valkey with pyinfra.</i>
</p>

<h4 align="center">
  <a href="https://pypi.org/project/pyinfra-valkey/">
    <img src="https://img.shields.io/pypi/v/pyinfra-valkey?style=flat-square" alt="pypi version" style="height: 20px;">
  </a>
  <a href="https://pypi.org/project/pyinfra-valkey/">
    <img src="https://img.shields.io/pypi/pyversions/pyinfra-valkey?style=flat-square" alt="python versions" style="height: 20px;">
  </a>
  <a href="https://github.com/techcode-io/pyinfra-valkey/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/techcode-io/pyinfra-valkey/ci.yml?branch=main&label=ci&style=flat-square" alt="continuous integration" style="height: 20px;">
  </a>
  <a href="https://github.com/techcode-io/pyinfra-valkey/graphs/contributors">
    <img src="https://img.shields.io/github/contributors-anon/techcode-io/pyinfra-valkey?color=yellow&style=flat-square" alt="contributors" style="height: 20px;">
  </a>
  <a href="https://opensource.org/licenses/Apache-2.0">
    <img src="https://img.shields.io/badge/apache%202.0-blue.svg?style=flat-square&label=license" alt="license" style="height: 20px;">
  </a>
  <br>
</h4>

- [Source](https://github.com/techcode-io/pyinfra-valkey)
- [Changelog](https://github.com/techcode-io/pyinfra-valkey/blob/main/CHANGELOG.md)
- [Issues](https://github.com/techcode-io/pyinfra-valkey/issues)
- [Contact](mailto:adrien.mannocci@gmail.com)
- [Maintained by techcode.io](https://techcode.io)

## :package: Prerequisites

- Python 3.12 or newer and [pyinfra](https://pyinfra.com) 3.x on the machine running the deploy.
- Debian or Ubuntu target hosts (`apt`) running systemd, on `x86_64` or `arm64`: Debian 12/13, Ubuntu 22.04/24.04.

## :sparkles: Features

- Idempotent `install()`: host dependencies, system user/group, binaries, configuration, systemd unit and running service
  in one call.
- Installs the official [Valkey](https://valkey.io) release build, verified against its published SHA-256 checksum.
- Skips re-downloading when the installed version already matches, using a pyinfra fact.
- Restarts Valkey only when its binary, configuration or unit changed, never on a no-op run.
- `uninstall()` reverses everything but keeps your data, unless asked to purge it.
- Deploy functions only, no CLI: import it into any [pyinfra](https://pyinfra.com) project.

## :dart: Motivation

- We needed to manage Valkey the same way across every server we operate.
- The solution should be reusable across pyinfra projects instead of copy-pasted between deploy scripts.
- The solution should be idempotent and skip work that has already been done.

## 📖 Usage

### How it works

- `install()` and `uninstall()` are [pyinfra](https://pyinfra.com) deploy functions, wrapped with `@deploy(...)`.
- They take explicit keyword arguments instead of reading `host.data`, so any inventory can use them.
- `install()` installs the host packages Valkey needs with `apt` (`DEFAULT_PACKAGES`: `ca-certificates`, `curl`,
  `tar`, `gzip`, `openssl`, `libsystemd0`), creates the system user/group, downloads the release build from
  `download.valkey.io`, checks its checksum, installs the `valkey-*` binaries into `/usr/local/bin`, renders
  `/etc/valkey/valkey.conf` and the systemd unit from bundled templates, then enables and starts the service.
- It always uses the Ubuntu `jammy` build: it only needs glibc 2.34, so it runs on every supported distribution.
- Before downloading, it checks the currently installed version using a pyinfra fact and skips the download entirely if
  it already matches.
- `uninstall()` stops and disables the service, then removes the unit file, binaries, configuration, user and group.
  Data in `/var/lib/valkey` is kept unless `purge_data=True`. Host packages are left installed.

### How to install Valkey

- Add it to your pyinfra project from [PyPI](https://pypi.org/project/pyinfra-valkey/).

```bash
uv add pyinfra-valkey
# or
pip install pyinfra-valkey
```

- Then call `install()` from a deploy script.

```python
from pyinfra_valkey import install

install()
```

### How to uninstall Valkey

- Call `uninstall()` from a deploy script.

```python
from pyinfra_valkey import uninstall

uninstall()
# or, to also delete /var/lib/valkey
uninstall(purge_data=True)
```

### How to customize the install

- All functions accept keyword arguments; by default Valkey listens on `127.0.0.1:6379` and `[::1]:6379` only.

```python
from pyinfra_valkey import DEFAULT_CONFIG, install

install(
    version="9.2.2",
    system_user="valkey",
    system_group="valkey",
    config={
        **DEFAULT_CONFIG,
        "maxmemory": "256mb",
        "maxmemory-policy": "allkeys-lru",
    },
)
```

| Function               | Parameter      | Default            | Description                                                       |
|------------------------|----------------|--------------------|-------------------------------------------------------------------|
| `install`, `uninstall` | `system_user`  | `valkey`           | System user running the service                                   |
| `install`, `uninstall` | `system_group` | `valkey`           | System group running the service                                  |
| `install`              | `version`      | `9.2.2`            | Valkey release version to download                                |
| `install`              | `config`       | `DEFAULT_CONFIG`   | Dict of `directive: value` lines written to `valkey.conf`         |
| `install`              | `packages`     | `DEFAULT_PACKAGES` | Host packages installed with `apt` before Valkey                  |
| `uninstall`            | `purge_data`   | `False`            | Also delete the data directory `/var/lib/valkey`                  |

- Keep `supervised systemd` and `daemonize no` in a custom `config`: the unit runs Valkey as `Type=notify`.

### Host tuning

- Valkey recommends `vm.overcommit_memory = 1` and disabling transparent huge pages. They are kernel-wide settings, so
  this package leaves them to you, for example with pyinfra's `server.sysctl`.

## :heart: Contributing

If you find this project useful here's how you can help, please click the :eye: **Watch** button to avoid missing
notifications about new versions, and give it a :star2: **GitHub Star**!

You can also contribute by:

- Reading the [contributing guide](CONTRIBUTING.md) to set up the project, lint, format and test.
- Sending a [Pull Request](https://github.com/techcode-io/pyinfra-valkey/pulls) with your awesome new features
  and bug fixed.
- Be part of the community and help resolve [Issues](https://github.com/techcode-io/pyinfra-valkey/issues).

## 🧾 License

The `pyinfra-valkey` project is free and open-source software licensed under the Apache-2.0 license.
