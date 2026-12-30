# docker_host

Docker from Docker's apt repo (key in `files/`), updated by unattended-upgrades, with the Compose plugin and `nfs-common`. Containers log to Loki through the Loki Docker driver (a plugin, pinned in `defaults/main.yml`):

- `mode: non-blocking`: a slow or unreachable Loki drops log lines instead of stalling the containers.
- `keep-file: true` with `max-size: 10m` and `max-file: 3`: `docker logs` still works and the local copy stays small.
- Two retries with a one-second timeout.

Hosts with `docker_loki_default: false` use `json-file` instead (the Loki VM itself). A change to `daemon.json` restarts Docker; running containers keep their old log settings until they're recreated (`docker compose up -d --force-recreate`).

`docker_user_filter` (in a host's vars) limits each published port (TCP, or UDP with `proto: udp`) to a list of sources, through Docker's DOCKER-USER chain. A drop-in (`docker.service.d/user-filter.conf`) loads the rules before Docker starts, so containers that start at boot are never reachable unfiltered, and Docker doesn't start if they fail to load; `docker-user-filter.service` loads them again after every Docker start. UFW can't do this: Docker's published ports skip the INPUT chain. Every published port is either in `docker_user_filter` or, if it really is for the whole LAN, in `docker_published_open`; `run verify` fails on a port in neither, and on a filtered port whose DROP rule is missing (DOCKER-USER exists only with Docker's iptables backend, so a switch to the nftables backend would show up there). Published ports are bound to `0.0.0.0` in the compose files, so IPv6 doesn't reach them.

`docker-image-prune.timer` removes every image no container uses, running or stopped, on Sundays at 14:00, so old images don't pile up after Renovate bumps. A rollback pulls its image again. It runs clear of the backup, the night's apt runs and deploy, and PBS's jobs: an image pulled but not yet started would be removed. A failed run shows up in `run verify` as a failed unit.

`rpcbind` (pulled in by `nfs-common`) is stopped and masked: the shares are NFS 4.2 (`nfs_automount`), which doesn't use it, and it would otherwise listen on port 111.

## Postgres majors

`tasks/postgres_major.yml` moves a Compose project's Postgres to a new major by dump and restore; Miniflux and Paperless include it after writing their compose files. The official image keeps each major in its own directory in the volume (`<major>/docker`), and won't start a new major while an older one is in the volume. It dumps from the still-running old container, moves the old directory out of the mount to `postgres-<old>` next to `_data`, starts the new major, restores, and writes `.postgres-<major>` in the project directory. `postgres-<old>` is the way back: stop the project, move it back to `_data/<old>`, move `_data/<new>` out of the volume (and `postgres-upgrade.dump` with its `.from` out of the project, if an interrupted upgrade left them), and put the old tag back. Delete it by hand once the new major has run fine. An older major in the volume always means an upgrade is pending (`.postgres-<major>` is only a record), so bumping again after a rollback dumps and restores again; with both majors in the volume, the role stops until the new one is moved out. An interrupted upgrade resumes on the next apply: the apps are stopped again, and the dump (`postgres-upgrade.dump`, with the major it's from in `.from`) is taken again while the old cluster is still in the mount, and kept once the cluster has moved out. If the old cluster is still in the mount but its Postgres doesn't answer, the role stops instead of restoring a dump that may be stale: start the old Postgres and apply again. A dump is only restored into a newer major than the one in its `.from`, and only if the volume holds no cluster newer than it; any other dump stops the role until it's moved out. So does a restored install (`docker_host_pg_restored`, Miniflux) whose volume has no cluster it can use and no dump, instead of starting an empty database.

## Resources

1. https://docs.docker.com/engine/install/ubuntu/
1. https://grafana.com/docs/loki/latest/send-data/docker-driver/configuration/
