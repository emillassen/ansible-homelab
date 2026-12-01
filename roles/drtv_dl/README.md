# drtv_dl

Keeps the DRTV libraries on Holocron current. `drtv-dl` (a yt-dlp wrapper that names downloads for Jellyfin and writes NFOs and artwork) runs daily at 10:00 from `drtv-dl.timer`, once per library: each directory under `/mnt/drtv` that holds a `drtv-series.txt`. To add a show, add its URL to the right `drtv-series.txt`; a new directory with its own list is picked up on the next run.

A run that fails in any library fails `drtv-dl.service`, which `verify` reports as a failed unit. The output is in the journal:

```sh
journalctl -u drtv-dl --since today
systemctl start --no-block drtv-dl   # run now
```

The script stays installed for runs by hand, for example `drtv-dl -n -d /mnt/drtv/<library>` to list what's missing.

## Two copies

The laptop keeps its own drtv-dl in nix-conf (`pkgs/drtv-dl`), with the tests (`tests/cases/drtv-dl`). `files/drtv-dl.sh` and the two patches here are copies of nix-conf's at commit `4df1fe5`. Change the script in nix-conf, run its tests there, then copy the three files here unchanged. On the laptop Nix wraps the script in strict mode and its PATH; here the "Install drtv-dl" task does the same.

## yt-dlp

`files/requirements.txt` pins yt-dlp, with its default extras. The two patches fix DRTV's extractor (season and show metadata, artwork, JPEG posters) and are rebased onto that version. Renovate's PR for it isn't merged automatically: rebase the patches in nix-conf on the new version first, copy them here, and merge both together. Any change to the pin or the patches rebuilds the venv from scratch and patches it; a patch that doesn't apply fails the apply, and yt-dlp stays where it was until the next one succeeds.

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
