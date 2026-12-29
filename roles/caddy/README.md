# caddy

Caddy from the Caddy apt repo for the `caddy` user, the unit and the directories. The binary that runs is `/usr/local/bin/caddy`, built with xcaddy and two plugins: `caddy-dns/cloudflare` (DNS-01 through Cloudflare, `acme_dns`) and `WeidiDeng/caddy-cloudflare-ip` (`trusted_proxies cloudflare`). Caddy, the plugins, xcaddy and Go are pinned in `defaults/main.yml`; a change to any of them rebuilds on the next apply. The package's own `/usr/bin/caddy` isn't used, and Go is only downloaded for the build. There's no update timer.

The Caddyfile is `templates/Caddyfile.j2`. It's validated before it replaces `/etc/caddy/Caddyfile`, so a bad template fails the play and never lands on disk, where a reboot would start Caddy on it. The handler validates again before restarting (that covers a new binary or `.env`), and leaves the running Caddy alone if that fails. `admin off` means there's no `caddy reload`; every change restarts Caddy (about a second).

Every `*.hjem.sh` site except `jellyfin.hjem.sh` and the four admin UIs imports `lan_only`, which aborts any connection whose address isn't in 192.168.1.0/24 or Trusted's 192.168.10.0/24. `jellyfin.hjem.sh` imports `lan_iot`, which also admits IoT's 192.168.20.0/24 for the SHIELD; give another site `lan_iot` only when an IoT device needs it. Only `nextcloud.indud.io` is public (through Cloudflare, with origin-pull mTLS). A new internal site needs `import lan_only` too.

`adguard`, `pbs`, `pve` and `wgd` import `admin_only`, which admits only `caddy_admin_sources` (`defaults/main.yml`): `fw13`, the Pixel 7 Pro on WiFi (`192.168.1.151`) and WireGuard. Every WireGuard peer arrives as `.102`, so all of them get in, the work laptop included, by choice. The phone's address needs its DHCP reservation in UniFi, and moves with it if the phone goes to another VLAN. Anything else gets a dropped connection, not an error page.

The Cloudflare API token is `vault_caddy_cloudflare_api_token` in `inventory/group_vars/all/vault.yml`, written to `/etc/caddy/.env`. The Cloudflare origin pull CA in `files/` is public: https://developers.cloudflare.com/ssl/origin-configuration/authenticated-origin-pull/

`pve.hjem.sh` and `pbs.hjem.sh` verify their upstream's certificate. Caddy trusts pve's own CA (`files/pve-root-ca.pem`, the one the Proxmox modules use), which signs `pve-ssl.pem` and lasts until 2036, so pve renewing its certificate changes nothing. PBS has no CA: its self-signed `proxy.pem` (valid until 3026) is pinned as `files/pbs-proxy.pem`, with `tls_server_name pbs.hjem.sh` because it doesn't name the address. A reinstalled PBS or `proxmox-backup-manager cert update` makes a new one, and `pbs.hjem.sh` answers 502 until the file is replaced and applied (the apply restarts Caddy; if it was cut off before the restart, `systemctl restart caddy` on 88). Gatus checks pve and PBS directly, not through Caddy, so it doesn't see that 502. Copy it from PBS and check its fingerprint against the one under Dashboard, Show Fingerprint:

```sh
scp root@192.168.1.122:/etc/proxmox-backup/proxy.pem files/pbs-proxy.pem
openssl x509 -in files/pbs-proxy.pem -noout -fingerprint -sha256
```

BentoPDF (`bentopdf.hjem.sh`, `pdf.hjem.sh`) still skips the check: its self-signed certificate is made on the guest (`roles/bentopdf`), new on every rebuild, and the hop never leaves the LAN.

## Cloudflare

1. The token: https://dash.cloudflare.com/profile/api-tokens → Create Token → Custom, name `Caddy`, permissions `Zone / Zone / Read` and `Zone / DNS / Edit`, zone resources `Include / Specific zone` for `hjem.sh` and `indud.io`. Put it in the vault.
1. To roll it (after it was shown anywhere): Caddy → Roll on the same page, put the new value in the vault, then `run apply --limit caddy`. Issued certificates keep working; a wrong token shows up in `journalctl -u caddy` at the next renewal.
1. Origin pull mTLS: on each zone, SSL/TLS → Origin Server → Authenticated Origin Pulls → On (Global).

`/var/lib/caddy` (certificates, ACME accounts) is data: `run migrate` copies it while the old guest keeps serving, and Caddy stays stopped until it's there, so it doesn't order every certificate again.

## Resources

1. https://caddyserver.com/docs/install#debian-ubuntu-raspbian
1. https://github.com/caddyserver/xcaddy
1. https://caddyserver.com/docs/caddyfile/options
1. https://caddyserver.com/docs/caddyfile/matchers#remote-ip
