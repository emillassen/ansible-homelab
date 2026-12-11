# loki

Loki in Docker Compose, image pinned in `defaults/main.yml` (Renovate updates it), config from `templates/config.yml.j2`. It listens on 3100 and is pushed to through Caddy (`loki.hjem.sh`): the Loki driver on every Docker VM but this one and Nextcloud sends there. DOCKER-USER lets only Caddy reach 3100 (`docker_user_filter` in the host's vars). Caddy takes pushes only from those VMs, `/ready` only from Gatus, and anything from this VM (Grafana); it drops the rest (`roles/caddy/templates/Caddyfile.j2`); Grafana's Loki data source is `https://loki.hjem.sh`.

`data/` (owned by 10001, the image's user) isn't copied on a rebuild: Loki starts with no history. Logs are kept for 90 days (`retention_period` in the config); the compactor deletes older ones. The disk is 32 GB.

Alloy (`grafana/alloy`, pinned in `defaults/main.yml`) receives syslog over UDP and pushes it into Loki, one port per sender (`loki_alloy_syslog_sources`), each only reachable from that sender (`docker_user_filter` in the host's vars):

| Sender    | Port     | Labels                                | Set on the sender                                                                       |
| --------- | -------- | ------------------------------------- | --------------------------------------------------------------------------------------- |
| UCG-Fiber | 1514/udp | `job="unifi"`, `source="ucg-fiber"`   | remote syslog, server `192.168.1.118`, port `1514` (homelab repo `docs/unifi/unifi.md`) |
| Holocron  | 1515/udp | `job="holocron"`, `source="holocron"` | Settings → Syslog Server → Remote syslog server `192.168.1.118`, `1515`, UDP            |

Lines are stored as received (`syslog_format = "raw"`, experimental, hence `--stability.level=experimental`): UniFi sends CEF, which the RFC parsers drop. Query in Grafana with `{job="unifi"}` or `{job="holocron"}`. Holocron's log is here so it outlives Holocron: its own copy is on the same machine.

To remove a sender: turn its syslog off first, then drop its entry from `loki_alloy_syslog_sources` and its filter entry here, apply, and check with `run verify` that the binding is gone. To remove Alloy altogether, `docker compose rm -sf alloy` on the VM before dropping the service and its config.

The VM itself logs to json-file (`docker_loki_default: false`), so Loki never logs to itself through Caddy.

## Resources

1. https://grafana.com/docs/loki/latest/setup/install/docker/
1. https://grafana.com/docs/loki/latest/configure/
1. https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.syslog/
