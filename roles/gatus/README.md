# gatus

[Gatus](https://github.com/TwiN/gatus) checks the homelab every minute and alerts through Pushover. It replaced Uptime Kuma on `124` in December 2026, so the monitors are YAML in this repo instead of rows in a database.

## Monitors

- `gatus_endpoints` in `defaults/main.yml`: one line per HTTP check. Up is a connection and any status under 300 after redirects (without `[CONNECTED]`, a refused connection's status 0 counted as up until 2026-12-02); down after 3 failures in a row (so a Caddy restart doesn't alert), up again after 1 success. Add a line, open a PR, and the next apply (or the nightly) writes the config and restarts Gatus.
- `gatus_push_endpoints`: the controller's pushes (Verify, Nightly result, Nightly ran, Weekly todo), group `Ansible`. They go down on the first failed push or when nothing arrives within `heartbeat`. Weekly todo alerts on every down push, not only the first.

  The heartbeat is weaker than Kuma's: Gatus checks it only once per interval (25 h, 8 days), looking back one interval, so a missed push alerts after up to twice the interval, and a single missed day goes unnoticed if the next push arrives before the check. Accepted (Codex review, 2026-12-02): a missed nightly is still caught by `Nightly ran`, which pushes down itself; the gap is a controller that is off for about a day.

  The pushed message goes into the alert's JSON with only quotes escaped, so `scripts/nightly` flattens it to one line without backslashes. Keep messages that way.

Alerts post straight to Pushover's API as a custom request, not through Gatus's Pushover provider, which leaves out the pushed message (failing hosts, held guests, open PRs). They read `🔴 Down: Name <message>` and `🟢 Up: Name`, in plain text (no `html=1`, which would mangle a message with `<` or `&`). Pushover cuts messages at 1,024 characters; pushed messages are at most 250. Discord was replaced in December 2026 (age verification and ads); ntfy lost on iPhone reliability and has no iOS critical alerts.

The dashboard has no login; it is read-only and only reachable on the LAN through Caddy (`gatus.hjem.sh`). Pushes need the bearer token.

## Secrets

All three come from the vault, written to `/etc/gatus/env` (root, 0600) and read into the config from the environment:

- `vault_gatus_pushover_token`: the API token of a Pushover application (pushover.net → Create an Application, named Gatus).
- `vault_gatus_pushover_user`: your Pushover user key, from the pushover.net dashboard.
- `vault_gatus_push_token`: the token the controller sends on every push; any random string (`openssl rand -base64 32 | tr -d '/+=' | cut -c1-32`).

## Build

Gatus publishes no binaries, only a container image, and needs a newer Go than Debian's. The role downloads the pinned Go (checked against go.dev's checksum) and the pinned source tag, builds a static binary into `/usr/local/bin/gatus` and writes `build-spec`, so a Renovate bump or a revert builds again. The Go, source and module caches (about 1.5 GB) are removed after each build.

The build needs about 2.5 GB of memory with two jobs (tested 2026-12-02: killed at 2 GB, fine at 3 GB), hence `memory: 3072` for `124`. Gatus itself uses tens of MB. Memory changes only take effect with `run provision --limit uptime-kuma`.

Its DNS is AdGuard plus `gatus_fallback_dns` (9.9.9.9), which a gateway rule lets only this host reach on port 53, so alerts still go out when AdGuard is down.

## Resources

1. https://github.com/TwiN/gatus
1. https://github.com/TwiN/gatus#external-endpoints
1. https://github.com/TwiN/gatus#configuring-custom-alerts
