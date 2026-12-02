# Homelab: what's open

The rebuild is done (2026-11-26): all 21 guests built by Ansible, backed up to PBS at
23:30, deployed nightly at 04:30. How it all works is in the repo README. History, plans
and Codex reviews are in `~/Documents/ansible-homelab-notes/archive/` on the laptop, not in the repo (the full old todo: `todo-2026-11-30-full.md`).

## Dated

1. [ ] **2026-12-06:** delete the old Postgres 18 clusters if Miniflux and Paperless ran
       fine on 19 for a week:
       - `! ssh emil@192.168.1.114 sudo rm -rf /var/lib/docker/volumes/miniflux_miniflux-db/postgres-18`
       - `! ssh emil@192.168.1.119 sudo rm -rf /var/lib/docker/volumes/paperless_pgdata/postgres-18`

       Rollback until then: stop the project, move `postgres-18` back to `_data/18`, set
       the tag back to 18.x (writes made on 19 are lost).

## In progress

1. [ ] Jellyfin Christmas library: once drtv-dl has downloaded DR's 23 Christmas calendars
       into the new `Jul` library (added 2026-12-02; first run started by hand that day),
       add `Jul` to the Christmas library in Jellyfin and delete the old copies of the
       same shows there, as DR's are often better quality. Claude's Jellyfin API key is in
       `~/.config/homelab/jellyfin-token`. Overlaps (2026-12-02): 21 of DR's 23 shows are
       already in Christmas (23 folders, as two DR entries are pairs); new are Den Store
       Julefortælling and Selmas saga.

1. [ ] Gatus replaces Uptime Kuma on `124` (branch `gatus`). Before merging: add
       `vault_gatus_discord_webhook` and `vault_gatus_push_token` to the vault and remove
       the four `vault_kuma_*_push_token`. Right after merging (not left to the nightly,
       which would build at 1 GB and fail): `pct resize 124 rootfs 8G` in the Proxmox
       shell, then `sync`, `run provision --limit uptime-kuma`, and `run apply --limit`
       `uptime-kuma`, then `caddy`, `ansible-controller` and `homepage`. Check
       https://uptime.hjem.sh and that a test alert reaches Discord (`run weekly`).
1. [ ] A week after Gatus is live: delete `/opt/uptime-kuma` on `124` (Kuma's code and
       `kuma.db` with the old history) and `apt purge nodejs npm` there.

## On hold (user's call)

1. [ ] Remove the temporary keys (README "Temporary laptop key"). Kept on purpose: the
       user drives Claude Code on this laptop from work, and the passphraseless
       `homelab-temp` key (plus `emil_ssh_key_work`) is how that reaches the controller,
       guests and GitHub. Revisit only with a replacement, e.g. a restricted key like 207's.

## Untested, watch when it happens

1. Gatus's fallback DNS (`9.9.9.9`, UniFi rule for `.117`): not yet tested with
   AdGuard stopped or after a reboot.
1. Gatus heartbeats: the 25 h / 8 day "nothing arrived" checks restart their clock when
   Gatus restarts (an apply that changes its config), so a missed push right after one
   alerts late. `Nightly ran` still pushes down on its own when no run finished.
1. `data_copy` fixes after the migration: the next rebuild is their first real run.
1. Renovate release dates (PR #68, 2026-12-02): Docker Hub hides tags past 1000, so
   Loki, its driver and Grafana now follow GitHub releases, and postgres is
   `timestamp-optional`. First real test: the next Loki or Grafana release should get a
   PR about 3 days later. `renovate-stuck` emails if an automerge PR is open over 5
   days, but it can't see an update that never gets a PR, so a new Docker Hub image
   with over 1000 tags could still sit under "Pending Status Checks" unnoticed.

## Optional, not started

1. drtv-web (https://drtv.hjem.sh, on `126`): search DR's catalogue from the page, if
       pasting links is a pain.
1. Auto rollback (CI/CD phase 3, `cicd-plan-v4.md` in the notes archive "Auto rollback").
1. Hermes `207` access: set `hermes_ssh_key` (README "Hermes `207`").
1. Second DNS resolver, only if AdGuard outages actually bite. Smallest: a second AdGuard
       LXC from the same role plus adguardhome-sync, UniFi DHCP hands out both. Bigger:
       AdGuard → Technitium cluster (research 2026-12-02: clustering since v14, Nov 2025;
       config sync still being fixed in 15.6.2, Oct 2026; edits only while the primary is
       up; unclear whether blocklist URLs sync; no Caddy in front of the console, each
       node needs its own cert; per-client rules need the Advanced Blocking app). Its
       recursive resolution is no reason to switch, see "Decided".
1. Alerts: Discord → something else. Candidates: Pushover (~$5 one-time per platform,
       runs off-site), self-hosted ntfy or Gotify, Signal (signal-cli-rest-api) or a
       Telegram bot; Gatus supports all of them. A self-hosted one runs on the host it
       watches, and iOS ntfy goes through ntfy.sh anyway. The work: swap the `custom`
       provider in `roles/gatus/templates/config.yaml.j2` (keep `[RESULT_ERRORS]` in the
       message) and the vault value, and update "Discord" in the READMEs. Research 2026-11-30: no
       webhook changes at Discord; the push is age verification (live 2026-09-23) and
       ads ahead of an IPO.

## Decided, don't re-suggest

- No outside dead-man alert for the Proxmox host: the user notices an outage.
- Off-site backups live in the `homelab` repo, not here.
- Homepage, Zigbee2MQTT, Gatus and MySpeed stay native on their LXCs, not Docker.
- Home Assistant OS (VM `200`) stays outside Ansible; PBS is its restore path.
- The migration code and the `legacy` groups stay, for rebuilds.
- DNS forwards upstream over DoH/DoT, privacy first; no recursive resolution, as that
  sends the queries out unencrypted where the ISP can read them.
- The ESP32-S3-BOX-3 is retired; no panel, Bluetooth proxy or radar reuse.

## Lessons

1. `ansible_become: true` is an inventory var on VMs and beats the task keyword
   `become: false`; use task `vars: ansible_become: false` (fetch without slurp).
1. Nextcloud AIO started from the command line (`START_CONTAINERS=1`) on a new host
   fails until the `nextcloud-aio` network exists; the role creates it.
1. AIO's database container dumps on stop and restores into an empty volume on start,
   so copying `nextcloud_aio_database_dump` instead of the database volume is a dump
   and restore.
1. Windows PowerShell strips inner double quotes on `ssh host '...'`; send scripts as a
   here-string piped to `bash` with `` -replace "`r", "" ``.
