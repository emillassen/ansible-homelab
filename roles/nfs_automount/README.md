# nfs_automount

NFS shares in fstab as systemd automounts (`hard`, with a mount timeout and a one-minute idle unmount), for roles that set `nfs_automount_shares`. Holocron's NFS rules match each guest's production address, so the automounts start only with `net_production` (before it, the fstab entries are `noauto` without `x-systemd.automount`, so nothing mounts at boot either), and the role then fails unless every share is mounted from its export (with a 30-second limit, since a hard mount on a dead server blocks).

## Stale file handle

`verify` reports a share as `unreadable` when `df` on it gets no answer, and `ls` on it fails with "Stale file handle" (error 116). It happened once, on audiobookshelf's `/mnt/audiobooks`, on 13 December 2026. Holocron was fine: a fresh mount of the export worked at once, and so did every other guest's shares. The old NFS mount stayed stuck under the automount. `umount -l` and restarting the automount didn't clear it, because the next access remounted on top of it. Unraid's user shares (shfs, a FUSE layer) can change a file handle after the mover runs or the array restarts, which is the likely cause.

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

If it happens again, try a fix on Holocron rather than repeating this. None has been tried, and the cause above is a guess, so none is known to work here. Unraid's forums point first at the mover, which changes a file's inode when it moves it from the cache to the array:

1. Set the share to use no cache, so the mover never moves its files.
1. Turn off SMB for the share if nothing uses it: NFS and SMB on one share is another reported cause.
1. Raise "Tunable (fuse_remember)" under Settings → NFS. It is meant to keep shfs's file handles valid for longer.
1. Export the share from a disk or pool path rather than `/mnt/user`, which skips shfs.
