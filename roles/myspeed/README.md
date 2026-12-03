# myspeed

MySpeed from its pinned release zip, with Debian's Node.js. It runs as the `myspeed` user and can only write to `data/` and `bin/`, where it downloads the speed-test binaries. A Renovate bump unpacks the new zip over the old one and runs `npm ci` again.

`data/` holds `storage.db` (settings and results) and the logs; `run migrate` copies it. The speed-test binaries go in `bin/`, downloaded again after a rebuild.

## Resources

1. https://github.com/gnmyt/myspeed
1. https://docs.myspeed.dev/
