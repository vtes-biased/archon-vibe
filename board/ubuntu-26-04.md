# Ubuntu 26.04 on production

Doc-impact: `docs/dev.md` (deployment: the release, the rehearsal recipe, the
`.python-version` rule); `docs/hazards.md` only if the rehearsal finds a new trap.

## Settled at intake

- **PostgreSQL stays on 17.** PGDG publishes `resolute-pgdg` with 17, and
  `setup.py` already keeps the unversioned `postgresql` package out, so Ubuntu's
  default 18 never lands. A move to 18 is a separate line, fleet-wide through
  server-setup, on its own merits (18's async I/O against the slow volume), never
  folded into this window.
- **Beta's packages are left alone.** Its system belongs to server-setup, and
  Python comes from uv on both boxes, never the distro interpreter. 26.04's
  default Python is 3.14, which `.python-version` already holds.
- Fluent Bit publishes `ubuntu/resolute`; Grafana's repo is codename-free.

## Traps to rehearse

1. `do-release-upgrade` disables third-party sources (PGDG, Fluent Bit, Grafana);
   `setup-prod` must re-point and re-enable them on `resolute`.
2. Over ssh the upgrader starts a fallback sshd on port 1022, which the firewall
   closes: run it in a session that survives a dropped connection, or from the
   provider console. Find out whether the provider can snapshot the VPS for a
   rollback before the window.
3. After the upgrade, `pg_lsclusters` shows the 17 cluster alone; a second one is
   dropped with `pg_dropcluster` ([hazards](../docs/hazards.md)).
4. The OrbStack rehearsal covers apt and the database, not the kernel: setup play
   on a fresh 24.04 machine, a production backup restored, `do-release-upgrade`,
   setup again, deploy, smoke test.
