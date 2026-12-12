# node_exporter

Debian's `prometheus-node-exporter` on every managed guest, for the Hosts dashboard in Grafana (`roles/grafana`). It listens on `0.0.0.0:9100` (`node_exporter_port`), and UFW lets only Prometheus reach it: `ufw_allow_common` in `inventory/group_vars/all/main.yml` opens the port from grafana-loki on every guest, and grafana-loki also opens it to its own compose network (`prometheus_subnet`), since Prometheus reaches its own host from there.

The nightly deploy skips the controller, so a change here (the first install included) reaches it only with `run apply --limit ansible-controller`. Until then Prometheus shows it down, and `run verify` fails on it, because every guest's verify fetches `http://127.0.0.1:9100/metrics`. Prometheus scrapes each guest at its `ansible_host`, so during a rebuild it follows the new guest; the scrape list changes on grafana-loki's next apply.

It's installed without Recommends: `prometheus-node-exporter-collectors` adds timers that write textfile metrics nothing here reads. unattended-upgrades keeps it updated with the rest of Debian.

The arguments are in `defaults/main.yml`, written to `/etc/default/prometheus-node-exporter`:

- The systemd collector is off. Debian turns it on, but it needs dbus, and `run verify` already lists failed units.
- Filesystems: Debian's list of types to skip, plus NFS, tmpfs and lxcfs. A stat on a hard NFS mount blocks while Holocron is down, and a scrape every 30 seconds would keep the automounts from idling out (`roles/nfs_automount`). Holocron's own fill needs its own exporter.
- Network: Docker's bridges and veths are left out.

In an LXC, memory and CPU come from lxcfs, so they're the container's own. Disk I/O (`/proc/diskstats`) and temperatures are the Proxmox host's, so the dashboard doesn't show them.

## Resources

1. https://github.com/prometheus/node_exporter
1. https://salsa.debian.org/go-team/packages/prometheus-node-exporter
