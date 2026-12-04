# claude_code

VM `code` (`218`, `192.168.1.225`): Claude Code, run as a Remote Control server per project, so sessions are started and driven from claude.ai/code or the Claude app. It replaces Hermes on `207`.

- The binary is pinned in `defaults/main.yml` (Renovate, npm `@anthropic-ai/claude-code`) and checked against the checksum in Anthropic's manifest. Its auto-updater is off (`/etc/claude-code/managed-settings.json`). An update restarts the servers, which ends running sessions at the 04:30 deploy; `claude --resume` in the project picks a conversation up again.
- `claude-remote-control@<project>` runs `claude remote-control --spawn worktree` as `emil` in `~/code/<project>`, so each new session gets its own git worktree. It restarts on a crash and comes back after a reboot. A session that was running is lost, but its conversation stays on disk.
- Each project in `claude_code_projects` is cloned once, from `claude_code_repos`, and then left alone.
- The first apply makes `~/.ssh/ansible-controller`, the agent key for the controller, and prints it. It reaches `113` only through `agent-shell agent` (project README "`code`: the agents' key").

Nothing here is copied from `207`; Hermes's data stays there.

## After the first apply

Log in, trust the project and enable Remote Control once, as `emil` on `code` (each needs a terminal):

```sh
ssh -t emil@<code> claude auth login
ssh -t emil@<code> 'cd ~/code/ansible-homelab && claude'   # accept the trust prompt, then /exit
ssh -t emil@<code> gh auth login                          # HTTPS, for pushing and PRs
ssh emil@<code> sudo systemctl start claude-remote-control@ansible-homelab
ssh -t emil@<code> 'cd ~/code/ansible-homelab && claude remote-control'   # answer y, then 2 (worktree)
```

The service can't answer "Enable Remote Control?" itself and exits until you have; it retries every 30 s, so it starts on its own once you answer. The manual run then stops with "already served", which is expected.

Until the login, the unit is skipped (its condition on `~/.claude/.credentials.json` fails), `run verify` reports it inactive, and each apply reports it changed.

A new project: add it to `claude_code_projects` and `claude_code_repos`, apply, then trust it as above and start its unit.

## Cutover from Hermes

1. Once `code` works on its temporary address, stop Hermes: `qm shutdown 207 && qm set 207 --onboot 0` on the Proxmox host.
1. In UniFi, move the `192.168.1.225` reservation to `mac_production` from `inventory/host_vars/code/main.yml`.
1. Set `net_production: true` and `ansible_host: 192.168.1.225`, remove the `hermes.hjem.sh` block from `roles/caddy/templates/Caddyfile.j2`, commit, push, then:

   ```sh
   ssh ansible-controller sync
   ssh ansible-controller run provision --limit code
   ssh ansible-controller run apply --limit code
   ssh ansible-controller run apply --limit caddy
   ```

1. Delete `207` once you're sure nothing on it is needed.
