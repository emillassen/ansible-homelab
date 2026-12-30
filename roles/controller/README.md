# controller

The Ansible controller, LXC `113` at `192.168.1.103`. The role installs the `ansible` user, its SSH key, the controller's host key (both restored from the vault, so a rebuilt `113` keeps its identity), and the `ansible-sync`, `ansible-run`, `agent-shell` and `ansible-nightly` commands, and the nightly deploy's timers (project README "Nightly deploy").

What Ansible can't do here is in the bootstrap section of the [project README](../../README.md#bootstrap): creating the LXC, the UniFi reservation, the Proxmox token, and the vault password.

## Who can run what

| Key                      | Login on `113` | Allowed                                                                                                                                                   |
| ------------------------ | -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| yours                    | `root`         | anything                                                                                                                                                  |
| yours                    | `ansible`      | `sync`, `run check`, `run apply`, `run verify`, `run provision`, `run migrate`, `run nightly`, `run hold`, `run release`, `run held`, `run weekly`        |
| your work key            | `ansible`      | the same as yours, from WireGuard (`wireguard_lan_ip`) only, when `work_ssh_key` is set; empty it and apply the controller to revoke                      |
| `code-ansible`           | `ansible`      | `sync`, `run check`, `run apply`, `run verify`, `run held`, `run weekly`, `run nightly --dry-run`, from `code` (`.225`) only, when `agent_ssh_key` is set |
| the controller's own key | `root`         | anything (the controller manages itself)                                                                                                                  |

Every call through `agent-shell` is logged to the journal with the tag `agent-shell`:

```sh
journalctl -t agent-shell
```

## Stopping a run

Ctrl-C on `ssh ansible-controller run …` ends the play within a few seconds. If `run` reports `busy` and nothing should be running, look on the Proxmox host:

```sh
pct exec 113 -- pgrep -af ansible-playbook
pct exec 113 -- pkill -f ansible-playbook
```

## Rebuild `113`

The nightly deploy's holds (`~/nightly/held/`) and its record of each guest's last deploy and of an apply that was cut off (`~/nightly/state.json`) are only on `113`. Without them a held guest is deployed the first night, so they move to the new `113` by hand. A restore from PBS (project README, "Backups") brings them back as they were at 23:30: before the next 04:30, hold again every guest you have held since. This is for a rebuild.

1. On the Proxmox host, stop the old `113`'s nightly deploy, wait until no run is going, and save them. The archive's listing should show `held` (and `state.json` once a night has run):

   ```sh
   pct exec 113 -- systemctl stop ansible-nightly.timer
   pct exec 113 -- systemctl is-active ansible-nightly.service
   pct exec 113 -- sh -c 'cd /home/ansible && tar -czf - $(ls -d nightly/held nightly/state.json 2>/dev/null)' > /root/nightly-state.tgz
   tar -tzf /root/nightly-state.tgz
   ```

   `is-active` has to say `inactive` before the `tar`; if it says `active`, a run is going, so wait and ask again.

1. Stop the old `113`, then destroy it in the Proxmox UI.
1. Run every block in [Bootstrap](../../README.md#bootstrap) from "Create `113`" on. The keys, the vault and the UniFi reservation are reused. The bootstrap starts the nightly timer, so don't let it run across 04:30, and stop the timer straight after:

   ```sh
   pct exec 113 -- systemctl stop ansible-nightly.timer
   ```

1. Put them back:

   ```sh
   pct push 113 /root/nightly-state.tgz /tmp/nightly-state.tgz
   pct exec 113 -- runuser -u ansible -- tar -C /home/ansible -xzf /tmp/nightly-state.tgz
   ```

1. Check that `ssh ansible-controller run held` lists what was held, then start the timer again:

   ```sh
   pct exec 113 -- rm /tmp/nightly-state.tgz
   pct exec 113 -- systemctl start ansible-nightly.timer
   ```

   If the old `113` was gone before step 1, there is nothing to put back. Gatus's "Weekly todo" (its last push, or the Pushover alert) is a clue to what was held, but only as of that push. Keep the timer stopped until you've held again (`run hold <guest> <reason>`) every guest that should be, including any you held since.

## Resources

1. https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT
1. https://docs.astral.sh/uv/
