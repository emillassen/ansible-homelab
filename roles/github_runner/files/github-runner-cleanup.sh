#!/bin/sh
# Managed by Ansible (roles/github_runner). The runner runs this before and after every job
# (ACTIONS_RUNNER_HOOK_JOB_STARTED and _COMPLETED), as the runner user. A hosted runner is a
# new machine per job; this one isn't, so whatever a job left behind goes here: containers,
# their volumes and networks (a cancelled job never reaches its own teardown), and files
# containers wrote into the workspace as root, which checkout's clean can't delete.
# Images stay, so the next job doesn't pull them again. Never fails the job.
work=/opt/actions-runner/_work
docker ps -aq | xargs -r docker rm -f > /dev/null 2>&1
docker volume prune --all --force > /dev/null 2>&1
docker network prune --force > /dev/null 2>&1
if [ -n "$(find "$work" ! -user "$(id -un)" -print -quit 2> /dev/null)" ]; then
  docker run --rm -v "$work:/w" alpine:3 chown -R "$(id -u):$(id -g)" /w > /dev/null 2>&1
fi
exit 0
