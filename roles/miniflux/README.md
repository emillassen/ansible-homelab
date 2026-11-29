# miniflux

Miniflux and its Postgres in Docker Compose, images pinned in `defaults/main.yml` (Renovate updates them). The web UI is on 80; Caddy serves it as `miniflux.hjem.sh`, and `TRUSTED_REVERSE_PROXY_NETWORKS` trusts only Caddy. Logs go to Loki through the Docker driver (`docker_host`).

The database password is `vault_miniflux_db_password`, written to `.env` (0600). Postgres only reads it when it creates the database, so changing it in the vault later locks Miniflux out until the database's password is changed too.

The database is data: `run migrate` dumps it on the old VM with Miniflux stopped (`pg_dump --format=custom`) and restores it into the new Postgres, which runs empty until then. Miniflux starts once `.migrated` is written after the restore. Users, feeds, entries and settings all come with it, so there is no `CREATE_ADMIN`.

A Postgres major bump needs a dump and restore; Renovate holds majors for approval on the dependency dashboard. The next apply does it (`docker_host/tasks/postgres_major.yml`): it stops Miniflux, dumps the old cluster, moves it out of the mount, starts the new major on an empty one and restores into it, then writes `.postgres-<major>`. The old cluster is kept in `/var/lib/docker/volumes/miniflux_miniflux-db/postgres-18`: to go back, stop the project, move it back to `_data/18` and put the old tag back. Once the new one has run fine for a while, delete it by hand:

```sh
sudo rm -rf /var/lib/docker/volumes/miniflux_miniflux-db/postgres-18
```

## Resources

1. https://miniflux.app/docs/docker.html
1. https://miniflux.app/docs/configuration.html
