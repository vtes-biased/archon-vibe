from io import StringIO
from pathlib import Path

import server_setup as s
from pyinfra import host, logger
from pyinfra.facts.files import File
from pyinfra.facts.server import LinuxDistribution
from pyinfra.operations import apt, files, server, systemd
from pyinfra.operations.util import any_changed
from server_setup.secrets import load, put_secret

# prod only: beta's box belongs to the server-setup fleet
HERE = Path(__file__).resolve().parent
secrets = load(str(HERE / f"secrets/{host.data.stage}.sops.yaml"))

s.packages(postgres_version="17")
# it depends on PGDG's newest major: an upgrade would install it beside 17. Not
# postgresql-client: postgresql-client-17 provides that name, so pyinfra removes it on every run
apt.packages(name="No unversioned postgresql", packages=["postgresql"], present=False)
s.services(journal_max_use="256M", journal_max_age="1month", fail2ban=False)
s.nginx()
s.ssh()
s.firewall()
s.swap()
io_accounting = files.put(
    name="Per-unit I/O accounting",
    src=StringIO("[Manager]\nDefaultIOAccounting=yes\n"),
    dest="/etc/systemd/system.conf.d/io-accounting.conf",
    mode="644",
)
server.shell(
    name="Re-execute systemd for I/O accounting",
    commands=["systemctl daemon-reexec"],
    _if=io_accounting.did_change,
)
read_ahead = files.put(
    name="1 MB read-ahead on the data volume",
    src=StringIO(
        'ACTION=="add|change", SUBSYSTEM=="block", KERNEL=="xvda", '
        'ATTR{queue/read_ahead_kb}="1024"\n'
    ),
    dest="/etc/udev/rules.d/60-read-ahead.rules",
    mode="644",
)
server.shell(
    name="Apply the read-ahead rule",
    commands=[
        "udevadm control --reload",
        "udevadm trigger --action=change --sysname-match=xvda --settle",
    ],
    _if=read_ahead.did_change,
)
s.postgres_config(
    settings={
        "shared_buffers": "96MB",
        "max_connections": "20",
        "effective_cache_size": "384MB",
        "synchronous_commit": "off",
    }
)
s.postgres_backups(
    access_key=secrets["remote_backup_access_key"],
    secret_key=secrets["remote_backup_secret_key"],
    restic_password=secrets["remote_backup_restic_password"],
    healthcheck_url=secrets["db_backup_healthcheck_url"],
    check_healthcheck_url=secrets["db_backup_check_healthcheck_url"],
    bucket="archon-db-backups",
)

# --- Logs and metrics to the VEKN Grafana Cloud stack, with Alloy's labels

key = files.download(
    name="Fluent Bit apt key",
    src="https://packages.fluentbit.io/fluentbit.key",
    dest="/etc/apt/keyrings/fluentbit.asc",
    mode="644",
)
codename = host.get_fact(LinuxDistribution)["release_meta"]["VERSION_CODENAME"]
repo = files.put(
    name="Fluent Bit apt repo",
    src=StringIO(
        "deb [signed-by=/etc/apt/keyrings/fluentbit.asc] "
        f"https://packages.fluentbit.io/ubuntu/{codename} {codename} main\n"
    ),
    dest="/etc/apt/sources.list.d/fluent-bit.list",
    mode="644",
)
apt.update(name="Refresh apt for Fluent Bit", _if=any_changed(key, repo))
apt.packages(name="Fluent Bit", packages=["fluent-bit"])
files.directory(name="Fluent Bit state", path="/var/lib/fluent-bit", mode="700")
files.directory(
    name="Fluent Bit textfile metrics", path="/var/lib/fluent-bit/textfile", mode="700"
)
fluent_bit = [
    files.template(
        name="Fluent Bit config",
        src=str(HERE / "templates/fluent-bit.conf.j2"),
        dest="/etc/fluent-bit/fluent-bit.conf",
        mode="644",
        loki_host="logs-prod-012.grafana.net",
        loki_user="1798381",
        prometheus_host="prometheus-prod-65-prod-eu-west-2.grafana.net",
        prometheus_user="3605422",
        host_name=host.name,
    ),
    files.put(
        name="Journal level mapping",
        src=str(HERE / "templates/journal.lua"),
        dest="/etc/fluent-bit/journal.lua",
        mode="644",
    ),
    put_secret(
        "Loki token",
        f"GC_LOKI_PASSWORD={secrets['grafana_cloud_loki_password']}\n",
        "/etc/fluent-bit/secrets.env",
    ),
]
unit_override = files.put(
    name="Fluent Bit token and memory cap",
    src=StringIO(
        "[Service]\nEnvironmentFile=/etc/fluent-bit/secrets.env\nMemoryMax=40M\n"
    ),
    dest="/etc/systemd/system/fluent-bit.service.d/override.conf",
    mode="644",
)
systemd.daemon_reload(name="Reload units for Fluent Bit", _if=unit_override.did_change)
systemd.service(name="fluent-bit", service="fluent-bit", running=True, enabled=True)
systemd.service(
    name="Restart fluent-bit",
    service="fluent-bit",
    restarted=True,
    _if=any_changed(unit_override, *fluent_bit),
)

units_metrics = [
    files.put(
        name="Unit metrics script",
        src=str(HERE / "templates/unit-metrics.sh"),
        dest="/usr/local/lib/fluent-bit-units.sh",
        mode="755",
    ),
    files.put(
        name="Unit metrics service",
        src=StringIO(
            "[Unit]\nDescription=Host pressure and per-unit resources for Fluent Bit\n\n"
            "[Service]\nExecStart=/usr/local/lib/fluent-bit-units.sh\nRestart=always\n"
            "MemoryMax=10M\nNoNewPrivileges=true\nProtectSystem=strict\n"
            "ProtectHome=true\nReadWritePaths=/var/lib/fluent-bit/textfile\n\n"
            "[Install]\nWantedBy=multi-user.target\n"
        ),
        dest="/etc/systemd/system/fluent-bit-units.service",
        mode="644",
    ),
]
systemd.daemon_reload(
    name="Reload units for unit metrics", _if=units_metrics[1].did_change
)
systemd.service(
    name="fluent-bit-units", service="fluent-bit-units", running=True, enabled=True
)
systemd.service(
    name="Restart fluent-bit-units",
    service="fluent-bit-units",
    restarted=True,
    _if=any_changed(*units_metrics),
)

if host.get_fact(File, path="/var/run/reboot-required"):
    logger.warning(f"{host.name}: REBOOT REQUIRED for a kernel or system update")
