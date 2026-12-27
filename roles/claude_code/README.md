# claude_code

VM `code` (`218`, `192.168.1.225`): Claude Code, run as a Remote Control server per project, so sessions are started and driven from claude.ai/code or the Claude app. It replaces Hermes on `207`.

- The binary is pinned in `defaults/main.yml` (Renovate, npm `@anthropic-ai/claude-code`) and checked against the checksum in Anthropic's manifest. Its auto-updater is off (`/etc/claude-code/managed-settings.json`). An update restarts the servers, which ends running sessions at the 04:30 deploy; `claude --resume` in the project picks a conversation up again.
- `claude-remote-control@<project>` runs `claude remote-control --spawn worktree` as `emil` in `~/code/<project>`, so each new session gets its own git worktree. It restarts on a crash and comes back after a reboot. If the kernel runs out of memory it kills one process, usually a build, and the server and its other sessions go on (`OOMPolicy=continue`). A session that was running is lost, but its conversation stays on disk.
- Each project in `claude_code_projects` with an entry in `claude_code_repos` is cloned once and then left alone. One without is local-only (below).
- Model defaults are in `defaults/main.yml`: `claude_code_settings` is merged into `~/.claude/settings.json` (Claude Code starts on Opus at medium effort in auto mode, doesn't load the account's claude.ai connectors, and asks before any root command on Home Assistant), and Codex gets its base model as the first keys of `~/.codex/config.toml` (`files/codex-model-keys.py` drops other top-level copies of `model`, `model_reasoning_effort` and `review_model`, keeps everything else, and fails rather than write a file that would change anything else) plus one `~/.codex/<name>.config.toml` per profile (`codex -p deep|milestone|cheap`), which the role owns outright. Each apply puts them back, so change them there, not with `/model`.
- An 8 GB `/swapfile` (`tasks/swap.yml`) takes what sits idle: sessions, Gradle daemons and old files in `/tmp`, which is tmpfs. It isn't room for a second big build; one that needs it is slow. To resize it, on `code` with enough free memory: `sudo swapoff /swapfile && sudo rm /swapfile`, change `claude_code_swap_size`, then apply.
- The `unifi-network` plugin is off by default, because every session starts its own copy of its MCP server (about 150 MB). `homelab` and `ansible-homelab` turn it on in their `.claude/settings.json`.
- The first apply makes `~/.ssh/ansible-controller`, the agent key for the controller, and prints it. It reaches `113` only through `agent-shell agent` (project README "`code`: the agents' key").

## After the first apply

The first apply installs `gh` and then stops at "Clone the projects": the private repos need its login. `gh` logs in with a fine-grained token, not a classic one. Make it for all repositories, with no expiration, and:

- Contents, Pull requests and Workflows: read and write.
- Actions and Commit statuses: read-only.
- No Administration.

Fine-grained tokens can't read check runs, so `gh pr checks` fails on a private repo such as sift. Use `gh run list --branch <branch>` and `gh run watch` instead. Then log in with it, let it authenticate Git, and apply again:

```sh
ssh -t emil@<code> gh auth login --with-token             # paste the token; also for pushing and PRs
ssh -t emil@<code> gh auth setup-git
ssh ansible-controller run apply --limit code
```

Then log in to Claude, trust the project and enable Remote Control once, as `emil` on `code` (each needs a terminal):

```sh
ssh -t emil@<code> claude auth login
ssh -t emil@<code> 'cd ~/code/ansible-homelab && claude'   # accept the trust prompt, then /exit
ssh emil@<code> sudo systemctl start claude-remote-control@ansible-homelab
ssh -t emil@<code> 'cd ~/code/ansible-homelab && claude remote-control'   # answer y, then 2 (worktree)
```

The service can't answer "Enable Remote Control?" itself and exits until you have; it retries every 30 s, so it starts on its own once you answer. The manual run then stops with "already served", which is expected.

Until the login, the unit is skipped (its condition on `~/.claude/.credentials.json` fails), `run verify` reports it inactive, and each apply reports it changed.

A new project: add it to `claude_code_projects` and `claude_code_repos`, and its unit to `verify_units` in `inventory/host_vars/code/main.yml` (without that, `run verify` never checks it). Apply, then trust it as above and start its unit.

A local-only project (no remote, such as `unbound`): add it to `claude_code_projects` only, and make the folder on `code` yourself with at least one commit. The role doesn't clone it, but it still gets a unit, restarts with the others after a Claude Code update, and goes in `verify_units`. Nothing outside `code` has a copy of it.

Removing a project: take it out of `claude_code_projects`, `claude_code_repos` and `verify_units`. The role leaves what it made, so on `code` run `sudo systemctl disable --now claude-remote-control@<p>`, then delete `~/code/<p>`, its entry under `projects` in `~/.claude.json` and `~/.claude/projects/-home-emil-code-<p>` (its conversations). The GitHub repo is yours to archive or delete.

## What else sessions get

- uv and uvx in `~/.local/bin`, checked against the release's checksum (the `unifi-network` plugin starts with `uvx`). A uv update restarts the servers, like a Claude Code update: each server's `uvx` would otherwise keep running the replaced binary, and needrestart would fail verify and hold `code`.
- Node and npm (Ubuntu's), and Codex (`npm install -g`). Its model and profiles are the model defaults above.
- Docker (Ubuntu's `docker.io` and `docker-compose-v2`) for sift's `testenv`, with `emil` in the `docker` group. Docker's rules come before UFW and this VM has no DOCKER-USER filter, so `daemon.json` makes `127.0.0.1` the default address for a published port: `ip` for the default bridge, and `default-network-opts` (`host_binding_ipv4`) for the networks Compose makes. A network made before this keeps its old binding until it is recreated (`testenv/down`, then `up`; `down` also deletes the test data, as it always does).
- For sift: Temurin 17 and 21 in `~/.jdks/<tag>`, with the links `jdk-17` and `jdk-21`, and the Android SDK in `~/Android/Sdk`: the command-line tools once, then the packages in `claude_code_android_packages`. Gradle fetches anything else a build needs. A new JDK tag is unpacked next to the old one and the link moves; delete the old directory by hand.
- The user skills, linked into `~/.claude/skills` and `~/.agents/skills` by `user-skills/link-skills.sh` on every apply. They come from a second homelab clone, `claude_code_skills_clone` (`~/.local/share/homelab-skills`), which the role resets to `main` each time, so a merged skill change reaches every session by the next nightly deploy. If GitHub can't be reached, the apply passes and keeps serving the last `main` it has; without a clone yet, it fails. Don't edit skills there; the working clone in `~/code/homelab` is for that, and its branches and unpulled `main` don't affect what sessions load.

Still by hand, after the logins above: `codex login --device-auth`, and a Proxmox token in the homelab clone's `.claude/settings.local.json`.

The tokens in `~/.config/homelab/` (mode 600) come from the vault through `claude_code_homelab_tokens` in `host_vars/code`: `ha-token` (`vault_ha_token`, a long-lived Home Assistant token) and `grafana-token` (`vault_grafana_token`). The Grafana one belongs to a service account `agents` with the Viewer role and no expiry (Administration, Users and access, Service accounts); sessions query Loki and Prometheus through `https://grafana.hjem.sh/api/ds/query` with it instead of SSH to the guests. A token removed from the dict stays on `code` until you delete the file.

## Hermes

`code` took over Hermes's `192.168.1.225` on 2026-12-04: the UniFi reservation is on the MAC it was built on, so `mac_temp` and `mac_production` are the same. Hermes's VM `207` was deleted the same day.
