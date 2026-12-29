# github_runner

VM `ci` (`219`): self-hosted GitHub Actions runners for `emillassen/sift` and `emillassen/litbo`, so their CI costs no Actions minutes. Both are private, and the 2,000 free minutes a month went in a day of sift's Renovate PRs at about 90 minutes a run. ansible-homelab stays on GitHub's runners: it's public, so they're free, and a self-hosted runner on a public repository would run a stranger's fork PR on the LAN.

The runners are `github_runners` in host vars, each with its repository: a personal account's runner serves one. `ci` has three:

| Runner                                                                  | Label        | Takes                            | User           | Docker |
| ----------------------------------------------------------------------- | ------------ | -------------------------------- | -------------- | ------ |
| `ci` (`github-runner.service`, `/opt/actions-runner`)                   | `sift`       | the contract jobs, one at a time | `runner`       | yes    |
| `ci-build` (`github-runner-build.service`, `/opt/actions-runner-build`) | `sift-build` | `bar`                            | `runner-build` | no     |
| `ci-litbo` (`github-runner-litbo.service`, `/opt/actions-runner-litbo`) | `litbo`      | everything, alone                | `runner-litbo` | no     |

So `bar` runs beside the contract jobs, and litbo's jobs run alone. Each runner has a user, a workspace, a `~/.gradle` and an Android SDK of its own. Sift's two at once peak at about 10 of `ci`'s 12 GB, and litbo's Gradle takes up to 6.

- `/usr/local/bin/github-runner-turn.sh` runs before every job and waits for its turn: `turn: shared` runners overlap, a `turn: exclusive` one waits until no other job runs, and the others wait for it. The lock (`/etc/github-runner-turn.lock`) belongs to the job's own process, so a job that's cancelled or cut off frees it. A waiting job shows "Waiting for another repository's job on this machine." under "Set up runner". Assume the wait counts towards a job's `timeout-minutes`; sift's jobs with short ones are in `turn_skip` and don't wait.
- The runner is GitHub's release, installed once at the pinned version and checked against the SHA-256 in its release notes. After that it updates itself: GitHub refuses jobs to a runner more than 30 days behind, so a pin waiting on a merge would stop CI. `github_runner_version` only matters to a new runner or a rebuilt guest.
- `runner` is in the `docker` group, which is root on this guest (README "Accepted risks"). The others aren't, so `bar` and litbo's jobs can't control Docker. All runners share the guest's network, though: a server a contract job publishes on `127.0.0.1` is reachable from `bar` too.
- Docker is Ubuntu's, with published ports bound to `127.0.0.1`, as on `code`. Not `docker_host`: its Loki logging and published-port checks are for services, and these containers last one job.
- `/usr/local/bin/github-runner-cleanup.sh` runs before (after the turn) and after every job of the Docker runner, and only that one: it removes every container, volume and network, and gives back to `runner` any files containers wrote into `/opt/actions-runner/_work` as root. A hosted runner is a fresh machine each job; this one starts each job from the same state instead. Because it removes every container, only one runner per host may have `docker: true`; the role refuses a second. The role only ever adds the `docker` group, and refuses an apply while a `docker: false` runner's user has it (stop that runner, then `gpasswd --delete <user> docker`). Moving Docker to another runner isn't supported as is: the cleanup is written for `/opt/actions-runner/_work`. Images stay; `docker-image-prune.timer` removes the unused ones on Sundays at 14:00.
- Each SDK (`android_home`, `ANDROID_HOME` in the unit) is the command-line tools, downloaded and unpacked as the runner's user: jobs write into the SDK, so root touches nothing inside it. Each repository's jobs install the platform and build-tools themselves.
- `/etc/needrestart/conf.d/60-github-runner.conf` makes needrestart ignore the jars in each runner's `_work` and its user's home (Gradle's and Robolectric's caches). It flags a Java process with an open jar newer than itself, which Gradle has during every build, so `run verify` failed on "needs restart (old libraries)" and an apt run could restart a runner mid-job. Old system libraries are still reported.
- The nightly deploy and unattended-upgrades' 02:00 reboots can cut off a job that's running; re-run it from GitHub. A change to any runner's unit restarts them all.

## The token

Each runner's repository has a token of its own, in host vars under `github_runner_admin_tokens`: `vault_github_sift_runner_token` and `vault_github_litbo_runner_token`. It's a fine-grained personal access token: Resource owner your account, Repository access "Only select repositories" with that one alone, permission Administration read and write (Metadata read-only comes with it). One token per repository, because Administration can turn off a repository's ruleset: a shared token would put ansible-homelab's required `lint`, and so the nightly deploy, in reach of a runner's token. An apply uses it only when the runner isn't registered yet, on the controller, to get a one-hour registration token; it never reaches the guest. GitHub mails you before it expires; an expired one matters only to the next rebuild.

## Re-register

A rebuilt guest registers its runners under the same names and replaces the old registrations. A runner that is already registered keeps its registration: a changed `repo`, `name` or `label` in host vars only takes effect once it's registered again. To register one again (after removing it in GitHub, Settings → Actions → Runners), with its unit and directory:

```sh
sudo systemctl stop github-runner
sudo rm /opt/actions-runner/.runner /opt/actions-runner/.credentials /opt/actions-runner/.credentials_rsaparams
```

Then `run apply --limit ci`.

## Check

```sh
systemctl status github-runner github-runner-build github-runner-litbo
journalctl -u github-runner-build -f
```

GitHub shows each runner as Idle or Active under its repository's Settings → Actions → Runners.

## Resources

1. https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/about-self-hosted-runners
1. https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/running-scripts-before-or-after-a-job
1. https://docs.github.com/en/rest/actions/self-hosted-runners#create-a-registration-token-for-a-repository
1. https://github.com/actions/runner/releases
