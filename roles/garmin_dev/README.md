# garmin_dev

VM `code`: the Garmin Connect IQ toolchain for Monkey C watchfaces (`~/code/Garmin`, repo `emillassen/Garmin`). It is its own role so it stays out of `claude_code`.

- The SDK is pinned in `defaults/main.yml` and checked against a sha256 (Garmin publishes none; it was computed on download). It unpacks to `~/.Garmin/ConnectIQ/Sdks/<zip name>`, `current-sdk.cfg` points at it, and `/etc/profile.d/garmin-connectiq.sh` puts `monkeyc` and `monkeydo` on PATH. An older SDK directory stays after a bump; delete it by hand.
- Packages: a headless JRE (`monkeyc` runs `java`), `xvfb` and the simulator's libraries.
- Garmin's SDK Manager is unpacked once in `~/.Garmin/ConnectIQ/sdk-manager`.

## After the first apply

Device definitions need a Garmin login, so the role can't fetch them. Either run the SDK Manager once from a machine with a display and copy the result, or forward X:

```sh
# on the laptop, after downloading devices there
rsync -a ~/.Garmin/ConnectIQ/Devices/ emil@<code>:.Garmin/ConnectIQ/Devices/
```

The developer key signs every build and must not be committed:

```sh
ssh emil@<code> 'cd ~/code/Garmin && openssl genrsa -out developer_key.pem 4096 && openssl pkcs8 -topk8 -inform PEM -outform DER -in developer_key.pem -out developer_key.der -nocrypt'
```

Check it: `monkeyc --version`, then `monkeyc -d <device> -f monkey.jungle -o bin/face.prg -y developer_key.der`. A simulator under `xvfb-run` works but has no display to look at; for the real watch, copy the `.prg` to `GARMIN/Apps` over USB.

## Removing it

Delete the "Garmin" play in `playbooks/site.yml` and `roles/garmin_dev/`. The VM keeps what was installed; to clean it, `rm -rf ~/.Garmin /etc/profile.d/garmin-connectiq.sh` and `apt remove xvfb default-jre-headless`.
