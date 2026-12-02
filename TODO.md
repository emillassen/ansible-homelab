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
1. [ ] **2026-12-09:** delete Uptime Kuma's leftovers on `124` if Gatus has been fine:
       `/opt/uptime-kuma` (code and `kuma.db` with the old history), then
       `apt purge nodejs npm` there.

## In progress

1. [ ] Jellyfin Christmas library: once drtv-dl has downloaded DR's 23 Christmas calendars
       into the new `Jul` library (added 2026-12-02; first run started by hand that day),
       add `Jul` to the Christmas library in Jellyfin and delete the old copies of the
       same shows there, as DR's are often better quality. Claude's Jellyfin API key is in
       `~/.config/homelab/jellyfin-token`. Overlaps (2026-12-02): 21 of DR's 23 shows are
       already in Christmas (23 folders, as two DR entries are pairs); new are Den Store
       Julefortælling and Selmas saga.

1. [ ] Discord → Pushover, the rest (Gatus, healthchecks.io, Unraid and ARM done
       2026-12-02, PR #77; every Discord webhook deleted):
       - Home Assistant: Pushover is added (`notify.pushover`). "Water leak detection"
         (priority 2, repeats until acknowledged) and "Critical sensors offline"
         (priority 1, recovery 0) moved 2026-12-02; old configs in the notes archive.
         Still calling the removed Discord bot `notify.homeassistantbot`, so silent or
         phone-only: Low battery detection, Home Assistant update available,
         Dehumidifier start (only the bot), Dehumidifier bucket full, Roborock
         consumable low, needs attention and dock unpowered (bot and Pixel 7 Pro).
       - changedetection.io: password cleared 2026-12-02 (it was rejected; backup
         `changedetection.json.bak-2026-12-02` in the volume on `112`, delete when
         fine). Set a new one under Settings → General, set the notification URL to
         `pover://<user key>@<app token>` (none was set, globally or per watch) and send
         a test.
       - Drop `vault_gatus_discord_webhook` from the vault; nothing reads it.

## On hold (user's call)

1. [ ] Remove the temporary keys (README "Temporary laptop key"). Kept on purpose: the
       user drives Claude Code on this laptop from work, and the passphraseless
       `homelab-temp` key (plus `emil_ssh_key_work`) is how that reaches the controller,
       guests and GitHub. Revisit only with a replacement, e.g. a restricted key like 207's.

## Untested, watch when it happens

1. Gatus's fallback DNS (`9.9.9.9`, UniFi rule for `.117`): not yet tested with
   AdGuard stopped or after a reboot.
1. Gatus heartbeats: checked once per interval (25 h / 8 days) and restarted with Gatus,
   so a missed push alerts after up to twice the interval, or not at all if the next push
   comes first (Codex review 2026-12-02, accepted; `roles/gatus/README.md`).
1. `data_copy` fixes after the migration: the next rebuild is their first real run.
1. Renovate release dates (PR #68, 2026-12-02): Docker Hub hides tags past 1000, so
   Loki, its driver and Grafana now follow GitHub releases, and postgres is
   `timestamp-optional`. First real test: the next Loki or Grafana release should get a
   PR about 3 days later. `renovate-stuck` emails if an automerge PR is open over 5
   days, but it can't see an update that never gets a PR, so a new Docker Hub image
   with over 1000 tags could still sit under "Pending Status Checks" unnoticed.

## Optional, not started

1. Auto rollback (CI/CD phase 3, `cicd-plan-v4.md` in the notes archive "Auto rollback").
1. Hermes `207` access: set `hermes_ssh_key` (README "Hermes `207`").
1. Second DNS resolver, only if AdGuard outages actually bite. Smallest: a second AdGuard
       LXC from the same role plus adguardhome-sync, UniFi DHCP hands out both. Bigger:
       AdGuard → Technitium cluster (research 2026-12-02: clustering since v14, Nov 2025;
       config sync still being fixed in 15.6.2, Oct 2026; edits only while the primary is
       up; unclear whether blocklist URLs sync; no Caddy in front of the console, each
       node needs its own cert; per-client rules need the Advanced Blocking app). Its
       recursive resolution is no reason to switch, see "Decided".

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
