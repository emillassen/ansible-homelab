# garmin_dev

VM `code`: the Garmin Connect IQ toolchain for Monkey C watchfaces. The project is `~/code/Garmin` (repo `emillassen/Garmin`, cloned by `claude_code`). This is its own role so it stays out of `claude_code`.

- The SDK is pinned in `defaults/main.yml` and checked against a sha256 (Garmin publishes none; it was computed on download). It unpacks to `~/.Garmin/ConnectIQ/Sdks/<zip name>`, `current-sdk.cfg` points at it, and `/etc/profile.d/garmin-connectiq.sh` puts `monkeyc` and `monkeydo` on PATH. An older SDK directory stays after a bump; delete it by hand.
- Packages: a headless JRE (`monkeyc` runs `java`) and `unzip`.
- Garmin's SDK Manager isn't installed: it needs a Garmin login and a display, and Garmin publishes no checksum for it. The role removes the copy earlier versions unpacked in `~/.Garmin/ConnectIQ/sdk-manager`.

## The simulator

It isn't installed by this role. The SDK's simulator needs `libwebkit2gtk-4.0` and `libsoup2.4`, which Ubuntu 26.04 no longer ships and nixpkgs has removed (end-of-life, unfixed security issues). The Garmin repo runs it in an Ubuntu 22.04 container instead (`tools/sim`, using the `docker` this VM already has):

```sh
cd ~/code/Garmin
tools/build hud
tools/sim/sim start
tools/sim/sim run hud        # stays attached; take the shot from another terminal
tools/sim/sim shot out.png
```

## After the first apply

Two things can't be automated.

Device definitions need a Garmin login. Download them with the SDK Manager on a machine with a display, then copy them over:

```sh
rsync -a ~/.Garmin/ConnectIQ/Devices/ emil@<code>:.Garmin/ConnectIQ/Devices/
```

The developer key signs every build and is a secret, so generate it on the VM, outside the repo, and back it up:

```sh
cd ~/.Garmin
openssl genrsa -out developer_key.pem 4096
openssl pkcs8 -topk8 -inform PEM -outform DER -in developer_key.pem -out developer_key.der -nocrypt
chmod 600 developer_key.pem developer_key.der
```

Build with `tools/build`, from `~/code/Garmin` (its README, "Build").

Garmin is also a Remote Control project, so, like the other projects, trust it and start its unit once (`roles/claude_code/README.md`, "After the first apply").

## Removing it

Delete the "Garmin" play in `playbooks/site.yml` and `roles/garmin_dev/`, and `Garmin` from `claude_code_projects`, `claude_code_repos` and `verify_units`. Then turn its Remote Control unit off on `code`: `sudo systemctl disable --now claude-remote-control@Garmin`. The VM keeps what was installed; to clean it, `rm -rf ~/.Garmin/ConnectIQ /etc/profile.d/garmin-connectiq.sh` and `apt remove default-jre-headless`. That leaves the developer key in `~/.Garmin`: a watchface signed with it can only be updated with the same key, so delete it only after backing it up, or when retiring it. Stop the simulator with `tools/sim/sim stop`.
