# grafana

Grafana in Docker Compose, image pinned in `defaults/main.yml` (Renovate updates it). It runs as uid 1000 (emil) on 3000, served by Caddy as `grafana.hjem.sh`; DOCKER-USER lets only Caddy reach 3000.

`data/` (grafana.db with users, dashboards and data sources; plugins) is data: `run migrate` copies it with the old Grafana stopped, and the new one stays stopped until it's there. The pinned version can't be older than the one that last wrote `grafana.db`.

Prometheus (`prom/prometheus`, pinned in `defaults/main.yml`) runs in the same compose project with no published port; Grafana reads it as `http://prometheus:9090`, through the data source provisioned from `files/provisioning/datasources/prometheus.yml` (read-only in the UI). The Loki data source is in `grafana.db`. Both containers sit on the `metrics` network, pinned to `prometheus_subnet` (host vars) so UFW can let Prometheus reach this VM's own node_exporter. Every 30 seconds it scrapes node_exporter on every managed guest (`roles/node_exporter`; the targets come from the inventory, so a new guest is added on the next apply), Loki through `https://loki.hjem.sh/metrics` and itself. With `vault_pve_exporter_token` in the vault, `prometheus-pve-exporter` (pinned in `defaults/main.yml`) runs on the same network and Prometheus scrapes pve through it: pve, its storage and every guest as Proxmox sees them. It uses the read-only `monitoring@pve` token (README, "Proxmox host: monitoring token for Prometheus") and trusts pve's certificate through `files/pve-root-ca.pem`. Without the secret neither the container nor the scrape job exists. ZFS pool health, SMART and temperatures aren't in pve's API. `prometheus/data/` keeps 30 days or 3 GB, whichever comes first, and isn't copied on a rebuild: Prometheus starts with no history, like Loki.

Dashboards in `files/dashboards/` (listed in `grafana_dashboards`) are provisioned into the Homelab folder through `files/provisioning/dashboards/homelab.yml`. They're read-only in the UI: edit the JSON here, and Grafana picks up the change within 30 seconds of the apply. Removing a file from the list doesn't delete it on the VM. Dashboards made in the UI stay in `grafana.db`.

- **Container logs** (`container-logs.json`): log volume, error and warning counts per host and container, and a log panel, from the labels the Loki driver sets (`host`, `compose_project`, `container_name`; `roles/docker_host`). Error and warning counts match words in the line, so they're a rough signal. The syslog streams (`job="unifi"`, `job="holocron"`) and this VM's own containers (json-file) aren't in it.
- **Hosts** (`hosts.json`): which guests answer, memory and disk now (fullest first), and CPU, memory, network and disk fill over time per guest, from node_exporter; and Loki's ingestion and discarded lines. Memory leaves out page cache, unlike Proxmox's VM numbers. Graphs only: alerts stay in Gatus and Pushover.
- **Proxmox** (`proxmox.json`): whether pve's API answers, host memory, CPU and the memory allocated to running guests, storage fill (a full `local-zfs` stops every guest on it), guests no backup job covers, and each guest's memory and CPU against its own allocation, which replaces the RRD check after a resize. Empty until `vault_pve_exporter_token` is set.

## Resources

1. https://grafana.com/docs/grafana/latest/setup-grafana/installation/docker/
1. https://grafana.com/docs/grafana/latest/administration/provisioning/#dashboards
1. https://grafana.com/docs/grafana/latest/administration/provisioning/#data-sources
1. https://prometheus.io/docs/prometheus/latest/configuration/configuration/
1. https://prometheus.io/docs/prometheus/latest/storage/#operational-aspects
1. https://github.com/prometheus-pve/prometheus-pve-exporter
