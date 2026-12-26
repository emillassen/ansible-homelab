# Agents

Rules for any coding agent in this repo (Claude Code, Codex, others). `CLAUDE.md` only imports this file. How the homelab works is in `README.md` and each role's `README.md`; read the relevant one before changing a role.

## Asking first

- `run apply`, `run weekly` (it pushes to Gatus) and merging a PR need the user's go-ahead for that exact step or PR. "Do everything" is not a go-ahead to merge. `sync`, `run check`, `run verify`, `run held` and `run nightly --dry-run` are fine without asking.
- `provision`, `migrate`, `hold`, `release` and `nightly` (except `--dry-run`) are the user's only; the agent key on `code` can't run them.
- Never push to `main`: open a PR, and `lint` must pass. Once the user approves the merge: `gh pr merge <n> --squash --auto`, never `--admin`. GitHub deletes the branch.
- Markdown is formatted with Prettier's defaults (no config committed); `lint` checks it. Run `npx --yes "prettier@$(awk '/PRETTIER_VERSION:/{print $2}' .github/workflows/lint.yml)" --write --no-config --no-editorconfig <file>` before opening a PR: the version `lint` uses.
- UniFi: reading is fine. The user makes every change, DHCP reservations included, in the UniFi UI: give them the exact steps for one change at a time, then check it with a fresh read. Homelab's `unifi-firewall-change` skill says how (reservations, renames and forgets: `unifi-audit`). Leave the plugin's write tools off.
- Vault edits wait for the user's YubiKey at home. Never suggest typing the vault password on the work laptop.

## Before starting

The user runs several sessions in parallel. Before adding a project, folder or service, `git fetch` and check `git log origin/main` and `gh pr list --state all` for the same work, and ask whether another session already has it.

## Driving the controller from `code`

- `ssh ansible-controller <verb>` (README, top).
- "busy: another sync or run holds the lock" between 04:30 and about 05:00 is the nightly deploy. Retry after it ends.
- The nightly deploy skips the controller (113), so a change to `scripts/` or `roles/base` shows as `changed` on 113 in `run check` until `run apply --limit ansible-controller` (ask first).
- Don't `run apply` on `code` from a session on `code`: a Claude Code or uv update in the `claude_code` role restarts Remote Control, which ends every session there and can cut the apply off halfway. For a full apply use `--limit 'all:!code'`, and leave `code` to the user's laptop or the nightly deploy.
- `sync` only takes `main`, so `run check` can't test a branch. Before the merge there is only `lint` and review; after it, `sync` prints the commit it took, then `run check --limit <host>`.
- `code` can't SSH to the guests (UFW allows only the controller and the laptops). Read their logs and metrics through Grafana instead, with the Viewer token in `~/.config/homelab/grafana-token` (homelab's `grafana` skill, `~/code/homelab/.agents/skills/grafana/SKILL.md`), before asking the user to run something. Root on 113 is via the Proxmox web UI shell, then `pct enter 113`.
- The work laptop's key runs only the controller's verbs, through WireGuard, and logs in to no guest (README, "Work access").
- From the laptop at home, a burst of SSH logins to the controller trips UniFi IPS ("Scanning Activity") and SSH times out, while ping still answers. Offer to run the step from `code` instead, or wait it out. IPS has no suppression, by choice.

## New Remote Control project on `code`

`roles/claude_code/README.md` has the steps. Without a terminal, for the trust and start steps: set `projects["/home/emil/code/<p>"].hasTrustDialogAccepted = true` and `remoteControlSpawnMode: "worktree"` in `~/.claude.json`, then `sudo systemctl enable --now claude-remote-control@<p>`. `--spawn worktree` needs at least one commit in the folder.

When the user asks for a new project that has no repo yet, do it from any session on `code`: `git init ~/code/<p>`, make a first commit, then the steps above. Don't create the GitHub repo: the `gh` token has no Administration, so the user makes it. Once it exists, push to it over HTTPS (`git remote add origin https://github.com/emillassen/<p>.git`; `gh` is the credential helper, and SSH fails because `code` doesn't know GitHub's host key), and add the project to `claude_code_projects`, `claude_code_repos` and `verify_units` in a PR. Until then, `run verify` doesn't check the unit and a Claude Code update doesn't restart it. A project that won't get a GitHub repo goes in `claude_code_projects` and `verify_units` only (local-only, `roles/claude_code/README.md`).

## `gh` on `code`

- `--delete-branch` on `gh pr merge` or `gh pr close` fails: it tries to check out `main`, which another worktree has. After a close, delete the branch with `git push origin --delete <branch>`.
- `gh pr edit` fails on Projects (classic). Use `gh api -X PATCH repos/emillassen/ansible-homelab/pulls/<n> -f title=... -f body=...`.

## Reviews with Codex

A whole-repo `codex -p deep exec` review runs out of the ChatGPT quota before it reports. Split it into three runs: (1) `playbooks/`, `scripts/`, bootstrap, inventory, workflows, `roles/controller`; (2) the shared roles and every `migrate_*.yml`; (3) the service roles, skipping `roles/drtv_dl/files/`. Capture with `-o <file>` and tell it not to spawn subagents or load skills. `codex review --uncommitted` on a diff is cheap.

## Model routing

The user-level `model-routing` skill has the table. A role edit or a new service is Sonnet at medium, tested with `run check` once it's merged. Planned on Opus at high and reviewed by Codex before the merge, because the nightly deploy applies whatever is on `main` at 04:30: `migrate_*.yml` and database major upgrades (dump and restore), the controller's lock and the nightly deploy, `base` (SSH, UFW, keys), WireGuard, Caddy, the vault, and backups. Other Renovate bumps are Codex `cheap`. An upgrade that needs a procedure (README, "Apply a Renovate PR") is merged only once the user has put its guest on hold.
