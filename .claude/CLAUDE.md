# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`pyinfra-valkey` is a [pyinfra](https://pyinfra.com) extension package: it exposes
`install()` / `uninstall()` deploy functions that another pyinfra project imports to manage
[Valkey](https://valkey.io) on a host, instead of copy-pasting task files. It is a sibling of
[`pyinfra-node-exporter`](https://github.com/techcode-io/pyinfra-node-exporter) and shares its
scaffold, tooling, CI/release and test harness — check it before diverging. It follows pyinfra's
`pyinfra_*` extension convention — deploy functions wrapped in `@deploy(...)` from `pyinfra.api`,
taking explicit keyword arguments rather than reading `host.data`, so the caller's inventory model
stays decoupled from this library.

## Commands

Managed with `uv`; a `poethepoet` task runner wraps the common commands (`pyproject.toml`
`[tool.poe.tasks]`):

- `uv sync` — install/update the dev environment
- `uv run poe lint` — lint (`ruff check src`) then type check (`ty check src scripts tests`)
- `uv run poe fmt` — fix import order + format (`ruff check --select I --fix` then `ruff format`)
- `uv run poe test` (or `uv run pytest tests`) — run the test suite
- `uv run pytest tests/e2e/test_tasks.py::test_install_then_uninstall -v` — run the single e2e test
- `uv run poe env:configure` — install pre-commit hooks (ruff-check, ruff-format, LF line endings,
  gitlint) for local development
- `uv run poe project:upgrade` — bump `DEFAULT_VERSION` (in `tasks.py` and the README) to the
  latest upstream Valkey release (`valkey-io/valkey` GitHub releases), via `scripts/project.py`
- `uv run poe release:pre` / `release` / `release:post` — release steps (see "CI and release"),
  meant to run from the release workflows, not locally

Always invoke tools through `uv run <tool>` (or the `poe` tasks above). Do not call
`.venv/bin/<tool>` directly — `uv run` is what keeps the environment synced with `pyproject.toml`/
`uv.lock` before running, so a stale `.venv` doesn't silently mask dependency changes.

## Architecture

Source lives under `src/pyinfra_valkey/` (src layout, `uv_build` backend):

- **`tasks.py`** — the two public deploy functions, `install()` and `uninstall()`. `install()` is
  idempotent and does everything in one call: installs the host packages (`DEFAULT_PACKAGES`, via
  `apt`), creates the system user/group and `/etc/valkey` + `/var/lib/valkey`, downloads and
  installs the release binaries (only when needed — see below), renders `valkey.conf` and the
  systemd unit from bundled Jinja templates, and enables/starts the service. `uninstall()` reverses
  it, but keeps `/var/lib/valkey` unless `purge_data=True` (it's a datastore — deleting data must be
  opt-in) and leaves the apt packages alone (they're shared system packages).
  Deliberately *not* split into separate install/configure steps, same as node-exporter.
- **Restarts are conditional**, unlike node-exporter (which restarts on every run): the restart
  operation is gated with `_if=` on the version having changed or the config/unit templates'
  `did_change()`. A no-op re-run must not bounce the datastore; the e2e test checks the MainPID.
- **`facts.py`** — `ValkeyVersion`, a pyinfra `FactBase` that runs `valkey-server --version`
  (`Valkey server v=9.2.2 sha=...`) and parses the version, gated by `requires_command` so it
  returns `None` cleanly when the binary isn't present yet. Also owns `BINARY_DIR` /
  `SERVER_BINARY_PATH`, imported by `tasks.py` (not the other way — keep `facts.py` free of
  `tasks.py` imports to avoid a circular import).
- **`templates/`** — `valkey.conf.j2` (one `key value` line per `config` item) and
  `valkey.service.j2` (`Type=notify`, so the config must keep `supervised systemd` /
  `daemonize no`), resolved via `importlib.resources.files("pyinfra_valkey")` (not a
  `__file__`-relative path) so it works both editable and installed as a wheel.
- **`__init__.py`** — re-exports the public surface: `install`, `uninstall`, `ValkeyVersion`, and
  the `DEFAULT_*` constants.

### Where the binaries come from, and the host dependencies

- Valkey attaches **no binaries to its GitHub releases**. Official builds are at
  `https://download.valkey.io/releases/valkey-<ver>-<jammy|noble>-<x86_64|arm64>.tar.gz`, each with
  a `.sha256` file; `install()` downloads both and runs `sha256sum -c` before unpacking.
- **Always the `jammy` build** (`BUILD_DISTRO`): it needs glibc ≥ 2.34, so it runs on Debian 12/13
  and Ubuntu 22.04/24.04. The `noble` build needs glibc 2.38 and fails on Debian 12 (2.36).
- Arch comes from pyinfra's `server.Arch` fact (`x86_64`/`amd64` → `x86_64`,
  `aarch64`/`arm64` → `arm64`); anything else raises `ValueError`.
- `valkey-server` links `libssl.so.3`, `libcrypto.so.3` and `libsystemd.so.0` (check with
  `readelf -d`). `DEFAULT_PACKAGES` covers them: `openssl` (depends on `libssl3` or `libssl3t64`,
  whichever the distro ships — don't name the lib package directly, it was renamed by the t64
  transition), `libsystemd0`, plus `curl` + `ca-certificates` (pyinfra's `files.download` needs
  `curl` or `wget` on the host) and `tar` + `gzip`. Only Debian/Ubuntu (`apt`) hosts are supported.
- Kernel tuning Valkey recommends (`vm.overcommit_memory=1`, THP off) is left to the caller: it's
  host-wide, and setting it from the privileged test container would change the CI host's kernel.

## Testing

`tests/e2e/` runs the deploy functions against a **real systemd** container via pyinfra's native
`@podman` connector (not `@docker` — podman is what's available/aliased in this environment;
`pyinfra @podman/<container>` works because pyinfra ships a `PodmanConnector`). This is necessary
because the whole point of `install()`/`uninstall()` is systemd unit management, which a bare
Docker container can't exercise.

- `tests/fixtures/systemd/Containerfile` builds a minimal systemd-enabled Debian 12 image with
  **no curl, ca-certificates or openssl** — on purpose, so the test proves `install()` brings its
  own dependencies (node-exporter's image pre-installs curl, which hides that). Don't add them.
- `tests/e2e/conftest.py`'s `systemd_container` fixture builds that image, starts a
  `--privileged --cgroupns=host` container with `/sys/fs/cgroup` mounted, polls
  `systemctl is-system-running` until ready, and yields the container name; the whole module
  auto-skips (with a clear reason) if `podman` isn't installed or its machine/socket isn't
  reachable.
- `tests/e2e/test_tasks.py` invokes the real `pyinfra` CLI (via `run_pyinfra()`, a subprocess
  helper) against `@podman/<container>` running `tests/fixtures/tasks_*.py`, then asserts
  on-disk/systemd state and talks to the server with `valkey-cli` via `podman exec`.
- Valkey ships native `arm64` builds, so there is no emulation caveat: every assertion runs on
  both `x86_64` and `arm64` hosts.

CI (`.github/workflows/ci.yml`) installs `podman` via `apt-get` in the test job for exactly
this reason — skip that step and the e2e test still "passes" by doing nothing.

On macOS, a stopped podman machine (`podman machine start`) looks identical to podman being
absent — `_podman_available()` returns `False` either way and the module just skips.

`subprocess.run` calls where `check=` is supplied dynamically through `**kwargs` (see
`direct_bind()` in `tests/e2e/conftest.py`) need `# noqa: PLW1510` — ruff can't verify it
statically.

## CI and release

The CI/release layout is copied from [`proclet`](https://github.com/techcode-io/proclet) — check
it before changing these workflows or `scripts/release.py` (keep the two scripts diffable).

- `.github/workflows/ci.yml`: push to `main`, PRs and `workflow_call`; three chained jobs: `lint`,
  `test` (ubuntu × Python 3.12–3.15, installs podman) and `build` (`uv build`, uploads the `dist`
  artifact). Every job uses `uv sync --locked`; `actions/*` and
  `techcode-io/github-actions/*` are trusted and referenced by tag (`@v7`, `@setup-uv/v1`) so
  they update without pin bumps; any other third-party action stays pinned by SHA.
- Releases are cut by manually dispatching two workflows on `main`, each running a `poe` task of
  `scripts/release.py` (runs `git`, `uv` and `gh` through `proclet`, a dev dependency):
  1. `pre-release.yml` (input: `X.Y.Z`) runs `release:pre`: refuses an empty `## [Unreleased]`
     changelog section, moves its entries under `## [X.Y.Z] - <today>`, updates the link
     references, sets the version with `uv version` (keeps `uv.lock` in sync) and opens a PR from
     `feat/pre-release-vX.Y.Z`. Merge it before going on.
  2. `release.yml` (input: next version, `X.Y.Z-dev`) runs CI through `workflow_call`, tags the
     version, creates the GitHub release from its changelog entries, publishes `dist` to PyPI via
     trusted publishing (OIDC, GitHub environment `pypi`; the `publish` job must stay in
     `release.yml`, the publisher is bound to that file), then `release:post` opens a PR from
     `feat/post-release-vX.Y.Z-dev` setting the next version. Merge it too.
- `pyproject.toml`'s `version` is `X.Y.Z.dev0` between releases (`uv version` normalizes `-dev`).
- PRs opened with the workflow `GITHUB_TOKEN` (release PRs, Dependabot++) don't trigger `ci.yml`;
  `release.yml` runs CI itself before publishing.
- `CHANGELOG.md` (Keep a Changelog): add user-facing changes under `## [Unreleased]` as they land;
  the release script stamps the version and date.

## Conventions

- README/`.github/` scaffolding (badges, section layout, issue/PR templates, `dependabot.yml`,
  `labels.yml`, the CI shape) is deliberately copied from sibling `techcode-io` repos (`ignity`,
  `temply`) — check those before inventing new structure or wording.
- Commit titles must satisfy `.gitlint`: `type: subject` where type is one of
  `build|ci|docs|feat|fix|perf|refactor|test|chore|release`, 5-80 chars total; enforced by the
  commit-msg pre-commit hook.
