# miniflux

Miniflux and its Postgres in Docker Compose, images pinned in `defaults/main.yml` (Renovate updates them). The web UI is on 80; Caddy serves it as `miniflux.hjem.sh`, and `TRUSTED_REVERSE_PROXY_NETWORKS` trusts only Caddy. Logs go to Loki through the Docker driver (`docker_host`).

The database password is `vault_miniflux_db_password`, written to `.env` (0600). Postgres only reads it when it creates the database, so changing it in the vault later locks Miniflux out until the database's password is changed too.

The database is data: `run migrate` dumps it on the old VM with Miniflux stopped (`pg_dump --format=custom`) and restores it into the new Postgres, which runs empty until then. Miniflux starts once `.migrated` is written after the restore. A `run migrate` again after that only finishes (starts Miniflux) and doesn't restore over it, so a run cut off later, in Linkding's import on the same guest, can simply be run again; delete `.migrated` to restore again. Users, feeds, entries and settings all come with it, so there is no `CREATE_ADMIN`.

A Postgres major waits for approval on the dependency dashboard; the next apply then dumps and restores it (`roles/docker_host`, "Postgres majors"). The old cluster stays in `/var/lib/docker/volumes/miniflux_miniflux-db/postgres-<old>` until you delete it. To go back, stop the project, move it back to `_data/<old>`, move `_data/<new>` out of the volume, and put the old tag back.

## Resources

1. https://miniflux.app/docs/docker.html
1. https://miniflux.app/docs/configuration.html
