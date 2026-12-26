# paperless

**Turned off since 2026-12-26: it wasn't used.** The VM (214) is kept, stopped and with `onboot` off, and nothing here deploys, checks or updates it. To bring it back:

1. Revert the commit that turned it off ("paperless: turn it off"): the inventory, `site.yml`, Caddy, Gatus, Homepage and Renovate. Merge and `sync`.
1. On the Proxmox host: `qm set 214 --onboot 1 && qm start 214`.
1. `run apply --limit paperless`, then `run apply --limit caddy,gatus,homepage,grafana-loki`.

Paperless-ngx with Postgres, Valkey, Gotenberg and Tika in Docker Compose, images pinned in `defaults/main.yml` (Renovate updates them). A Postgres major waits for approval and is dumped and restored on the next apply (`roles/docker_host`, "Postgres majors"); the old cluster stays in `/var/lib/docker/volumes/paperless_pgdata/postgres-<old>` until you delete it. The web UI is on 8000; Caddy serves it as `paperless.hjem.sh`, and `PAPERLESS_TRUSTED_PROXIES` trusts its `X-Forwarded-For`, so DOCKER-USER lets only Caddy reach 8000. Logs go to Loki through the Docker driver (`docker_host`).

The database password and `PAPERLESS_SECRET_KEY` are `vault_paperless_db_password` and `vault_paperless_secret_key`, written to `.env` (0600). Postgres only reads the password when it creates the database, so changing it in the vault later locks Paperless out until the database's password is changed too.

The 2026 rebuild started empty (the old VM had no documents), so there is no `run migrate`. Documents, the database and the search index live in the `media`, `pgdata` and `data` volumes; `consume/` and `export/` are bind mounts in the project directory.

## Off-site export

`paperless-export.timer` runs `document_exporter --delete` into `export/` at 22:30, then copies `export/` with rsync to `/mnt/backups/paperless` on Holocron's `backups` share. Duplicacy sends that share to B2 at 00:00 (homelab `docs/Holocron/containers/duplicacy.md`). A failed run is a failed unit, which `run verify` reports. To restore, copy the export back and run `document_importer` on an empty install.

## By hand, once

On Holocron, before the first export: `mkdir /mnt/user/backups/paperless && chown 1000:1000 /mnt/user/backups/paperless`.

The superuser is `vault_paperless_admin_user` with `vault_paperless_admin_password`, which Paperless creates at start when no user by that name exists, so a fresh install has no sign-up window. Paperless never changes an existing user's password from it: change it in the web UI, then in the vault to match. Sign-up stays closed (`PAPERLESS_ACCOUNT_ALLOW_SIGNUPS` at its default, off).

## Resources

1. https://docs.paperless-ngx.com/setup/#docker
1. https://github.com/paperless-ngx/paperless-ngx/blob/main/docker/compose/docker-compose.postgres-tika.yml
1. https://docs.paperless-ngx.com/configuration/
1. https://docs.paperless-ngx.com/administration/#exporter
