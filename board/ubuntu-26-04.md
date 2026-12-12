# Ubuntu 26.04 on production

Doc-impact: `docs/dev.md` (deployment: the release, the rehearsal recipe, the
`.python-version` rule); `docs/hazards.md` only if the rehearsal finds a new trap.
Left for the window: `docs/dev.md`'s deployment section naming 26.04.

## Settled at intake

- **PostgreSQL stays on 17.** PGDG publishes `resolute-pgdg` with 17, and
  `setup.py` already keeps the unversioned `postgresql` package out, so Ubuntu's
  default 18 never lands. A move to 18 is a separate line, fleet-wide through
  server-setup, on its own merits (18's async I/O against the slow volume), never
  folded into this window.
- **Beta's packages are left alone.** Its system belongs to server-setup, and
  Python comes from uv on both boxes, never the distro interpreter. 26.04's
  default Python is 3.14, which `.python-version` already holds.

## Rehearsed (2026-12-12, 24.04.5 → 26.04.1, amd64)

- The upgrader leaves `pgdg.sources` on `noble-pgdg` with `Enabled: no`, and
  renames the one-line `fluent-bit.list` to `fluent-bit.list.disabled`, commented
  out. `setup-prod` rewrites both on `resolute`; the `.disabled` file is debris to
  delete.
- One cluster, 17, before and after: Ubuntu's 18 never comes in. `setup-prod`
  moves 17 from the `pgdg24.04` build to `pgdg26.04`, restarting it.
- nginx goes 1.24 → 1.28: the vhosts still load, but only `deploy-prod` rewrites
  them to `http2 on;`. The window is setup **and** deploy.
- `sudo` becomes `sudo-rs` and coreutils the Rust rewrite; pyinfra, the setup and
  the deploy all ran through them unchanged.
- `setup.py` reported a removal of `postgresql-client` on every run, 24.04
  included (`postgresql-client-17` provides the name): dropped from the guard, so a
  re-run is clean.

## The window (the owner's hand)

Before, read-only, any time:

```sh
ssh archon.vekn.net 'systemctl is-active systemd-resolved; do-release-upgrade -c; pg_lsclusters; df -h /'
```

`systemd-resolved` must be active: 26.04's netplan makes the boot's network
wait depend on it. Find out whether the provider can snapshot the VPS.

In the window:

1. Snapshot the VPS, if the provider can.
2. `ssh archon.vekn.net`, `sudo tmux`, `sudo do-release-upgrade`. Over ssh it
   offers a fallback sshd on 1022 the firewall closes: tmux is what survives a
   drop (`ssh` back in, `sudo tmux attach`). Keep the local version of every
   modified config file: setup rewrites what it owns. Reboot when it asks.
3. `sudo rm /etc/apt/sources.list.d/fluent-bit.list.disabled`
4. From the laptop: `mise run setup-prod`, then `mise run deploy-prod`, then
   `FORCE=1 mise run reboot-prod`.
5. `mise run setup-prod` again shows nothing to change; `pg_lsclusters` shows 17
   alone; the app and the public API serve real data.
