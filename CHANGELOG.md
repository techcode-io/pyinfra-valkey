# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `install()`: an idempotent pyinfra deploy function installing the host dependencies, the
  system user/group, the official Valkey release binaries (checksum verified), the configuration
  and the systemd unit, then enabling and starting the service.
- `config` to write `valkey.conf` directives, defaulting to `DEFAULT_CONFIG`.
- `packages` to choose the host packages installed with `apt`, defaulting to `DEFAULT_PACKAGES`.
- `ValkeyVersion`, a pyinfra fact reading the installed version, so `install()` skips the
  download when it already matches.
- The service restarts only when its binary, configuration or unit changed.
- `uninstall()`: stops and disables the service, then removes the unit file, binaries,
  configuration, user and group; `purge_data=True` also deletes `/var/lib/valkey`.
- Support for Python 3.12 to 3.15, managing Debian 12/13 and Ubuntu 22.04/24.04 hosts on
  `x86_64` and `arm64`.

[Unreleased]: https://github.com/techcode-io/pyinfra-valkey/commits/main
