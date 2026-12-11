# github_runner

VM `ci` (`219`): a self-hosted GitHub Actions runner for `emillassen/sift`, so its CI costs no Actions minutes. Sift is private, and its 2,000 free minutes a month went in a day of Renovate PRs at about 90 minutes a run. The workflow picks it with `runs-on: [self-hosted, sift]`. The repository and label are host vars (`github_runner_repo`, `github_runner_label`): a personal account's runner serves one repository, so a runner for another repository is another host with this role. ansible-homelab stays on GitHub's runners: it's public, so they're free, and a self-hosted runner on a public repository would run a stranger's fork PR on the LAN.

- One runner, so one job at a time: a sift run's six contract jobs take turns, about 90 minutes in all.
- The runner is GitHub's release, installed once at the pinned version and checked against the SHA-256 in its release notes. After that it updates itself: GitHub refuses jobs to a runner more than 30 days behind, so a pin waiting on a merge would stop CI. `github_runner_version` only matters to a rebuilt guest.
- It runs as `runner` from `/opt/actions-runner`, under `github-runner.service`. `runner` is in the `docker` group, which is root on this guest (README "Accepted risks").
- Docker is Ubuntu's, with published ports bound to `127.0.0.1`, as on `code`. Not `docker_host`: its Loki logging and published-port checks are for services, and these containers last one job.
- `/usr/local/bin/github-runner-cleanup.sh` runs before and after every job: it removes every container, volume and network, and gives back to `runner` any files containers wrote into the workspace as root. A hosted runner is a fresh machine each job; this one starts each job from the same state instead. Images stay; `docker-image-prune.timer` removes the unused ones on Sundays at 14:00.
- The Android SDK is the command-line tools in `/opt/android-sdk` (`ANDROID_HOME` in the unit). Sift's setup action installs the platform and build-tools itself.
- The nightly deploy and unattended-upgrades' 02:00 reboots can cut off a job that's running; re-run it from GitHub.

## The token

Each runner's repository has a token of its own, in host vars as `github_runner_admin_token`; `ci`'s is `vault_github_sift_runner_token`. It's a fine-grained personal access token: Resource owner your account, Repository access "Only select repositories" with `sift` alone, permission Administration read and write (Metadata read-only comes with it). One token per repository, because Administration can turn off a repository's ruleset: a shared token would put ansible-homelab's required `lint`, and so the nightly deploy, in reach of a runner's token. An apply uses it only when the runner isn't registered yet, on the controller, to get a one-hour registration token; it never reaches the guest. GitHub mails you before it expires; an expired one matters only to the next rebuild.

## Re-register

A rebuilt guest registers itself under the same name and replaces the old registration. To register this one again (after removing it in GitHub, Settings → Actions → Runners):

```sh
sudo systemctl stop github-runner
sudo rm /opt/actions-runner/.runner /opt/actions-runner/.credentials /opt/actions-runner/.credentials_rsaparams
```

Then `run apply --limit ci`.

## Check

```sh
systemctl status github-runner
journalctl -u github-runner -f
```

GitHub shows the runner as Idle or Active under sift's Settings → Actions → Runners.

## Resources

1. https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/about-self-hosted-runners
1. https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/running-scripts-before-or-after-a-job
1. https://docs.github.com/en/rest/actions/self-hosted-runners#create-a-registration-token-for-a-repository
1. https://github.com/actions/runner/releases
