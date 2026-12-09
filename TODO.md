# Homelab: what's open

The rebuild is done (2026-11-26): all 21 guests built by Ansible, backed up to PBS at
23:30, deployed nightly at 04:30. How it all works is in the repo README. History, plans
and Codex reviews are in `~/Documents/ansible-homelab-notes/archive/` on the laptop, not in the repo (the full old todo: `todo-2026-11-30-full.md`).

## Finish the move to work access (README "Work access")

`homelab-temp` and the old work key are gone from the repo (2026-12-09); these steps are by hand.

1. [ ] Work laptop: make `work` (README "Work access"), paste `work.pub` into `work_ssh_key`
       before the PR merges. Without it, work has no terminal access until the next apply.
1. [ ] From work, with the old `homelab-work` key, which still works until the apply:
       `ssh ansible-controller sync`, `run apply` (every guest, so the old keys go
       everywhere). Check the recap: any guest failed or unreachable still takes the old
       keys, so rerun it with `--limit` until none is left. Then switch `.ssh\config` to
       `work`, test with `run held`, and delete `homelab-work` and `homelab-work.pub`.
1. [ ] GitHub, in the browser: delete the `homelab-temp` deploy key (repo settings) and
       the `homelab-temp-signing` key (account SSH and GPG keys).
1. [ ] Proxmox UI: check that root's login has two-factor (TOTP). It's the break-glass
       from work.
1. [ ] At home: `git config --unset core.sshCommand`, `--unset gpg.format`, `--unset
       user.signingkey`; in `Host ansible-controller` in `~/.ssh/config`, remove the
       `IdentityFile ~/.ssh/homelab-temp` and `IdentityAgent none` lines and uncomment
       `IdentityFile ~/.ssh/emillassen.pub`; `rm ~/.ssh/homelab-temp*`. Then test the
       YubiKey: the controller, a container (root), a VM (emil) and a signed push.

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
1. The resize of 2026-12-09 (PR #153): around 2026-12-23, rerun the per-guest memory and
   CPU usage from Proxmox's RRD data on pve (`pvesh get /nodes/pve/<qemu|lxc>/<vmid>/rrddata
   --timeframe month --cf MAX`, `mem`/`maxmem` and `cpu`·`maxcpu`). Nextcloud should stay well
   under 6 GB (check `free -m` there: VM numbers count page cache), and nothing should
   sit at its new limit: adguard 1 GB, smokeping 512 MB, changedetection and
   grafana-loki 2 cores. The host had 13 GB available before (62 GB, about 60 GB
   allocated to VMs).

## Revisit later: post-quantum (checked 2026-12-07)

Already post-quantum, from OS and Go defaults, not this repo's config: SSH between
Debian 13 guests (`mlkem768x25519-sha256`), Caddy's sites and Cloudflare's edge for
`nextcloud.indud.io` (`X25519MLKEM768`). WireGuard has a PresharedKey per peer. Ansible
Vault is AES-256, which quantum doesn't meaningfully weaken.

1. Require post-quantum SSH key exchange: `KexAlgorithms mlkem768x25519-sha256,sntrup761x25519-sha512`
   in `roles/base/templates/00-ansible.conf.j2`. Today a client without it falls back
   silently. First check every client (`ssh -v <host> 2>&1 | grep 'kex: algorithm'`),
   phone SSH apps especially.
1. Off-site backups (`homelab` repo): encrypt with a symmetric key (PBS keyfile, restic
   or borg passphrase), not PBS's RSA master key, which a quantum computer breaks.
1. Cloudflare to Caddy for `nextcloud.indud.io`: not checked; Caddy offers ML-KEM.
1. Hosts outside this repo: the Proxmox host, Holocron, the UniFi gateway, Home
   Assistant. Check SSH as above and web UIs with `openssl s_client -brief`.
1. Signatures (ed25519 and YubiKey SSH keys, Let's Encrypt, origin-pull mTLS) once
   OpenSSH, Let's Encrypt or YubiKey offer post-quantum ones. No rush: signatures can't
   be broken after the fact.

## Decided, don't re-suggest

- No outside dead-man alert for the Proxmox host: the user notices an outage.
- No auto rollback (CI/CD phase 3) and no second DNS resolver (dropped 2026-12-09); the
  user starts either if it's ever needed. Plans and research stay in the notes archive.
- Off-site backups are planned in the `homelab` repo; a guest's own export job lives in its role here (`paperless`).
- Homepage, Zigbee2MQTT, Gatus and MySpeed stay native on their LXCs, not Docker.
- Gatus, Caddy, Homepage, WireGuard and Zigbee2MQTT build on the guest when a version
  changes (Go, pnpm, npm); their memory is sized for the build, not the service's peak.
- Home Assistant OS (VM `200`) stays outside Ansible; PBS is its restore path.
- The migration code and the `legacy` groups stay, for rebuilds.
- Mosquitto keeps its own migration tasks; no move to `data_copy`.
- drtv-dl (with yt-dlp and its patches) stays in both this repo and nix-conf: they serve
  different purposes.
- DNS forwards upstream over DoH/DoT, privacy first; no recursive resolution, as that
  sends the queries out unencrypted where the ISP can read them.
- The ESP32-S3-BOX-3 is retired; no panel, Bluetooth proxy or radar reuse.
- Jellyfin's Christmas library includes drtv-dl's `Jul` (2026-12-03); the old copies of DR's
  shows are deleted, except two. Jul og grønne skove has both: DR's looks better but
  is about 9 min shorter per episode. Sebastians Jul keeps only the old 576p copy, as
  DR's is 480p with a logo; its link is commented out in Jul's list.

## Lessons

1. `ansible_become: true` is an inventory var on VMs and beats the task keyword
   `become: false`; use task `vars: ansible_become: false` (fetch without slurp).
1. Windows PowerShell strips inner double quotes on `ssh host '...'`; send scripts as a
   here-string piped to `bash` with `` -replace "`r", "" ``.
