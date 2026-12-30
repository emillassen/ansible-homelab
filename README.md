# Homelab Ansible

Builds every LXC and Linux VM on the Proxmox host from scratch and moves each service's data across, like a restore from backup. Runs from the controller LXC `113` (`192.168.1.103`).

Layout:

1. `inventory/hosts.yml`: every guest. `site.yml` only touches hosts in `managed`; `legacy` holds the old guest during a rebuild, used only to copy data.
1. `inventory/host_vars/<host>/main.yml`: IDs, sizes, MACs, IPs, ports.
1. `roles/base`, `roles/ufw`, `roles/node_exporter`: every guest. `roles/controller`: `113`. One role per service.
1. `scripts/`: `sync`, `run`, `agent-shell`, `verify-push` and `nightly` for the controller, and `new-controller-keys.sh` for the laptop.

On the controller the commands are `ansible-sync` and `ansible-run`. Over SSH as `ansible` they are `sync` and `run`:

```sh
ssh ansible-controller sync
ssh ansible-controller run check --limit caddy
ssh ansible-controller run apply --limit caddy
ssh ansible-controller run verify --limit caddy
ssh ansible-controller run provision --check --limit caddy
ssh ansible-controller run migrate --check --limit mosquitto,mosquitto-old
```

`provision`, `migrate`, `hold`, `release` and `nightly` (except `--dry-run`) are yours only; the agent key on `code` can't run them.

A failed `apply` can leave a service on its old config: a handler notified before the failure doesn't run, and the next `apply` finds the files unchanged and doesn't notify it again. Once an `apply` of that guest passes, restart the service of the role that failed by hand (Caddy and Gatus restart a stale binary themselves, Mosquitto restarts when its config, password file or ACL is newer than the running broker, and sshd and Loki restart partway through the apply, before the tasks that usually fail). `force_handlers` stays off on purpose: several handlers depend on tasks after the one that notified them, so forcing them after a failure would restart into a half-applied role.

## Verify

`run verify` (`playbooks/verify.yml`) checks that every guest is healthy, not only that its config matches. It changes nothing. A host fails with a list of everything wrong on it:

1. Every guest: no failed systemd units, local disks under 80%, NFS shares on Holocron under 90% and answering within 30 s, no reboot pending for over 26 hours (unattended-upgrades reboots at 02:00), no service left on replaced libraries (needrestart).
1. Docker hosts: every container running and not unhealthy, except those in `verify_docker_exited_ok`; every published port in `docker_user_filter` or `docker_published_open`; DOCKER-USER holding exactly the filter's rules, entered first from FORWARD.
1. From `host_vars`: `verify_units` must be active, `verify_http` must answer on the guest with its `status` (default 200, redirects not followed), `verify_tcp` ports must accept a connection, `verify_interfaces` must be up, `verify_nfs_paths` must be NFS mounts (for mounts nothing on the guest lists, like an LXC's from the host), and every peer on a `verify_wireguard_psk` interface must have a PresharedKey.

Run it after any `apply`, rebuild or Renovate merge, and whenever something seems off.

`ansible-verify.timer` on `113` runs it every morning at 07:30 and pushes the result to Gatus (`roles/gatus`), endpoint `Verify` in group `Ansible`: up, or down with the failing hosts in the Pushover alert. Its heartbeat is 25 hours (checked once per interval, so a missed push can take up to twice that to alert; `roles/gatus/README.md`). If it is busy behind another `sync` or `run`, it waits up to half an hour. The output is in `journalctl -u ansible-verify` on `113`.

The controller's pushes all use one bearer token, `vault_gatus_push_token`, which the gatus role also gets. Without it, the controller role leaves the verify, nightly and weekly timers off. The monitors themselves are in `roles/gatus/defaults/main.yml`, so nothing is set up by hand in a UI.

## Nightly deploy

`ansible-nightly.timer` on `113` deploys `main` to every guest but `113` at 04:30, one at a time (WireGuard, Caddy, then AdGuard last; a guest deferred two nights running goes first), and starts no new guest after 06:00. It skips the night if CI on that commit isn't green, `sync` fails, the Proxmox API, storage, DNS or NFS is down, or tonight's 23:30 backup didn't finish by 00:30 (only a job with `--all 1` counts, the newest in the window: a `vzdump` of one guest by hand doesn't stand in for it). A guest without a good backup tonight, or still running unattended-upgrades, waits for the next night. Before each deploy it verifies the guest against the config it was last deployed with; a guest rebuilt since (new VMID, or none of its old host keys still trusted) is verified against tonight's instead, so the check never reaches the old guest. A new address alone is reached at the new address.

Per guest: `verify` first, against the commit last deployed to it, or tonight's if it only passes that (it was applied by hand since); a guest failing both isn't touched. Then `apply -e nightly=true`, then `verify` again, which retries each check every 10 s, `verify_wait` / 10 times (default 300 s), while the app comes up. A guest whose apply would reboot it, or that fails, is **held**: the job skips it until you fix the cause and release it. Nothing is rolled back. One kind of hold clears itself: when the apply passed and only the `verify` after it failed, the next night verifies the guest again, against the commit it was left on or, failing that, tonight's, and if either passes, removes the hold and deploys `main` as usual. If both fail, the guest stays held and the night reports it. `run held` says which holds clear themselves, and a `run hold` or `run release` overrides one. `tests/test_nightly.py` covers these rules and runs in `lint`.

```sh
ssh ansible-controller run held                      # what is held and why
ssh ansible-controller run hold immich postgres 18 upgrade by hand   # before merging such a PR
ssh ansible-controller run apply --limit immich      # after fixing the cause
ssh ansible-controller run release immich            # the next night deploys main to it
ssh ansible-controller run nightly --dry-run         # preflight and the plan, changes nothing
ssh ansible-controller run nightly --now             # a real run outside the window (90 min)
ssh ansible-controller run weekly                    # what waits for you; pushes it too (below)
```

Reports are in `/home/ansible/nightly/runs/<date>.md` on `113`, logs in `nightly/logs/`. Two Gatus push endpoints alert through Pushover: `Nightly result` (down with a summary when anything wasn't deployed) and `Nightly ran` (06:30; down if no run finished). Both have the same 25-hour heartbeat.

On Sundays at 08:00, `ansible-weekly.timer` pushes what waits for you to a third endpoint, `Weekly todo`: held guests, PRs open over a day, updates under "Pending Approval" on Renovate's dashboard (#1), and the nights of the last 7 that didn't deploy everything (held guests aside). It is up when nothing waits, down with a short list otherwise, and every down push alerts (at most every 5 minutes). `run weekly` prints the full list and pushes it too, so run it after a fix to refresh the endpoint; a night that didn't deploy everything stays listed for 7 days. Its heartbeat is 8 days.

The verify, nightly, nightly-ran and weekly units exit 0 once their result reached Gatus, up or down, and fail only when the push did, or the script crashed. A bad night or a failing guest is Gatus's to alert on; a failed `ansible-*` unit, which `run verify` reports on `113`, means something Gatus doesn't know. By hand, `run verify` and `run nightly` still exit non-zero on a bad result.

## Bootstrap

Run these in order the first time. To rebuild `113` later, follow [Rebuild `113`](roles/controller/README.md#rebuild-113): it saves the nightly deploy's holds first, then comes back here at "Create `113`".

Run the Proxmox host blocks over `ssh root@192.168.1.100`, not in the web UI's shell: restarting `pveproxy` cuts that shell off. The host and fresh guests don't know Ghostty's terminal type (every guest gets it at its first apply, `roles/base`); run `export TERM=xterm-256color` first, or once from the laptop for the host:

```sh
infocmp -x xterm-ghostty | ssh root@192.168.1.100 -- tic -x -
```

### Laptop: tools and controller keys

```sh
cd ~/Documents/ansible-homelab
uv venv --python "$(command -v python3)" .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/ansible-galaxy collection install --offline -r requirements.yml
PATH="$PWD/.venv/bin:$PATH" scripts/new-controller-keys.sh
```

The script asks for the vault password. Choose a long random one and keep it in your password manager. Put the printed `controller_ssh_key` in `inventory/group_vars/all/main.yml` and the printed line in `known_hosts`.

### Proxmox host: user, token and pool for Ansible

```sh
pveum pool add ansible --comment "Guests created by Ansible"
pveum role add AnsibleGuest --privs "VM.Allocate,VM.Audit,VM.Config.CPU,VM.Config.Cloudinit,VM.Config.Disk,VM.Config.Memory,VM.Config.Network,VM.Config.Options,VM.PowerMgmt,VM.GuestAgent.Audit"
pveum role add AnsibleClone --privs "VM.Audit,VM.Clone"
pveum role add AnsibleDisk --privs "Datastore.Audit,Datastore.AllocateSpace"
pveum role add AnsibleCTTemplate --privs "Datastore.Audit,Datastore.AllocateTemplate"
pveum role add AnsibleBridge --privs "SDN.Use"
pveum user add ansible@pve --comment "Ansible provisioning, API token only"
pveum acl modify /pool/ansible --users ansible@pve --roles AnsibleGuest
pveum acl modify /vms/903 --users ansible@pve --roles AnsibleClone
pveum acl modify /storage/local-zfs --users ansible@pve --roles AnsibleDisk
pveum acl modify /storage/local --users ansible@pve --roles AnsibleCTTemplate
pveum acl modify /sdn/zones/localnetwork --users ansible@pve --roles AnsibleBridge
# The nightly deploy reads the 23:30 backup task, which root owns.
pveum role add AnsibleAudit --privs "Sys.Audit"
pveum acl modify "/nodes/$(hostname)" --users ansible@pve --roles AnsibleAudit
pveum user token add ansible@pve provision --privsep 0 --comment "controller 113"
pveum acl list | grep ansible
```

The token secret is printed once. Destroying and recreating `903` deletes its ACL; re-run the `/vms/903` line afterwards. With `--privsep 0` the token has exactly the user's rights. The user has no password, so it can't log in. `113` is not in the pool, so the token can't touch its own controller.

### Proxmox host: monitoring token for Prometheus

The Proxmox dashboard in Grafana reads pve's API through `prometheus-pve-exporter` on grafana-loki (`roles/grafana`), with its own read-only token:

```sh
pveum user add monitoring@pve --comment "Prometheus on grafana-loki, API token only"
pveum acl modify / --users monitoring@pve --roles PVEAuditor
pveum user token add monitoring@pve prometheus --privsep 0 --comment "pve-exporter on grafana-loki"
```

Put the secret in the vault as `vault_pve_exporter_token`, then `run apply --limit grafana-loki`. Until it's there, the exporter doesn't run and the dashboard is empty. PVEAuditor reads everything and changes nothing, and the user has no password.

Then check that the API certificate covers the host's IP. The SAN must list `IP Address:192.168.1.100`:

```sh
openssl x509 -in /etc/pve/local/pve-ssl.pem -noout -ext subjectAltName
```

If it lists an old address instead, and `hostname -I` and `grep pve /etc/hosts` both show `.100`, reissue the node certificate. The root CA stays the same:

```sh
pvecm updatecerts --force
systemctl restart pveproxy
openssl x509 -in /etc/pve/local/pve-ssl.pem -noout -ext subjectAltName
```

### Laptop: CA and vault

Copy the CA into the repo. It's public, so it isn't vaulted. Then create the vault with only the token secret in it:

```sh
scp root@192.168.1.100:/etc/pve/pve-root-ca.pem files/pve-root-ca.pem
.venv/bin/ansible-vault create inventory/group_vars/all/vault.yml
```

```yaml
vault_proxmox_token_secret: "<secret>"
# Optional: the monitoring token above. Without it the Proxmox dashboard is empty.
vault_pve_exporter_token: "<secret>"
```

### Laptop: SSH to the controller

The host key is the controller's, from `roles/controller/files/ssh_host_ed25519_key.pub`; it survives a rebuild, so this is done once. Your key is on the YubiKey, so `IdentityFile` names its public half and gpg-agent signs.

```sh
cat >> ~/.ssh/config <<'EOF'

Host ansible-controller
  HostName 192.168.1.103
  User ansible
  IdentityFile ~/.ssh/emillassen.pub
  IdentitiesOnly yes
  StrictHostKeyChecking yes
EOF
echo '192.168.1.103 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIN7/JqYY7GI01EM9kvQxQYfSD4TaQSfjeMlM2uRvVqoe' >> ~/.ssh/known_hosts
```

Commit and push. The controller only gets code from GitHub.

After switching between the main and the backup YubiKey, SSH fails with `sign_and_send_pubkey: signing failed … agent refused operation`. Both carry the same key, but gpg-agent remembers which card's serial number it was on. With the other YubiKey plugged in, make it relearn:

```sh
gpg-connect-agent "scd serialno" "learn --force" /bye
ssh-add -l
```

`ssh-add -l` should list the key again, with the new YubiKey's `cardno:`. If SSH still refuses, `gpgconf --kill gpg-agent` and try again.

### `code`: the agents' key (optional)

Skip this until you want the Claude Code sessions on `code` to run `sync`, `check` and `apply`. The first `apply` on `code` that gets past cloning the projects (`gh` has to be logged in, `roles/claude_code/README.md`) makes the key and prints it. Put it in `agent_ssh_key` in `inventory/group_vars/all/main.yml`, commit, push, then:

```sh
ssh ansible-controller sync
ssh ansible-controller run apply --limit ansible-controller
```

To take the access away again, set `agent_ssh_key` back to `""` and do the same.

### Proxmox host: create `113`

The MAC is fixed in `inventory/host_vars/ansible-controller/main.yml`, so the UniFi reservation survives a rebuild.

```sh
pveam list local | grep -q debian-13-standard_13.6-1_amd64.tar.zst || { pveam update && pveam download local debian-13-standard_13.6-1_amd64.tar.zst; }
test -s /root/.ssh/emil.pub || echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEXHWIy7fzt9lviN1c9Yd7fuA7hCOYE7qc6RmmtojcBB emil@emillassen.com' > /root/.ssh/emil.pub
pct create 113 local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst \
  --hostname ansible-controller --cores 1 --memory 1024 --swap 512 \
  --rootfs local-zfs:32 --unprivileged 1 --features nesting=1 --ostype debian \
  --net0 name=eth0,bridge=vmbr0,firewall=1,hwaddr=BC:24:11:A1:D7:58,ip=dhcp \
  --onboot 1 --ssh-public-keys /root/.ssh/emil.pub
pct start 113
pct exec 113 -- ip -4 -br addr show eth0
```

### UniFi: reserve `192.168.1.103`

Skip this on a rebuild: the reservation is already there.

1. Network → Client Devices → the client with MAC `bc:24:11:a1:d7:58`.
1. Settings → IP Settings → Fixed IP Address `192.168.1.103`, name `ansible-controller`, Apply.
1. On the host, check that the address is `.103`:

   ```sh
   pct reboot 113
   pct exec 113 -- ip -4 -br addr show eth0
   ```

### `113`: bootstrap

On the Proxmox host. Every line runs inside `113` through `pct exec`, so nothing lands on the host. Paste one line at a time: the second asks for the vault password and would take the next pasted line as the answer. The script and `site.yml` also refuse to run on the Proxmox host.

```sh
pct exec 113 -- bash -c 'apt update && apt install -y git && rm -rf /root/ansible && git clone https://github.com/emillassen/ansible-homelab.git /root/ansible'
```

```sh
pct exec 113 -- /root/ansible/bootstrap-controller.sh https://github.com/emillassen/ansible-homelab.git
```

```sh
pct exec 113 -- rm -rf /root/ansible
```

It upgrades the image, asks for the vault password, applies `site.yml` to itself, then runs `check` over SSH. The last recap must show `changed=0`. It is safe to re-run after a failure. Then reboot onto the upgraded packages and check from the laptop:

```sh
pct reboot 113
```

```sh
ssh ansible-controller run check --limit ansible-controller
```

### `113`: check the token

The secret is read without echo and passed to `curl` on stdin, so it stays out of history and the process list. Paste the `read` line on its own, type the secret and press Enter, then paste the rest. Pasted together, `read` swallows the next line instead of waiting. If you don't have the secret to hand, `.venv/bin/ansible-vault view inventory/group_vars/all/vault.yml` on the laptop shows it.

```sh
read -rs SECRET
```

```sh
printf 'Authorization: PVEAPIToken=ansible@pve!provision=%s\n' "$SECRET" |
  curl -sS --cacert /opt/ansible/files/pve-root-ca.pem -H @- https://192.168.1.100:8006/api2/json/access/permissions
unset SECRET
```

It must list exactly `/pool/ansible`, `/vms/903`, `/storage/local-zfs`, `/storage/local`, `/sdn/zones/localnetwork` and `/nodes/<host name>`.

### GitHub: Renovate

Install the Renovate app on the repo. It opens a dependency dashboard issue and one PR per bump. An update only merges once the release is 3 days old (`minimumReleaseAge`), except Claude Code and Codex, which have no wait. One with no release date (Postgres: Docker Hub gives none past 1000 tags) doesn't wait, so it can't sit under "Pending Status Checks" for good. Security fixes Renovate knows of open at once, outside the schedule below: GitHub's advisories cover the Python and npm pins, not the Docker images.

Renovate merges minor, patch and digest updates itself once `lint` passes. It waits for that by its own runs, so a merge can take a few hours. Anything in `.github/workflows/` merges on its own too, majors included: it only affects CI, and it merges only when the required `lint` check passes. Renovate's own version there comes once a week, early on Monday, and GitHub merges it rather than Renovate: it releases so often that the PR was updated before Renovate could merge it. These still wait for you. Renovate opens them on Saturdays before 06:00, so they're in Sunday's weekly list and a Saturday merge deploys on Sunday night:

1. Majors, outside CI: the apps and their parts, Immich's included (read its release notes), and the controller's tooling. A Postgres major waits for approval on the dependency dashboard first, and opens when you approve it.
1. ansible-core's minors, its feature releases, which drop deprecated features. It takes effect at `sync`, so follow one with `run check`.
1. An Ansible collection whose tag moved to another commit (`requirements.yml`): check upstream why before merging.

uv, pinned for the controller and for `code`, comes as one PR and merges on its own like the rest; a uv that breaks `sync` fails the whole night, not one guest.

yt-dlp for drtv-dl merges on its own too, a new year's version (a major) included. A version its DRTV patches don't apply to holds `drtv-dl` at the nightly deploy (`roles/drtv_dl/README.md`).

Three dependencies follow upstream instead of their own releases:

1. Immich's Valkey and database images aren't pinned: the role takes them, digests included, from the release's `docker-compose.yml` (`roles/immich/README.md`).
1. Zigbee2MQTT's pnpm has no pin: the role installs the version the tag's `package.json` names in `packageManager`.
1. Gotenberg is held below 9 (`allowedVersions`) to match the Gotenberg major in Paperless's upstream Compose file. Raise the limit when Paperless moves.

A merge deploys at 04:30 (see "Nightly deploy"). For one that needs a procedure first (a Postgres major, an Immich major that changes Compose or the database), `run hold <host>` before merging.

### GitHub: CI and the ruleset on `main`

`.github/workflows/lint.yml` runs on every PR and every push to `main`:

1. `ansible-playbook --syntax-check` on every playbook, without the vault password
1. `tests/test_nightly.py`, the nightly deploy's hold rules
1. `ansible-lint`, with existing findings in `.ansible-lint-ignore`. Fix one and delete its line. Don't add new lines.
1. `shellcheck` on every tracked shell script
1. `prettier --check` on every tracked Markdown file, with Prettier's defaults
1. `renovate-config-validator --strict`

The ruleset on `main` requires a PR and a passing `lint` check, with no approvals required and no bypass. Every change, yours too, goes through a PR:

```sh
git switch -c <topic>
git push -u origin <topic>
gh pr create --fill
gh pr merge --auto --squash   # merges when lint passes
```

Repo setting: auto-merge allowed, head branches deleted after merge.

## Add a service

1. Add the host to `lxc` or `vm` in `inventory/hosts.yml` and write `inventory/host_vars/<host>/main.yml` (copy a neighbour, with a new `vmid`, a new `mac_temp` and a new `mac_production`, both with the `BC:24:11` prefix; a `mac_production` left from the neighbour takes that guest's address).
1. Write `roles/<service>/` with versions pinned in `defaults/main.yml`, each under a `# renovate:` comment.
1. Add a play for it to `playbooks/site.yml`.
1. Add `verify_units` and `verify_http` (or `verify_tcp`) for it to `host_vars` (see "Verify").
1. Put any password, token or key the role writes in the vault (see "Secrets").
1. Commit, push, then:

   ```sh
   ssh ansible-controller sync
   ssh ansible-controller run provision --check --limit <host>
   ssh ansible-controller run provision --limit <host>
   ```

1. Add the printed host key line to `known_hosts`, the host to `managed`, and its temporary IP as `ansible_host`. Commit, push, then:

   ```sh
   ssh ansible-controller sync
   ssh ansible-controller run check --limit <host>
   ssh ansible-controller run apply --limit <host>
   ```

## Rebuild a guest

Before a rebuild, write down the data to copy, how, and how to test it. Below, `<host>` is the new guest, `<old>` and `<new>` are the old and new IDs.

1. Keep the nightly deploy off it: `ssh ansible-controller run hold <host> rebuild`.
1. Point the inventory at both guests. Add the old guest to `legacy_lxc` or `legacy_vm` in `inventory/hosts.yml` as `<host>-old`, with `ansible_host` (its production IP) and `migrate_roles` (the roles with a `migrate_export.yml`). In `inventory/host_vars/<host>/main.yml` set `legacy_host: <host>-old`, the new `vmid`, `net_production: false` and `ansible_host` to the temporary address. `mac_temp` must differ from `mac_production` (`code` and `ci` have them equal; give them a new one), or provision refuses. Rename the `<host>` line in `known_hosts` to `<host>-old`, not a copy: with the old key gone from `<host>`, an apply that still points at the old address is refused. Once the rebuild is accepted, remove `<host>-old`, its `known_hosts` line and `legacy_host` again.
1. Provision on the temporary MAC and DHCP address, as in "Add a service". Zigbee2MQTT and the VMs with NFS shares stay stopped. drtv-dl and Navidrome start as soon as they have their bind mount, so for them do the role README's "Proxmox host" step only once the old guest is stopped (drtv-dl would write to the same libraries). The role READMEs' `pct` commands name today's VMID; use `<new>` in its place.
1. Copy the data, if the service has any. The old guest lists its roles under `migrate_roles` in `inventory/hosts.yml`. Most exports stop the app on the old guest, so this is usually the start of the outage (Caddy keeps serving; AdGuard restarts after its export). Go straight on to stopping the old guest below: a reboot, such as unattended-upgrades' at 02:00, starts its app again, and whatever it writes then is lost. If the old app did run again after an import that stopped partway, delete the `.migrated` files that import left on the new guest before you repeat it (Nextcloud needs AIO reset there as well; the refusal says how). For WireGuard, be at home: the export takes the VPN down until the cutover.

   ```sh
   ssh ansible-controller run migrate --check --limit <host>,<host>-old
   ssh ansible-controller run migrate --limit <host>,<host>-old
   ```

1. Set `net_production: true` and `ansible_host` back to the production IP in `inventory/host_vars/<host>/main.yml`. Commit, push, and `ssh ansible-controller sync`.
1. Stop the old guest and turn off its `onboot`. On the Proxmox host (use `qm` for a VM):

   ```sh
   pct shutdown <old> && pct set <old> --onboot 0
   ```

1. Swap the MAC (and set the static IP for AdGuard, WireGuard and Caddy). `provision` refuses while the old guest still answers on port 22:

   ```sh
   ssh ansible-controller run provision --limit <host>
   ssh ansible-controller run apply --limit <host>
   ssh ansible-controller run apply --limit <host>
   ```

   The second `apply` must show `changed=0`, and `run verify --limit <host>` must pass. Then test through the Caddy hostname with real data.

1. Rollback, on the Proxmox host. What was written on the new guest since the cutover stays behind there. Immich and Nextcloud keep their files on Holocron but their database on the guest, so after real use the old database no longer matches the files: fix the new guest instead, or expect to repair that by hand. `<mac_temp>` is in `inventory/host_vars/<host>/main.yml`. For a VM use `qm` and `--net0 virtio=<mac_temp>,bridge=vmbr0,firewall=1`. For Zigbee2MQTT run `pct exec <new> -- systemctl disable --now zigbee2mqtt` first, so the new guest can't take the coordinator back on its next boot:

   ```sh
   pct stop <new>
   pct set <new> --onboot 0 --net0 name=eth0,bridge=vmbr0,firewall=1,hwaddr=<mac_temp>,ip=dhcp
   pct set <old> --onboot 1
   pct start <old>
   ```

   The export stopped the old guest's containers, and Docker leaves most of them stopped after a boot. On `audiobookshelf`, `grafana-loki`, `meshmonitor` and `miniflux-linkding`, start them:

   ```sh
   qm guest exec <old> --timeout 120 -- sh -c 'docker start $(docker ps -aq)'
   ```

   For Nextcloud, start them in the AIO interface. Then revert the rebuild's commits to `inventory/` and `known_hosts`, the first one included, so `<host>` is the old guest again, merge that and `sync`. Before you migrate to the same new guest again, delete the `.migrated` files on it (each role's `*_marker`): with them there, the import is skipped and what the old guest wrote since is lost. On `ci`, register the runners again after that (`roles/github_runner/README.md`, "Re-register"): the new guest took over their registrations. On `code`, apply the controller too (`run apply --limit ansible-controller`, from the laptop), so it takes the old guest's agent key again.

A rebuild is done when it's accepted and has a backup (the 23:30 PBS job picks up new IDs). Then `ssh ansible-controller run release <host>`. The old guest stays stopped until you delete it.

### A lost guest

Restore it from its nightly PBS backup (see "Backups"); that brings the data and the `.migrated` markers back, and `run check --limit <host>` should then show nothing to do.

Provisioning it again with no old guest to copy from (a fresh install) leaves the apps that wait for copied data stopped. Most wait for a marker, the role's `*_marker` default (usually `.migrated` in the data directory); Zigbee2MQTT waits for `data/configuration.yaml`. Once the data is in place, or to start empty on purpose, create the marker on the guest and apply (WireGuard and AdGuard can't start empty: they need their `wg-dashboard.ini` and `AdGuardHome.yaml` too). Where the data directory isn't there yet, make it first with `mkdir -p`, and give it to the role's `*_uid` if it has one:

```sh
touch <data directory>/.migrated
ssh ansible-controller run apply --limit <host>
```

## Apply a Renovate PR

Renovate merges most PRs itself (see "GitHub: Renovate"), and the nightly deploy rolls them out at 04:30. For a PR it left to you, read the PR and the upstream release notes first, then merge it. To deploy one sooner, or one that needs a procedure (hold the guest first, do the procedure, then `release`):

```sh
ssh ansible-controller sync
ssh ansible-controller run check --limit <host>
ssh ansible-controller run apply --limit <host>
ssh ansible-controller run verify --limit <host>
```

A bump to `ansible-core`, `uv` or a collection takes effect at `sync`, which reinstalls the tooling only when a requirements file changed. If an install fails, `run` refuses until a `sync` succeeds. Follow a bump with `run check` with no `--limit`. A change to `scripts/` reaches `113` only at `run apply --limit ansible-controller`.

## Secrets

Every password, token and key that Ansible writes comes from the vault (`inventory/group_vars/all/vault.yml`), never generated on the guest (BentoPDF's self-signed certificate aside), so a guest rebuilt from scratch gets the same logins. A role's default names the vault variable (`esphome_dashboard_password: "{{ vault_esphome_dashboard_password }}"`); a missing one fails the run with the variable's name.

Add one with `.venv/bin/ansible-vault edit inventory/group_vars/all/vault.yml`; a random value comes from `openssl rand -base64 32 | tr -d '/+=' | cut -c1-32`. Then commit, push, sync and apply.

Left with the app's data (PBS backups and `run migrate` bring them back), because the app writes and rewrites them itself: users and passwords inside an app's database (Immich, Nextcloud, Jellyfin, Audiobookshelf, Navidrome, Grafana, AdGuard's `AdGuardHome.yaml`), WireGuard's `wg0.conf` (server key and peers), ESPHome's `secrets.yaml`, Linkding's `secretkey.txt` (losing it only signs everyone out) and Nextcloud AIO's own passwords.

## Rotate secrets

### Proxmox token

```sh
pveum user token remove ansible@pve provision
pveum user token add ansible@pve provision --privsep 0 --comment "controller 113"
```

Then on the laptop, `.venv/bin/ansible-vault edit inventory/group_vars/all/vault.yml`, commit, push, `ssh ansible-controller sync` and `ssh ansible-controller run apply --limit ansible-controller` (the nightly deploy reads the token from `~/.nightly.json`, which only the controller role writes).

### Vault password

```sh
.venv/bin/ansible-vault rekey inventory/group_vars/all/vault.yml roles/controller/files/*.vault
```

Commit and push, then on the Proxmox host (it runs inside `113`):

```sh
pct exec 113 -- /home/ansible/src/bootstrap-controller.sh https://github.com/emillassen/ansible-homelab.git --reset-vault-pass
```

### Controller key

This replaces the controller's client key. Its host key stays, so `known_hosts` on the laptop, on `code` and in the repo doesn't change. The new public key goes everywhere before the private key is swapped, and each step must finish with no failed or unreachable host before the next.

1. Copy the current `controller_ssh_key` value into `controller_ssh_key_previous` in `inventory/group_vars/all/main.yml`.
1. Make the new key and put the printed value in `controller_ssh_key`, then commit and push:

   ```sh
   PATH="$PWD/.venv/bin:$PATH" scripts/new-controller-keys.sh --rotate
   ```

1. Give every guest except the controller both keys. The recap must show `failed=0` and `unreachable=0` for every host:

   ```sh
   ssh ansible-controller sync
   ssh ansible-controller run apply --limit 'managed:!ansible-controller'
   ```

1. Swap the controller's private key. Its own `root` login gets both keys first:

   ```sh
   ssh ansible-controller run apply --limit ansible-controller
   ```

1. Set `controller_ssh_key_previous` back to `""`, commit, push, then `sync` and `run apply`. It now connects with the new key and removes the old one.

### The `code` key

On `code`, as `emil`: `rm ~/.ssh/ansible-controller ~/.ssh/ansible-controller.pub`. Then `run apply --limit code` makes and prints a new one; continue as in [`code`: the agents' key](#code-the-agents-key-optional).

## Work access

The work laptop has no YubiKey and isn't yours, so it gets one key, `work_ssh_key`, that only runs your commands on the controller (`sync` and `run`, the same as yours), and only through WireGuard. Those can only run what is on `main`. It logs in to no guest, `code` included. Everything else from work goes through the browser: Remote Control on `code`, GitHub to merge, and the Proxmox UI (two-factor) for a shell, `pct enter <id>` or `qm guest exec <id> -- <command>`, or a restore. Vault edits wait for the YubiKey: the vault files are public, so the password is never typed on the work laptop.

Make the key on the work laptop, in PowerShell, with a passphrase:

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\work -C work
```

In `$HOME\.ssh\config`:

```
Host ansible-controller
  HostName 192.168.1.103
  User ansible
  IdentityFile ~/.ssh/work
  IdentitiesOnly yes
  StrictHostKeyChecking yes
```

A new laptop also needs the controller's host key, the same line as in [Laptop: SSH to the controller](#laptop-ssh-to-the-controller):

```powershell
Add-Content $HOME\.ssh\known_hosts '192.168.1.103 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIN7/JqYY7GI01EM9kvQxQYfSD4TaQSfjeMlM2uRvVqoe'
```

Put `work.pub` in `work_ssh_key` in `inventory/group_vars/all/main.yml` and merge it. The controller doesn't accept the new key until it's applied, so apply with a key it already takes: ask the agent on `code`, or from home `ssh ansible-controller sync` and `run apply --limit ansible-controller`. Then test with `ssh ansible-controller run held`. Replacing the key is the same; to take the access away, set `work_ssh_key: ""`.

## Backups

Every guest is backed up at 23:30 to Proxmox Backup Server (PBS), VM `217`. PBS stores the backups on Holocron over NFS, so they survive losing the Proxmox host.

PBS is set up by hand from these steps and is not managed by this repo: the controller is restored from PBS, so PBS has to be rebuildable without Ansible. It is not in the `ansible` pool, so the controller's token can't touch it.

|                         |                                                                                                          |
| ----------------------- | -------------------------------------------------------------------------------------------------------- |
| VM                      | `217`, name `pbs`, 2 cores, 4 GB RAM, 32 GB disk                                                         |
| Address                 | `pbs.hjem.sh`, `192.168.1.122`, MAC `BC:24:11:B4:B5:EA`                                                  |
| Web UI                  | `https://pbs.hjem.sh` (through Caddy) or `https://192.168.1.122:8007`, user `root@pam`                   |
| Login                   | `root@pam` with TOTP 2FA (step 11); the VM console asks only for the password; SSH is key-only (step 12) |
| Datastore               | `homelab` at `/mnt/pbs/homelab`, on Holocron's `proxmox-backup-server` share                             |
| Proxmox storage         | `pbs`, token `pve@pbs!pve`                                                                               |
| Retention               | 14 daily, 8 weekly, 6 monthly                                                                            |
| In the password manager | PBS root password, TOTP recovery keys, token secret, PBS fingerprint                                     |

The steps below set it up from scratch. After losing the Proxmox host, follow them too, with the changes in "After losing the Proxmox host".

### 1. Holocron: the share

Skip this if the share already exists (after losing only the Proxmox host, it does).

1. Shares → Add Share, name `proxmox-backup-server`.
1. Primary storage: the array (or one pool). Secondary storage: **none**, so the mover never moves the backup files. Don't touch the share from Unraid afterwards (no unBalance, no scripts).
1. NFS: Export **Yes**, Security **Private**, Rule:

   ```text
   192.168.1.122(sec=sys,rw,no_root_squash)
   ```

   `no_root_squash` is required: PBS creates the datastore as root and hands it to its `backup` user (uid 34). Without it, creating the datastore fails with `EPERM`.

1. Check in the Unraid terminal that the line has `no_root_squash` and no `all_squash`:

   ```sh
   grep proxmox-backup-server /etc/exports
   ```

### 2. Proxmox host: create `217`

As root on the Proxmox host (`ssh root@192.168.1.100`). Take the ISO name and SHA256 from https://www.proxmox.com/downloads/proxmox-backup-server and compare the checksum:

```sh
cd /var/lib/vz/template/iso
wget https://enterprise.proxmox.com/iso/proxmox-backup-server_<version>.iso
sha256sum proxmox-backup-server_<version>.iso
```

```sh
qm create 217 --name pbs --ostype l26 --machine q35 --bios ovmf \
  --efidisk0 local-zfs:1,efitype=4m,pre-enrolled-keys=0 \
  --cpu host --cores 2 --memory 4096 --balloon 0 \
  --scsihw virtio-scsi-single --scsi0 local-zfs:32,iothread=1,discard=on \
  --net0 virtio=BC:24:11:B4:B5:EA,bridge=vmbr0,firewall=1 \
  --ide2 local:iso/proxmox-backup-server_<version>.iso,media=cdrom \
  --boot 'order=scsi0;ide2' --agent 1 --onboot 1
qm start 217
```

### 3. PBS: the installer

Open `217`'s console in the Proxmox web UI and install with:

1. Target disk: the 32 GB disk, ext4.
1. Root password: a new one, saved in the password manager.
1. Hostname `pbs.hjem.sh`, IP `192.168.1.122/24`, gateway `192.168.1.1`, DNS `192.168.1.101`.

After it reboots, remove the ISO on the Proxmox host:

```sh
qm set 217 --ide2 none
```

### 4. UniFi: reserve `192.168.1.122`

Skip this on a rebuild: the reservation is already there. PBS sets its address itself; the reservation only stops DHCP from handing `.122` to something else.

1. Network → Client Devices → the client with MAC `bc:24:11:b4:b5:ea`.
1. Settings → IP Settings → Fixed IP Address `192.168.1.122`, name `pbs`, Apply.

### 5. PBS: updates

In the web UI (`https://192.168.1.122:8007`, `root@pam`):

1. Administration → Repositories: disable both `enterprise` repositories, Add → `No-Subscription`.
1. Administration → Updates → Refresh, then Upgrade. Reboot if it asks.
1. Remove the subscription popup with the same apt hook as the Proxmox host. It re-patches the UI after every update of `proxmox-widget-toolkit`. From the Proxmox host (asks for PBS's root password twice):

   ```sh
   scp /etc/apt/apt.conf.d/no-nag-script root@192.168.1.122:/etc/apt/apt.conf.d/
   ssh root@192.168.1.122 'apt-get install --reinstall -y proxmox-widget-toolkit && grep -c NoMoreNagging /usr/share/javascript/proxmox-widget-toolkit/proxmoxlib.js && systemctl restart proxmox-backup-proxy'
   ```

   The second line must print `2`. The hook only runs on the next apt install, so if that line didn't run, the popup comes back; run it again.

   If the host has no hook yet (a fresh Proxmox install), create it as in "Remove the subscription popup" in `docs/proxmox/proxmox.md` of the `homelab` repo. Reload the UI with Ctrl+Shift+R.

### 6. PBS: the datastore

In the web UI under Administration → Shell (or SSH as root):

```sh
apt install -y qemu-guest-agent
systemctl start qemu-guest-agent
mkdir -p /mnt/pbs
echo '192.168.1.30:/mnt/user/proxmox-backup-server /mnt/pbs nfs _netdev,hard 0 0' >> /etc/fstab
systemctl daemon-reload
mount /mnt/pbs
mountpoint /mnt/pbs && touch /mnt/pbs/test && rm /mnt/pbs/test &&
  proxmox-backup-manager datastore create homelab /mnt/pbs/homelab
```

`mountpoint` must say `/mnt/pbs is a mountpoint`. Otherwise nothing is created: the backups would land on PBS's own disk.

It must end with `Access time update check successful.` and `TASK OK`. If the atime check fails, use the disk path (`/mnt/diskN/proxmox-backup-server`) in the export and in fstab instead of `/mnt/user/...`.

### 7. PBS: jobs, user and token

Prune at 12:00, garbage collection at 12:30 and verify on Sundays at 13:00, all outside the 23:30 backup and the night's updates:

```sh
proxmox-backup-manager prune-job create homelab-prune --store homelab --schedule '12:00' \
  --keep-daily 14 --keep-weekly 8 --keep-monthly 6
proxmox-backup-manager datastore update homelab --gc-schedule '12:30'
proxmox-backup-manager verify-job create homelab-verify --store homelab --schedule 'sun 13:00' \
  --ignore-verified true --outdated-after 30
```

The user and token that Proxmox backs up with. A token only gets the rights its user also has, so both get the permission:

```sh
proxmox-backup-manager user create pve@pbs
proxmox-backup-manager user generate-token pve@pbs pve
proxmox-backup-manager acl update /datastore/homelab DatastoreBackup --auth-id 'pve@pbs'
proxmox-backup-manager acl update /datastore/homelab DatastoreBackup --auth-id 'pve@pbs!pve'
proxmox-backup-manager cert info | grep -i fingerprint
```

`generate-token` shows the secret only once. Save it and the fingerprint in the password manager.

### 8. Proxmox host: storage and backup job

As root on the Proxmox host:

```sh
pvesm add pbs pbs --server 192.168.1.122 --datastore homelab \
  --username 'pve@pbs!pve' --password '<token secret>' \
  --fingerprint '<fingerprint>' --content backup
pvesm status --storage pbs
```

The status must say `active`. Then the backup job: every guest except PBS itself (`217`, it is rebuilt from these steps, not restored) and `901`, mail on failure, retention left to PBS:

```sh
pvesh create /cluster/backup --schedule '23:30' --storage pbs --all 1 --exclude 217,901 \
  --mode snapshot --prune-backups keep-all=1 --notes-template '{{guestname}}' \
  --mailto <your email> --mailnotification failure --enabled 1
pvesh get /cluster/backup
```

### 9. Check

1. Test one small guest now instead of waiting for 23:30. It must end with `Backup job finished successfully`:

   ```sh
   vzdump 114 --storage pbs --mode snapshot
   ```

1. The next morning, in the PBS web UI under Datastore → `homelab` → Content: every guest has a backup from 23:30.

### 10. PBS: mail and update notices

PBS is updated by hand: Administration → Updates → Upgrade in the web UI, then a reboot if a new kernel came in, outside 23:30 and 12:00–13:00. PBS only mails about pending updates with a subscription, so a timer asks for it at 05:00.

1. Configuration → Notifications: disable `mail-to-root` and `default-matcher`. Add an SMTP target `fastmail` (`smtp.fastmail.com`, TLS, your username and app password, from `pbs@<your domain>`, recipient `root@pam`) and a matcher `fastmail-matcher` (target `fastmail`) that drops the daily success mails. Its rules: "All rules match", Match Field `type` = `gc`, `prune`, `verify`, Match Severity `info`, and tick "Invert match". Failed prune, GC and verify jobs (severity `error`) and everything else, such as update notices, still get mailed.
1. Configuration → Access Control → User Management → `root@pam` → E-Mail: your address. Then Test on the `fastmail` target.
1. In the shell, the daily check. It runs `apt update` and mails each new package version once:

   ```sh
   cat > /etc/systemd/system/pbs-update-notify.service <<'EOF'
   [Unit]
   Description=Refresh apt and mail new PBS package updates
   After=network-online.target

   [Service]
   Type=oneshot
   ExecStart=/usr/sbin/proxmox-backup-debug api create /nodes/localhost/apt/update --notify true
   EOF
   cat > /etc/systemd/system/pbs-update-notify.timer <<'EOF'
   [Unit]
   Description=Daily PBS update check with mail

   [Timer]
   OnCalendar=*-*-* 05:00:00
   Persistent=false

   [Install]
   WantedBy=timers.target
   EOF
   systemctl daemon-reload
   systemctl enable --now pbs-update-notify.timer
   systemctl start pbs-update-notify.service
   systemctl status pbs-update-notify.service --no-pager
   ```

   The status must show `TASK OK` and `status=0/SUCCESS`.

### 11. PBS: two-factor login

Configuration → Access Control → Two Factor Authentication:

1. Add → TOTP: scan the code into the authenticator app, enter a code and the root password.
1. Add → Recovery Keys: save them in the password manager. PBS shows them once.

TOTP, not a YubiKey: WebAuthn is bound to one address, and the UI is reached as both `pbs.hjem.sh` and `192.168.1.122:8007`. The backup job logs in with the token, which 2FA doesn't touch. Locked out: log in on `217`'s console in Proxmox (password only), `proxmox-backup-manager user tfa list root@pam`, then `proxmox-backup-manager user tfa delete root@pam <id>`.

### 12. PBS: SSH key-only login

1. From the laptop: `ssh-copy-id root@192.168.1.122`
1. Check the key works: `ssh -o PasswordAuthentication=no root@192.168.1.122 true && echo ok`
1. On PBS:

   ```sh
   cat > /etc/ssh/sshd_config.d/10-no-password.conf <<EOF
   PermitRootLogin prohibit-password
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   EOF
   sshd -t && systemctl reload ssh
   ```

1. Check from the laptop that passwords are refused: `ssh -o PubkeyAuthentication=no root@192.168.1.122`

NB. The key is on a hardware token. Without it, use `217`'s console in Proxmox.

### 13. PBS: Pushover alerts

Warnings and errors (failed backup, verify or GC) also go to Pushover, on top of mail. The steps are in the `homelab` repo, `docs/proxmox/proxmox.md`, "Pushover alerts"; on PBS the UI is Configuration → Notifications.

On PBS, the datastore's notification mode (Datastore → `homelab` → Options) stays on the global notification settings, so its jobs go through these matchers.

### After losing the Proxmox host

The backups are still on Holocron. The LAN has no DNS until AdGuard is restored, and UniFi blocks every other DNS server. Until then, pause the `Block other DNS` policies in UniFi and use `9.9.9.9` as the DNS server on the Proxmox host, PBS and the laptop. Rebuild in this order:

1. Install Proxmox. Do "Proxmox host: user, token and pool for Ansible" and "Proxmox host: monitoring token for Prometheus" from "Bootstrap": they give new token secrets, and the install gives the host a new CA.
1. Do steps 2, 3 and 5 above (create `217`, install, updates). Skip 1 and 4: the share and the reservation still exist.
1. Step 6, but attach the existing datastore instead of creating a new one, with `--reuse-datastore true` on the last command:

   ```sh
   proxmox-backup-manager datastore create homelab /mnt/pbs/homelab --reuse-datastore true
   ```

1. Step 7 in full: the jobs, the user and a **new** token (the old secret went with the old PBS). Save the new secret and fingerprint.
1. Steps 8 and 10 to 13: storage, backup job, mail, update notices, two-factor login, SSH and Pushover alerts. The host's own mail and Pushover alerts are in the `homelab` repo, `docs/proxmox/proxmox.md`.
1. On the Proxmox host, list the backups and restore AdGuard and `113` first, with their own IDs. AdGuard's is the `vmid` in `inventory/host_vars/adguard/main.yml`. `113` is not in the `ansible` pool:

   ```sh
   pvesm list pbs
   pct restore <adguard> pbs:backup/ct/<adguard>/<time> --storage local-zfs --pool ansible
   pct start <adguard>
   pct restore 113 pbs:backup/ct/113/<time> --storage local-zfs
   pct start 113
   ```

   Once AdGuard answers, set the DNS servers back to `192.168.1.101` and turn the UniFi policies on again.

1. On the laptop, point the repo at the new host, as in "Laptop: CA and vault": copy the new CA into `files/pve-root-ca.pem` and PBS's new certificate into `files/pbs-proxy.pem` (`roles/caddy/README.md`), put the new token secrets in the vault (`.venv/bin/ansible-vault edit inventory/group_vars/all/vault.yml`), commit, push, then `ssh ansible-controller sync`.
1. On the Proxmox host, bring back the NFS mounts that Jellyfin, Navidrome and drtv-dl get their media from (`/mnt/movies`, `/mnt/series`, `/mnt/music`); without the directories, those guests don't start. Their lines are in `/etc/fstab` in the host's config backup (homelab `docs/proxmox/proxmox.md`, "Config backup"). Create the directories, add the lines, then `systemctl daemon-reload` and `mount -a`.
1. Restore every other guest with its own ID, **into the `ansible` pool** (the pool membership isn't in the backup, and without it the controller's token can't manage the guest). Restore the VM template `903` first and re-run its ACL line from "Bootstrap" (`pveum acl modify /vms/903 ...`):

   ```sh
   pct restore <id> pbs:backup/ct/<id>/<time> --storage local-zfs --pool ansible
   qmrestore pbs:backup/vm/<id>/<time> <id> --storage local-zfs --pool ansible
   ```

   First turn `onboot` off on every restored guest whose ID isn't a `vmid` in `inventory/host_vars/` (`pct set <id> --onboot 0`, `qm` for a VM): an old guest kept from a rebuild has the same MAC as the new one, and its backup may be from when it still ran. Home Assistant (`200`) is the exception. Then start the rest (`pct start <id>` / `qm start <id>`), or reboot the host so `onboot` starts them in order.

1. From the laptop, apply the three guests that keep a copy of the new tokens or certificates (the nightly deploy skips every night until `113` has them), then check. The check should show nothing to do:

   ```sh
   ssh ansible-controller run apply --limit ansible-controller,grafana-loki,caddy
   ssh ansible-controller run check
   ```

## Accepted risks

1. The controller key is root on every LXC and passwordless-sudo `emil` on every VM. Whoever holds `113` holds the fleet. SSH to `113` is key-only, from `.103`, `192.168.10.42` (`fw13` on Trusted), `.102` and `.225`.
1. The vault password sits in plain text in `/home/ansible/.vault-pass` (0600). It and the controller key reach Holocron in `113`'s nightly backup.
1. The agent key on `code` has no passphrase. It can run `sync`, `check`, `apply`, `verify`, `held`, `weekly` and `nightly --dry-run`, not `provision`, `migrate`, `hold` or `release`. With a `gh` login on `code`, an agent can't push to `main` (the ruleset requires a PR with a passing `lint`), but it can open and merge its own PR and then apply it; "I merge" is a process rule, not a technical one.
1. Whoever holds your Claude account can start sessions on `code` from claude.ai, which run commands as `emil` (passwordless sudo, and the `docker` group) with that key, the `gh` login, the tokens in `~/.config/homelab/` and the Proxmox token in the homelab clone (`roles/claude_code/README.md`).
1. New guests' host keys are trusted on first scan, over the LAN, right after creation.
1. The token's `VM.Allocate` on the pool can delete pool guests. No task uses `state: absent`.
1. The firewalls are inside the guests (UFW, and DOCKER-USER for published Docker ports), so root on a guest can turn its own off. Jellyfin, Mosquitto, AdGuard's DNS, Caddy, WireGuard's UDP port and Talk's TURN port stay open to the whole flat LAN, for the clients that use them directly.
1. unattended-upgrades takes every origin, so third-party apt repos are not pinned. Lists refresh at 00:30, installs run at 01:00 and guests reboot at 02:00 when needed.
1. The work key runs on a laptop you don't control. Whoever has it unlocked on the laptop, with its WireGuard tunnel up, can run any of your controller commands, `provision` and `migrate` included: not new code, but enough to stop guests or hold the nightly deploy. Revoke it by emptying `work_ssh_key` and applying the controller, from home or through the agent key on `code`.
1. Nextcloud AIO updates itself daily at 05:00 on the beta channel, as upstream recommends, outside Renovate's delay and review.
1. The repo is public: IPs, MACs and public keys are visible, and the vault files can be attacked offline. The vault password must be long and random.
1. Python packages are pinned by version, not hash. The Ansible collections come from GitHub, pinned by commit, and are not signature-checked.
1. Caddy's and Gatus's Go and xcaddy downloads, the AdGuard Home download, the Forgejo and Navidrome binaries, the Claude Code binary, uv and the Temurin JDKs on `code` are checked against the checksums upstream publishes, fetched at apply time over HTTPS, not pinned in the repo. A compromised upstream release passes, and an outage blocks that apply. The other GitHub downloads (the Gatus source, WGDashboard, Homepage, Zigbee2MQTT, MySpeed, BentoPDF) are trusted on HTTPS alone.
1. A merged Renovate PR goes live at the next 04:30 deploy, breaking changes included. Minor, patch and digest updates merge without review; `lint` checks syntax and style, not whether the new version works.
1. A nightly deploy that breaks a guest is held and alerted, not rolled back; the guest stays broken until you fix it. The report shows which commits it broke on, not why.
1. OS updates have no automatic rollback. Last night's 23:30 backup, taken before the 01:00 updates, is the rollback; restore it by hand.
1. Gatus runs on the same Proxmox host it watches, so a host outage is caught only by the host's healthchecks.io ping (homelab `docs/proxmox/proxmox.md`, Down alert). It alerts by email after 15 minutes, and a WAN outage looks the same.
1. Gatus (`124`) is the one guest allowed past the LAN's DNS block, to `9.9.9.9`, so its alerts still go out when AdGuard is down.
1. Third-party apt repos (Docker, Jellyfin, Mosquitto) can ship a major through unattended-upgrades, outside Renovate.
1. Backups are on Holocron, in the same house, with no off-site copy. PBS doesn't encrypt them; Holocron's disk encryption covers stolen or discarded disks, not access to the running Holocron or the share.
1. The runners on `ci` (`219`, `roles/github_runner`) run whatever reaches a branch of sift or litbo, Renovate's dependency bumps and server images included, on the LAN; the one for contract jobs (`ci`) as a user in the `docker` group. Each holds no token but its own runner registration.
1. Forgejo (`127`, `roles/forgejo`) keeps a read-only GitHub token for all your repositories, private ones included, in its database. Root on that guest, or its PBS backup, can read every private repository's code; the token can't push.
1. PBS doesn't hold the NFS-backed app data (Immich library, Nextcloud data, books) or Jellyfin's and Navidrome's media; backing those up is Holocron's job.

## Resources

1. https://docs.ansible.com/projects/ansible/latest/
1. https://docs.ansible.com/projects/ansible/latest/collections/community/proxmox/
1. https://pve.proxmox.com/pve-docs/chapter-pveum.html
1. https://docs.renovatebot.com/
