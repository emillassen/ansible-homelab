# loki

Loki in Docker Compose, image pinned in `defaults/main.yml` (Renovate updates it), config from `templates/config.yml.j2`. It listens on 3100 and is pushed to through Caddy (`loki.hjem.sh`): the Loki driver on every Docker VM but this one and Nextcloud sends there. DOCKER-USER lets only Caddy reach 3100 (`docker_user_filter` in the host's vars).

`data/` (owned by 10001, the image's user) isn't copied on a rebuild: Loki starts with no history. Logs are kept for 90 days (`retention_period` in the config); the compactor deletes older ones. The disk is 32 GB.

Alloy (`grafana/alloy`, pinned in `defaults/main.yml`) listens on 1514/udp for the UCG-Fiber's syslog and pushes it into Loki with `job="unifi"`. Lines are stored as received (`syslog_format = "raw"`, experimental, hence `--stability.level=experimental`): UniFi sends CEF, which the RFC parsers drop. DOCKER-USER lets only the gateway (`192.168.1.1`) reach 1514/udp. The gateway sends there through its remote syslog setting (server `192.168.1.118`, port `1514`); see the homelab repo's `docs/unifi/unifi.md`. Query in Grafana with `{job="unifi"}`.

To remove it: turn the gateway's syslog off first, then `docker compose rm -sf alloy` on the VM, and only then drop the service, its config and the `1514` filter entry here; apply and check with `run verify` that the binding is gone.

The VM itself logs to json-file (`docker_loki_default: false`), so Loki never logs to itself through Caddy.

## Resources

1. https://grafana.com/docs/loki/latest/setup/install/docker/
1. https://grafana.com/docs/loki/latest/configure/
1. https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.syslog/
