# drtv_dl

Keeps the DRTV libraries on Holocron current. `drtv-dl` (a yt-dlp wrapper that names downloads for Jellyfin and writes NFOs and artwork) runs daily at 10:00 from `drtv-dl.timer`, once per library: each directory under `/mnt/drtv` that holds a `drtv-series.txt`. To add a show, add its URL to the right `drtv-series.txt`; a new directory with its own list is picked up on the next run.

yt-dlp works in `/var/cache/drtv-dl/work` on the guest's own disk (`drtv-dl -t`) and moves only finished videos onto the share, instead of rewriting each one there at every step. The disk needs room for about three episodes. systemd stops a run after 36 hours (a new library of a few hundred episodes takes most of a day).

`drtv-dl.service` fails, and `verify` reports it as a failed unit, only on something to take care of. A video or show DR won't serve (not out yet, geo-blocked, gone) is only logged, and the next run tries it again; when one is, `drtv-dl-all` checks that the first episode of a random listed show still plays, and fails the run if none of five does (DR serves this guest nothing, or changed its API under yt-dlp). A library that failed for any other reason (the share, the disk, a broken download) runs once more after 30 minutes, and fails the run if it fails again. The output is in the journal, and the last run's on the page below:

```sh
journalctl -u drtv-dl --since today
systemctl start --no-block drtv-dl   # run now
```

An episode DR has only given a new number is renamed, not downloaded again. It is known by DR's episode ID, in the URL that yt-dlp puts in the video's metadata; a video without one, or without its NFO, is downloaded again under its new number.

The script stays installed for runs by hand, for example `/usr/local/bin/drtv-dl -n -d /mnt/drtv/<library>` to list what's missing.

## DR login

DR plays its programmes only to a logged-in account; a free one is enough. After the first apply, or when a run fails with "DR login required", log in from a terminal on the guest as root (the full path, as `pct enter`'s shell doesn't look in `/usr/local/bin`):

```sh
/usr/local/bin/drtv-dl -n -d /tmp https://www.dr.dk/drtv/episode/00852209550
```

Open the link it shows, check that the code matches, and approve it; any episode's URL will do. yt-dlp keeps the login in `/var/cache/drtv-dl/yt-dlp/drtv/tokens.json` and renews it on each run. Deleting `/var/cache/drtv-dl` logs the guest out.

## drtv-web

https://drtv.hjem.sh (LAN only, no login) lists the shows in each library, with DR's title, the episodes on disk and whether DR still has the show, and adds and removes them:

- **Add:** search DR by title, or paste a DRTV series, season or film link. A search lists DR's matching shows and films (not single episodes) and marks those already listed; "Add…" on one, or a pasted link, checks it at DR, refuses a dead or duplicate link, and suggests a library: films go to Film, and a series goes to the library named after its DR brand (`PrimaryContentUniverse`: Minisjang, Ramasjang, Ultra, DRTV). The suggestion can be changed before adding.
- **Remove:** comments the line out as `# removed <date>: <url>`; downloaded files stay. A show DR has dropped is marked "gone from DR"; remove it to keep its 404 out of the log.
- **Download now:** starts `drtv-dl.service` early. The last run's result and log are on the page.

`files/drtv_web.py` is one Flask file under gunicorn, both from Debian. It runs as root, like drtv-dl, so lists it rewrites on the share are owned as before; its systemd sandbox can write only to the libraries and its cache. A rewrite goes to a temp file renamed into place, so a run never reads half a list. DR titles and brands are cached in `/var/cache/drtv-web` and checked every 6 hours. POSTs must come from the page itself, as there is no login. It answers only to `drtv.hjem.sh` (`drtv_dl_web_host`) and to IP addresses, so a site that points its own name at the guest (DNS rebinding) is refused, and no other site may frame it.

## Two copies

The laptop keeps its own drtv-dl in nix-conf (`pkgs/drtv-dl`), with the tests (`tests/cases/drtv-dl`). `files/drtv-dl.sh` and the three patches here are copies of nix-conf's at commit `8a9a929`. Change the script in nix-conf, run its tests there, then copy the four files here unchanged. On the laptop Nix wraps the script in strict mode and its PATH; here the "Install drtv-dl" task does the same.

## yt-dlp

`files/requirements.txt` pins yt-dlp, with its default extras. The three patches fix DRTV's extractor and must apply to that version: `fix-drtv-new-api.patch` (DR's current API and its login, from the patches in [yt-dlp#18295](https://github.com/yt-dlp/yt-dlp/issues/18295)), then season and show metadata with artwork, and JPEG posters. Once yt-dlp supports the new API itself, the first patch stops applying: drop it and rebase the other two. Renovate merges each new version on its own after the usual 3 days, a new year's (a major) too: the patches touch only `yt_dlp/extractor/drtv.py`, which most releases leave alone. Any change to the pin or the patches builds a new venv (`venv-<time>`) from scratch and patches it, and `current` is a symlink switched to it only once that worked, so a running download keeps its old venv (removed by a later apply, once nothing runs from it). A failed build's venv is removed straight away. A patch that doesn't apply fails the apply and the nightly deploy holds 126, but the old yt-dlp stays in use, so the daily run goes on. To fix it, rebase the patches in nix-conf on the new version, copy them here, then `run apply --limit drtv-dl` and `run release drtv-dl`.

## Proxmox host setup

The Proxmox API won't let the controller's token add bind mounts, so after the first provision, as root on the Proxmox host:

```sh
pct shutdown 126
pct set 126 --mp0 /mnt/series/<folder>,mp=/mnt/drtv
pct start 126
pct exec 126 -- sh -c 'touch /mnt/drtv/.drtv-dl-write-test && rm /mnt/drtv/.drtv-dl-write-test && echo writable'
```

`<folder>` is the directory under the host's `/mnt/series` that holds the libraries; it isn't named in this public repo. Only that directory is mounted.

## Resources

1. https://github.com/yt-dlp/yt-dlp
1. https://pve.proxmox.com/pve-docs/pct.1.html
