# mosquitto

Mosquitto from the mosquitto.org apt repo, updated by unattended-upgrades. The listener config comes from this role. The password file comes from `vault_mosquitto_passwd`. `mosquitto.db` (retained messages and persistent sessions) is data: `run migrate` copies it.

The repo's signing key is kept in `files/mosquitto-repo.gpg` and expires on 2030-07-10. To replace it, download the new key, check its fingerprint against the one on mosquitto.org and commit it:

```sh
curl -fo roles/mosquitto/files/mosquitto-repo.gpg https://repo.mosquitto.org/debian/mosquitto-repo.gpg
gpg --show-keys roles/mosquitto/files/mosquitto-repo.gpg
```

Make password lines with the guest's own `mosquitto_passwd`, which writes the hash format its broker reads. Mosquitto 2.1 can't read every hash older versions wrote: in December 2026 a restart after the upgrade to 2.1.4 failed on the `mqttuser` line from 2.0, which had to be made again. The password file and the ACL are tried on a throwaway broker (`files/mosquitto-validate`) before they replace the live ones, so a line the broker can't read fails the apply instead of stopping Mosquitto. A broker that unattended-upgrades updated keeps running the old version until its next restart, though, so after a Mosquitto upgrade, `systemctl restart mosquitto` and check it comes back.

To add or change a user, make the line on the guest without touching the live file, then put it in `vault_mosquitto_passwd` and apply:

```sh
mosquitto_passwd -c /tmp/p <user> && cat /tmp/p && rm /tmp/p
```

## Logins and ACL

Each client has its own login, and `mosquitto_acl_users` in `defaults/main.yml` says which topics it may read and write. It's written to `/etc/mosquitto/acl`. A login with no entry can connect but can't do anything, so the apply fails if `vault_mosquitto_passwd` has a user that `mosquitto_acl_users` doesn't list.

| Login           | Client                                              | Topics                                         |
| --------------- | --------------------------------------------------- | ---------------------------------------------- |
| `homeassistant` | Home Assistant (192.168.1.104)                      | everything                                     |
| `zigbee2mqtt`   | Zigbee2MQTT (`106`)                                 | `zigbee2mqtt/#`, `homeassistant/#` (discovery) |
| `amsreader`     | AMS reader on the electricity meter (192.168.1.239) | `amsreader/#`, `homeassistant/#` (discovery)   |
| `mqttuser`      | the old shared login, until all three are moved     | everything                                     |

A new client needs its line in `vault_mosquitto_passwd` and an entry in `mosquitto_acl_users`. Only its MQTT login changes: Zigbee devices stay paired, and Home Assistant keeps its entities, as long as Zigbee2MQTT's `base_topic` stays `zigbee2mqtt`.

### Moving off `mqttuser`

1. Add the `homeassistant`, `zigbee2mqtt` and `amsreader` lines to `vault_mosquitto_passwd` (as above, one `mosquitto_passwd` run each), keeping `mqttuser`, and apply.
1. Move each client to its own login:
   - Home Assistant: Settings, Devices & services, MQTT, Reconfigure.
   - Zigbee2MQTT: `mqtt.user` and `mqtt.password` in `/opt/zigbee2mqtt/data/configuration.yaml`, then `systemctl restart zigbee2mqtt`.
   - AMS reader: its web UI, MQTT.
1. Check that nothing connects as `mqttuser` any more:

   ```sh
   grep "New client connected" /var/log/mosquitto/mosquitto.log | grep "u'mqttuser'" | tail -n 5
   ```

1. Remove `mqttuser` from `vault_mosquitto_passwd` and from `mosquitto_acl_users`, and apply.

## Resources

1. https://mosquitto.org/download/
1. https://mosquitto.org/man/mosquitto-conf-5.html
1. https://mosquitto.org/man/mosquitto_passwd-1.html
