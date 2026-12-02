# homepage

Homepage built from its pinned source tag with pnpm on NodeSource Node (the `nodejs` role), and run with `next start` as the `homepage` user, which can only write to `config/` and `.next/cache` (so a `logpath` in `settings.yaml` outside `config/` won't work). A Renovate bump (or a revert) stops the service, clears everything but `config/`, unpacks the new source, runs `pnpm install` and `pnpm build`, and writes the version to `.version`. The guest has 2 GB (4 GB until 2026-12-02): the 2.9.0 build ran under that limit with no OOM kill and no swap. If a later build is killed for memory, raise `memory` in `host_vars/homepage` and run `run provision --limit homepage`; `apply` and the nightly don't change a guest's memory.

The tiles, bookmarks, layout and CSS are in `files/config/` (`homepage_config_files`): edit them here and apply, as an apply overwrites edits made on the guest. A new service gets its tile in the same PR. Homepage writes skeleton files for the rest of `config/` (`docker.yaml`, `proxmox.yaml`, ...), which are left alone. None of the managed files hold credentials; if a widget ever needs an API key, put `{{HOMEPAGE_VAR_NAME}}` in the YAML and the value in the vault, passed to the unit as `HOMEPAGE_VAR_NAME` (Homepage fills these in from the environment). `run migrate` still copies the whole directory. `HOMEPAGE_ALLOWED_HOSTS` is set in the unit from `homepage_allowed_hosts`.

## Resources

1. https://gethomepage.dev/installation/source/
1. https://github.com/gethomepage/homepage
