# Homelab: what's open

The rebuild is done (2026-11-26): every guest built by Ansible, backed up to PBS at
23:30, deployed nightly at 04:30. How it all works is in the repo README. History, plans
and Codex reviews are in `~/Documents/ansible-homelab-notes/archive/` on the laptop, not in the repo (the full old todo: `todo-2026-11-30-full.md`).

## Untested, watch when it happens

1. drtv-dl's UFW "Deny incoming by default" reported `changed` in the 2026-12-09 apply, so
   its firewall may have been off or reset before. If a nightly shows it again, find out why.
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

## Security review (2026-12-10)

Nothing critical or high. The full report, with file:line evidence, is
`~/security-review-ansible-homelab-2026-12-10.md` on `code`. Codex didn't check it: every run
hit the ChatGPT limit. In order:

1. Caddy: an `admin_only` snippet from `admin_sources` for `pve`, `pbs`, `wgd` and
   `adguard`. Not `.102`: every VPN peer arrives as `.102`.
1. WireGuard: every peer reaches the whole LAN; only port 22 is filtered. Limit the work
   laptop (`10.0.0.3`) to `192.168.1.103:22` and `192.168.1.88:443` in `PostUp`/`PostDown`
   (`roles/wireguard/README.md`). Check the live state with `iptables -L FORWARD` on 118.
1. Caddy `tls_insecure_skip_verify` to PVE and PBS: trust `pve-root-ca.pem`
   (`tls_trust_pool`, `tls_server_name`), and pin PBS's certificate.
1. `nextcloud.indud.io`: the origin-pull mTLS uses Cloudflare's global certificate, which
   every Cloudflare account shares. Move to zone-level AOP with an own certificate.
1. Docker DOCKER-USER filter: order the unit `Before=docker.service` (it's open for
   seconds after every reboot), and drop the `--ctorigdst` match (it fails open if the
   address changes).
1. Mosquitto: no ACL, so any login can publish to any topic. Add `acl_file` per user.
1. changedetection: `MAX_CONCURRENT_CHROME_PROCESSES=10` on 4 GB with no `mem_limit`
   (go to 2-3); the password is set by hand after a rebuild.
1. Hardening, one or two lines each:
   - sandbox `drtv-web.service` and add `MAX_CONTENT_LENGTH`;
   - sandbox `wg-dashboard.service`;
   - build WGDashboard with `npm ci --ignore-scripts`;
   - `nosuid,nodev` on the NFS mounts;
   - assert `controller_ssh_key` and `emil_ssh_key` are non-empty in `base/tasks/ssh.yml`
     (with YubiKey phase 3a below, which makes `emil_ssh_key` a list);
   - make `data_copy`'s path guard require two components and run it before the stop;
   - `pinDigests` for Docker images and the Loki plugin;
   - send Gatus pushes over HTTPS through Caddy.
1. The UniFi findings (`Allow Internal to Trusted`, AP firmware, `Kuma fallback DNS`)
   are in the homelab repo's network security plan, "Open follow-ups".
1. Open questions:
   - Should Claude Code keep skipping the 3-day `minimumReleaseAge`? It runs with sudo,
     the agent key and `gh` on `code`.
   - Does Duplicacy encrypt the Paperless export on B2?

## YubiKey SSH keys (nix-conf)

nix-conf's `TODO.md` plans the move to FIDO2 SSH keys on two YubiKeys; the detail is in
its `docs/yubikey-plan.md`. Two phases change this repo:

1. 3a: add both `ed25519-sk` keys next to `emil_ssh_key`
   (`inventory/group_vars/all/main.yml`). `base` and the controller's `authorized_keys.j2`
   take a single key today, so they need a list. Apply every guest before 3b.
1. 3b: drop the old `emil_ssh_key` and apply every guest, after a fresh login through an
   sk key has been tested.

## Planned

1. Host metrics in Grafana (CPU, RAM, disk, network per guest), next to the Container
   logs dashboard (`roles/grafana`). Prometheus on grafana-loki, and either
   `node_exporter` on every guest (a port in `base`/UFW from 118 only) or one
   `prometheus-pve-exporter` reading pve's API (no change on the guests, but no
   in-guest view: VM memory counts page cache). Provision the dashboard from the repo
   like `container-logs.json`. Graphs only: alerts stay in Gatus and Pushover. Worth
   collecting, most useful first:
   1. pve: thin pool and storage fill, SMART and temperatures (a full thin pool
      stops every guest), and memory (about 60 of 62 GB allocated).
   1. PBS: datastore fill and each guest's last backup age. There's no off-site copy.
   1. Disk fill per guest: Loki (32 GB, 90 days), Immich, Paperless, Nextcloud.
   1. Holocron (Unraid): array fill and disk health, through its node_exporter plugin.
      The NFS shares and the B2 copies depend on it.
   1. Loki's own `/metrics`: ingestion and discarded lines. The driver is non-blocking,
      so it drops lines without a trace when Loki is slow.
   1. CPU and RAM per container (cAdvisor), in place of the manual RRD check after
      a resize.
   1. Caddy's built-in metrics: requests, 5xx errors and latency per site (only from 118).
   1. AdGuard: queries, block rate, upstream errors and latency.

   Skipped for now: UniFi (unpoller), database internals, Home Assistant.

## Revisit later: post-quantum (checked 2026-12-07)

Already post-quantum, from OS and Go defaults, not this repo's config: SSH between
Debian 13 guests (`mlkem768x25519-sha256`), Caddy's sites and Cloudflare's edge for
`nextcloud.indud.io` (`X25519MLKEM768`). WireGuard has a PresharedKey per peer. Ansible
Vault is AES-256, which quantum doesn't meaningfully weaken.

1. Require post-quantum SSH key exchange: `KexAlgorithms mlkem768x25519-sha256,sntrup761x25519-sha512`
   in `roles/base/templates/00-ansible.conf.j2`. Today a client without it falls back
   silently. First check every client (`ssh -v <host> 2>&1 | grep 'kex: algorithm'`),
   phone SSH apps especially.
1. If PBS ever gets an off-site copy: encrypt it with a symmetric key (PBS keyfile, restic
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
- PBS has no off-site copy, by choice. A guest's own export job lives in its role here (`paperless`); Duplicacy sends the export shares to B2 (`homelab` repo).
- The classic PATs for the unsubscribe workflow stay classic, with no expiry. `NOTIFICATIONS_TOKEN` here has `notifications` only. Sift's `sift-unsubscribe` also keeps `repo`: sift is private, and its workflow can't reach the PRs without it. Don't narrow it.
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

## Lessons

1. `ansible_become: true` is an inventory var on VMs and beats the task keyword
   `become: false`; use task `vars: ansible_become: false` (fetch without slurp).
1. Windows PowerShell strips inner double quotes on `ssh host '...'`; send scripts as a
   here-string piped to `bash` with ``-replace "`r", ""``.
