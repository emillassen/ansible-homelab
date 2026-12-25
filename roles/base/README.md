# base

Every guest: timezone, locale, key-only SSH with only the keys in `inventory/group_vars/all/main.yml` (yours and the controller's), and unattended-upgrades (`files/20auto-upgrades`, `files/52unattended-upgrades-local`), with apt's timers at 00:30 (lists) and 01:00 (installs).

It purges packages the images ship that nothing uses (`base_purge_packages_lxc`/`_vm`, with their unused dependencies; a host can override the list, as Smokeping does to keep postfix). LXCs also get needrestart, set to restart services still using replaced libraries after each apt run: an LXC never gets a reboot-required flag, so without it a library update only takes effect when the service happens to restart. `run verify` lists any service left on old libraries, except the few needrestart itself leaves for a reboot (dbus, logind, getty and the like).

VMs get `files/notify-reboot-required`, a stand-in for the script in Ubuntu's `update-notifier-common`, which the purge removes along with `ubuntu-pro-client`. libc6 calls it after an upgrade to request a reboot, and unattended-upgrades then reboots the VM at 02:00. Without it Docker, which needrestart never restarts, stays on the old libc until the next kernel update.

Ghostty's terminal type, `xterm-ghostty`, is compiled into `/etc/terminfo` from `files/xterm-ghostty.terminfo`, so SSH from Ghostty works without setting `TERM`. Debian's and Ubuntu's `ncurses-term` ship the same entry, but only as `ghostty`; the file is that entry under the name Ghostty sends.

Nothing here needs a hand step.

## Resources

1. https://github.com/mvo5/unattended-upgrades/blob/master/README.md
1. https://manpages.debian.org/trixie/openssh-server/sshd_config.5.en.html
1. https://manpages.debian.org/trixie/needrestart/needrestart.1.en.html
