# forgejo

A read-only copy of every GitHub repository, at https://git.hjem.sh (LAN only, login required). GitHub stays where the code lives and where pushes, pull requests, CI and Renovate happen; this is the copy that's still here if GitHub is down, locks the account or changes its terms.

Forgejo runs from its pinned release binary, checked against the release's `.sha256`, with SQLite, as the `forgejo` user. The `.sha256` is fetched once per version and kept in `/var/cache/ansible-forgejo`, so an apply without a new version doesn't need Codeberg. No SSH, LFS, Actions, mail or sign-ups; `app.ini` is root's and only readable by Forgejo, so it can't add settings of its own.

## Mirrors

Every apply asks GitHub for the repositories `forgejo_github_owner` owns, forks and archived ones included, and creates a pull mirror under `emil` for each one missing. Forgejo pulls each one every hour (`forgejo_mirror_interval`). Mirrors are private, and an apply fails on one that isn't a private pull mirror any more (converted to a regular repository, or made public), after creating any missing ones. They hold code, branches and tags only: issues, pull requests, releases and wikis aren't copied. A repository deleted or renamed on GitHub keeps its old mirror here, which stops syncing (and fails the check below) until you delete or rename it in the web UI.

`forgejo-mirror-check.timer` runs at 07:00, before the 07:30 verify. It fails when Forgejo logged a failed mirror sync in the last 26 hours (`forgejo_mirror_check_hours`), or when there are no mirrors at all, and `verify` reports the failed unit to Gatus. What failed is in its journal, and in the web UI under Site administration → System notices, where you can delete old notices once fixed:

```sh
journalctl -u forgejo-mirror-check
systemctl start forgejo-mirror-check   # check again
```

## The GitHub token

`vault_forgejo_github_token` is a fine-grained personal access token: Resource owner your account, Repository access "All repositories", permissions Contents read-only (Metadata read-only comes with it), and the longest expiry you're comfortable with. GitHub mails you before it expires.

Each mirror stores the token it was created with. After rotating it, put the new one in the vault and apply (that covers mirrors created later), then for each existing mirror: Settings → Mirror settings → Authorization, set the new token as the password, and Update. Until then the check fails for every mirror still on the old token.

## Secrets

Five vault values (`.venv/bin/ansible-vault edit inventory/group_vars/all/vault.yml`):

| Variable                       | Value                                                                                                       |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| `vault_forgejo_admin_password` | `openssl rand -base64 32 \| tr -d '/+=' \| cut -c1-32`                                                      |
| `vault_forgejo_secret_key`     | the same                                                                                                    |
| `vault_forgejo_internal_token` | `openssl rand -base64 48 \| tr -d '/+=' \| cut -c1-64`                                                      |
| `vault_forgejo_jwt_secret`     | `openssl rand -base64 32 \| tr '+/' '-_' \| tr -d '='` (32 bytes, base64url: Forgejo rejects anything else) |
| `vault_forgejo_github_token`   | the token above                                                                                             |

Changing `vault_forgejo_secret_key` later makes the stored mirror tokens unreadable; set every mirror's token again after it, as when rotating the token (above).

## The admin login

`emil`, with `vault_forgejo_admin_password`. Ansible logs in with it to create mirrors, so an apply sets it back if it was changed in the web UI: change it in the vault instead.

## Using the copy

```sh
git clone https://git.hjem.sh/emil/<repo>.git
```

If GitHub ever goes away for good: in the web UI, Settings → convert each mirror to a regular repository, and push there instead.

## Data

`/var/lib/forgejo`: the repositories, the SQLite database (users, mirror settings and their tokens, notices) and the rest. In the nightly PBS backup, and copied by `run migrate`. A fresh install with nothing copied pulls every mirror again from GitHub at the first apply.

## Resources

1. https://forgejo.org/docs/latest/
1. https://forgejo.org/docs/latest/admin/config-cheat-sheet/
1. https://forgejo.org/docs/latest/user/repo-mirror/
1. https://codeberg.org/forgejo/forgejo/releases
