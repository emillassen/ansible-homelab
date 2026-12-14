# changedetection

changedetection.io and sockpuppetbrowser (headless Chrome, for watches set to the browser fetcher) in Docker Compose, images pinned in `defaults/main.yml` (Renovate updates them). The web UI is on 5000; Caddy serves it as `changedetection.hjem.sh`. Logs go to Loki through the Docker driver (`docker_host`).

The watches and their history are in the `changedetection-data` volume. A rebuild starts empty: restore the watch list from a backup in **Settings → Backup / Restore**, and log in with the password behind `vault_changedetection_salted_pass`, which is set from the first start (`SALTED_PASS`), so there's no window before it. **Settings → General** can't change or remove it; change the vault entry instead. To make the entry from a new password (it reads the password without echoing it):

```sh
python3 -c 'import base64, getpass, hashlib, os; s = os.urandom(32); print(base64.b64encode(s + hashlib.pbkdf2_hmac("sha256", getpass.getpass().encode(), s, 100000)).decode())'
```

## Resources

1. https://github.com/dgtlmoon/changedetection.io
1. https://github.com/dgtlmoon/sockpuppetbrowser
