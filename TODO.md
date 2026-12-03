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
       `apt purge nodejs npm` there, and drop `roles/gatus/tasks/retire_uptime_kuma.yml`
       and its include.

## In progress

1. [ ] Jellyfin Christmas library: once drtv-dl has downloaded DR's 23 Christmas calendars
       into the new `Jul` library (added 2026-12-02; the run restarted 2026-12-03 07:57 on
       the faster setup, PR #81, and should finish that afternoon),
       add `Jul` to the Christmas library in Jellyfin and delete the old copies of the
       same shows there, as DR's are often better quality. Claude's Jellyfin API key is in
       `~/.config/homelab/jellyfin-token`. Overlaps (2026-12-02): 21 of DR's 23 shows are
       already in Christmas (23 folders, as two DR entries are pairs); new are Den Store
       Julefortælling and Selmas saga.

## On hold (user's call)

1. [ ] Remove the temporary keys (README "Temporary laptop key"). Kept on purpose: the
       user drives Claude Code on this laptop from work, and the passphraseless
       `homelab-temp` key (plus `emil_ssh_key_work`) is how that reaches the controller,
       guests and GitHub. Revisit only with a replacement, e.g. a restricted key like 207's.

## Untested, watch when it happens

1. Gatus's fallback DNS (`9.9.9.9`, UniFi rule for `.117`): not yet tested with
   AdGuard stopped or after a reboot.
1. `data_copy` fixes after the migration: the next rebuild is their first real run.
1. drtv-dl `-t` (PR #81): a run killed while moving a video onto the share should, on
   the next run, print "its move into the library was cut short" and fetch it again.
   Tested only in nix-conf's suite.
1. Renovate release dates (PR #68): the next Loki or Grafana release should get a PR
   about 3 days later. An image that never gets a PR (Docker Hub, over 1000 tags) stays
   under "Pending Status Checks" without `renovate-stuck` noticing.

## Optional, not started

1. Auto rollback (CI/CD phase 3, `cicd-plan-v4.md` in the notes archive "Auto rollback").
1. Hermes `207` access: set `hermes_ssh_key` (README "Hermes `207`").
1. Second DNS resolver, only if AdGuard outages actually bite. Smallest: a second AdGuard
   LXC from the same role plus adguardhome-sync, both handed out by UniFi DHCP. A
   Technitium cluster is bigger and still immature (research 2026-12-02, in the notes
   archive).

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
1. Windows PowerShell strips inner double quotes on `ssh host '...'`; send scripts as a
   here-string piped to `bash` with `` -replace "`r", "" ``.
