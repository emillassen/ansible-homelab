# nfs_automount

NFS shares in fstab as systemd automounts (`hard`, with a mount timeout and a one-minute idle unmount), for roles that set `nfs_automount_shares`. Holocron's NFS rules match each guest's production address, so the automounts start only with `net_production` (before it, the fstab entries are `noauto` without `x-systemd.automount`, so nothing mounts at boot either), and the role then fails unless every share is mounted from its export (with a 30-second limit, since a hard mount on a dead server blocks).

## Stale file handle

`verify` reports a share as `unreadable` when `df` on it gets no answer, and `ls` on it fails with "Stale file handle" (error 116). It happened on audiobookshelf's `/mnt/audiobooks` on 13 December 2026. Holocron was fine: a fresh mount of the export worked at once, and so did every other guest's shares. The old NFS mount stayed stuck under the automount. `umount -l` and restarting the automount didn't clear it, because the next access remounted on top of it. The likely cause is below.

The fix, on the guest:

```sh
findmnt -R /mnt/<share>                                  # the nfs4 mount under the autofs one
sudo systemctl stop mnt-<share>.automount mnt-<share>.mount
sudo umount -f /mnt/<share>
sudo systemctl start mnt-<share>.automount
ls /mnt/<share>
cd ~/<project> && sudo docker compose restart         # the container may still hold the old mount
```

Then `run verify --limit <host>`, and run a library scan in the app if it marked media as missing while the share was stale. Gatus's `Verify` endpoint stays down until the next 07:30 run: only the timer pushes to it.

It happened again on 17 December 2026, on the same share, and this time only inside the container: on the guest the automount had idled out and remounted fresh, but the container still held its own copy of the old NFS mount. Audiobookshelf's scan marked the books missing until a container restart and a rescan.

Binding the share with `rslave` doesn't help, and was tried in #282 and reverted. Docker binds whatever is mounted at the path when the container starts, which is the NFS mount, not the autofs one under it, and propagation only reaches mounts made below a bind. The container's copy had no `master:` in `/proc/self/mountinfo`, and after the guest's automount idled out the container kept reading its own copy. So the container restart above stays part of the fix.

### The cause

Not proven. Audiobookshelf logged `Unknown system error -116` (ESTALE) on 13, 17, 27 and 31 December 2026, and a podcast download that hit it crashed the app on the 13th, 27th and 31st. No other container in Loki logged one in the 30 days to 1 January 2027 (Nextcloud's logs aren't there).

The likely cause is that it mounted folders inside a share (`/mnt/user/books/Audiobooks` and `/mnt/user/books/Podcasts`). Unraid's user shares are a FUSE filesystem that forgets an idle file's handle after `fuse_remember` seconds (Settings → NFS, 330 by default). The NFS server should keep the root of an export in use, but nothing does that for a folder below it, so a mount that starts there can lose its own root, and only a fresh mount helps. Immich and Nextcloud mount whole shares. So mount a whole share, never a folder inside one: `audiobooks` and `podcasts` are shares of their own for this reason.

If error 116 comes back with whole shares, try `fuse_remember` at `-1` (never forget) next. It needs the array stopped, and `shfs` then uses more memory over time.

The mover was blamed first. At 04:00 it runs `zfs destroy 'cache/<share>'` once it has moved a share's new files to the array, and a handle into that dataset may go stale. It can't explain all of it: no `cache/books` existed between the container's start and the error on 13 December, nor at any time after `books` became array only on 17 December. A share a container keeps mounted should still stay off the cache pool.
