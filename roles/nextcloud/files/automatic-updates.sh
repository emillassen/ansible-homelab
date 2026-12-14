#!/bin/bash
# Managed by Ansible (roles/nextcloud). AIO's script for automatic updates without
# a backup first (the Proxmox backup covers the VM). The waits give up after an hour
# each: the script runs under flock /run/lock/nextcloud-update.lock, which the nightly
# deploy needs too, so a wait that never ended would block it every night.

wait_for() {
    local what="$1" deadline=$((SECONDS + 3600))
    shift
    until "$@"; do
        if [ "$SECONDS" -ge "$deadline" ]; then
            echo "Gave up waiting for $what after an hour" >&2
            exit 1
        fi
        echo "Waiting for $what"
        sleep 30
    done
}

# A docker ps that fails or times out proves nothing, so it counts as "not yet".
containers() { timeout 60 docker ps --format "{{.Names}}"; }
watchtower_gone() { local names; names="$(containers)" && ! grep -q "^nextcloud-aio-watchtower$" <<<"$names"; }
mastercontainer_up() { local names; names="$(containers)" && grep -q "^nextcloud-aio-mastercontainer$" <<<"$names"; }

# Run container update once
if ! docker exec --env AUTOMATIC_UPDATES=1 nextcloud-aio-mastercontainer /daily-backup.sh; then
    wait_for "watchtower to stop" watchtower_gone
    wait_for "the mastercontainer to start" mastercontainer_up

    # Run container update another time to make sure that all containers are updated correctly.
    docker exec --env AUTOMATIC_UPDATES=1 nextcloud-aio-mastercontainer /daily-backup.sh
fi
