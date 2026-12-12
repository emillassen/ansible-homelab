# grafana

Grafana in Docker Compose, image pinned in `defaults/main.yml` (Renovate updates it). It runs as uid 1000 (emil) on 3000, served by Caddy as `grafana.hjem.sh`; DOCKER-USER lets only Caddy reach 3000.

`data/` (grafana.db with users, dashboards and data sources; plugins) is data: `run migrate` copies it with the old Grafana stopped, and the new one stays stopped until it's there. The pinned version can't be older than the one that last wrote `grafana.db`.

Dashboards in `files/dashboards/` (listed in `grafana_dashboards`) are provisioned into the Homelab folder through `files/provisioning/dashboards/homelab.yml`. They're read-only in the UI: edit the JSON here, and Grafana picks up the change within 30 seconds of the apply. Removing a file from the list doesn't delete it on the VM. Dashboards made in the UI stay in `grafana.db`.

- **Container logs** (`container-logs.json`): log volume, error and warning counts per host and container, and a log panel, from the labels the Loki driver sets (`host`, `compose_project`, `container_name`; `roles/docker_host`). Error and warning counts match words in the line, so they're a rough signal. The syslog streams (`job="unifi"`, `job="holocron"`) and this VM's own containers (json-file) aren't in it.

## Resources

1. https://grafana.com/docs/grafana/latest/setup-grafana/installation/docker/
1. https://grafana.com/docs/grafana/latest/administration/provisioning/#dashboards
