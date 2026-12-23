#!/bin/sh
# Managed by Ansible (roles/github_runner). The runner runs this before every job
# (ACTIONS_RUNNER_HOOK_JOB_STARTED), as the runner user. It waits until the job may run
# beside the ones already running: jobs of `shared` runners may overlap, and a job of an
# `exclusive` one runs alone. The unit sets GITHUB_RUNNER_TURN to one of the two.
set -eu
lock=/etc/github-runner-turn.lock

# Jobs too small to matter, which would run into their own short timeouts here.
case " ${GITHUB_RUNNER_TURN_SKIP:-} " in
  *" ${GITHUB_JOB:-?} "*) turn= ;;
  *) turn=$GITHUB_RUNNER_TURN ;;
esac

if [ -n "$turn" ]; then
  # The process that runs this job, and only this one.
  worker=$$
  while [ "$worker" -gt 1 ] && [ "$(basename "$(readlink "/proc/$worker/exe")")" != Runner.Worker ]; do
    worker=$(awk '/^PPid:/ {print $2}' "/proc/$worker/status")
  done
  if [ "$worker" -le 1 ]; then
    echo "No Runner.Worker above this script, so nothing to tie the turn to." >&2
    exit 1
  fi

  exec 9< "$lock"
  if ! flock --nonblock "--$turn" 9; then
    echo "Waiting for another repository's job on this machine."
    flock "--$turn" 9
  fi
  # Holds the lock until the worker exits, however it ends, so no turn is ever left taken.
  # Without the tracking id, or the runner would stop it before the job's last steps.
  env -u RUNNER_TRACKING_ID setsid tail --pid="$worker" -f /dev/null < /dev/null > /dev/null 2>&1 &
  exec 9<&-
fi

[ -z "${GITHUB_RUNNER_CLEANUP:-}" ] || exec "$GITHUB_RUNNER_CLEANUP"
