# navidrome

Music streaming at https://navidrome.hjem.sh, at home and over WireGuard only. Subsonic apps use the same address and login.

Navidrome runs from its pinned release binary, checked against the release's `navidrome_checksums.txt`, with SQLite, as the `navidrome` user. Debian's ffmpeg does the transcoding.

The library is scanned at 06:00 every day (`navidrome_scan_schedule`) and when Navidrome starts. Its file watcher is off, as it doesn't see changes made on an NFS server. For new music before the next scan, start one in the web UI (the activity icon, top right).

## Holocron and Proxmox host setup

1. On Holocron, a `music` share: array only, so the mover never touches it (`roles/nfs_automount/README.md`, "The cause"). NFS: Export Yes, Security Private, Rule `192.168.1.100(sec=sys,ro)`.
1. As root on the Proxmox host, mount it:

   ```sh
   mkdir -p /mnt/music
   echo '192.168.1.30:/mnt/user/music /mnt/music nfs _netdev,nofail,ro,hard 0 0' >> /etc/fstab
   systemctl daemon-reload
   mount /mnt/music
   findmnt /mnt/music
   ```

1. The Proxmox API won't let the controller's token add bind mounts, so after the first provision, also as root on the host:

   ```sh
   pct shutdown 128
   pct set 128 --mp0 /mnt/music,mp=/music,ro=1
   pct start 128
   pct exec 128 -- su -s /bin/sh nobody -c 'ls /music | head'
   ```

   The last line lists the music as an unprivileged user, as Navidrome reads it. "Permission denied" means the files on the share aren't readable by everyone.

Without the bind mount, or with the share not mounted on the host, `navidrome.service` doesn't start, and `verify` reports it.

## The first login

Navidrome has no users at first, and whoever opens the web UI first creates the admin. Do it right after the first apply. Make a separate user without admin rights for each person or app under Settings → Users.

## Data

`/var/lib/navidrome`: the SQLite database (users, playlists, play counts, ratings) and the caches. In the nightly PBS backup, and copied by `run migrate`. The music itself is only on Holocron.

Navidrome keeps passwords encrypted, not hashed, because Subsonic logins need them back, and with its built-in key, as `PasswordEncryptionKey` isn't set. Whoever has the database can read them, so don't reuse a password from elsewhere.

## Resources

1. https://www.navidrome.org/docs/installation/linux/
1. https://www.navidrome.org/docs/usage/configuration/options/
1. https://www.navidrome.org/apps/
1. https://github.com/navidrome/navidrome/releases
