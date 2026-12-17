# nfs_automount

NFS shares in fstab as systemd automounts (`hard`, with a mount timeout and a one-minute idle unmount), for roles that set `nfs_automount_shares`. Holocron's NFS rules match each guest's production address, so the automounts start only with `net_production` (before it, the fstab entries are `noauto` without `x-systemd.automount`, so nothing mounts at boot either), and the role then fails unless every share is mounted from its export (with a 30-second limit, since a hard mount on a dead server blocks).

## Stale file handle

`verify` reports a share as `unreadable` when `df` on it gets no answer, and `ls` on it fails with "Stale file handle" (error 116). It happened once, on audiobookshelf's `/mnt/audiobooks`, on 13 December 2026. Holocron was fine: a fresh mount of the export worked at once, and so did every other guest's shares. The old NFS mount stayed stuck under the automount. `umount -l` and restarting the automount didn't clear it, because the next access remounted on top of it. The cause is below.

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

### The cause: the mover and the ZFS cache pool

Holocron's syslog in Loki (`{job="holocron"}`) has the mover at 04:00 running `zfs destroy 'cache/books'` once it has moved the share's new files to the array; Unraid creates the dataset again (`zfs create`) on the next write, often a podcast download in the evening. An NFS file handle into the destroyed dataset is stale for good. Audiobookshelf logged `Unknown system error -116` (ESTALE) on 13 and 17 December after such nights, and on 17 December its scan failed with `Invalid folder path does not exist "/audiobooks/Audible"`.

Since 17 December the `books` share is array only (the share table in [homelab's `docs/Holocron/unraid.md`](https://github.com/emillassen/homelab/blob/main/docs/Holocron/unraid.md)). A share a container keeps mounted should stay off the cache pool. `backups` still uses the cache: Paperless's nightly export reaches it on a fresh automount that idles out a minute later, so no handle outlives the mover. In the 30 days to 17 December Loki has no other stale handle from any container.
