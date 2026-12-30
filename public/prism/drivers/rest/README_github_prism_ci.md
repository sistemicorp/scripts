# Example GitHub CI Integration

## Overview
* Tests a firmware build on real hardware, from a GitHub workflow
  * GitHub workflow (GitHub) --> self-hosted action-runner (Prism's host OS) --> `prism_rest_cli.py` --> Prism REST API --> script
* The workflow names the script.  Prism loads it, runs it once and unloads it, so nobody has to log in
  to Prism
* Uses the REST driver, see [README.md](README.md)
* Files of the example:
  * [github_prism_ci.yml](github_prism_ci.yml)
  * [public/prism/scripts/example/prod_v0/githubci_0.scr](../../scripts/example/prod_v0/githubci_0.scr)
  * [public/prism/scripts/example/prod_v0/tstGitHubCIxx.py](../../scripts/example/prod_v0/tstGitHubCIxx.py)
* The workflow downloads the artifact into Prism's `public` folder, and sends its path and the commit
  hash as the start data

### This, or Headless Mode?
* Use this when Prism runs on the computer, for example when operators also use it
* Use Headless Mode when the computer is only for CI and Prism does not run on it.  Each job starts its
  own container, see Headless Mode in the documentation
* Don't use both on one computer, they would share the hardware and the result files

## Security
* A workflow runs commands on the computer.  **Don't connect a runner to a public repository**, anyone
  can open a pull request that runs their code
* The runner's user can read Prism's `public` folder, with the secrets in `settings.json` and the
  station's credential in `.env`
* The token lets a client run any script on the station that lists the `rest` driver

## Setup GitHub Self-Hosted Action-Runner
(See GitHub documentation [add-runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
for more details)
* The action-runner executes on the system that is hosting the Prism Docker
* From your GitHub repo that generates the artifact to be used in testing
  * Click 'Actions' (1), then 'Runners' (2), then 'New runner' (3)
![github_runner1](assets/github_action_runner_setup_1.png)

  * Click 'New self-hosted runner' (4)

![github_runner2](assets/github_action_runner_setup_2.png)

  * Select 'Linux' (5) and 'x64' (6) and follow instructions 'Download' (7) and 'Configure' (8)
    * On the system hosting the Prism docker, start in the 'scripts/public' directory (the first step
    should create scripts/public/actions-runner)
    * When `config.sh` asks for additional labels, enter `prism`, or add `--labels prism` to the
    command.  The workflow uses the label to find this computer
    * 'token' (9) is specific to this attempt to install a self-hosted action-runner and is only
    valid for about 1/2 hour.
      * Refresh page or click 'New self-hosted runner' again to generate a new token.

![github_runner3](assets/github_action_runner_setup_3.png)
* The action-runner must be started for the integration to work
  * To manually start, see last instruction of 'Configure' above
  * It can be installed as a service to start when the machine starts
    * [Configuring the self-hosted runner application as a service](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-application)

### More Than One Repo
* A runner of a repo only takes the jobs of that repo.  A GitHub organization can share a runner, a
  personal account can't
* Install one runner for each repo, each in its own folder in `public/actions-runner`, for example
  `public/actions-runner/<repo>`.  The workflow needs no change for this

## GitHub Workflow Setup
* Set `rest_api_token` in Prism's `settings.json`, and restart Prism.  Add the same value to the GitHub
  repo as an Actions secret with the name `PRISM_REST_TOKEN`
* The workflow is part of the repository that generates the artifact being tested
  * Copy [github_prism_ci.yml](github_prism_ci.yml) to its '.github/workflows' directory, and update
  as required

![github_workflow1](assets/github_workflow_setup_1.png)

* `--script` is your script, and `--sub Key=Value` sets one of its subs, repeat it for each sub
* `--wait` is how long the job tries again while the hardware is used by another script, or Prism
  restarts
  * Prism never takes hardware from an operator's script, even if it is idle.  An operator must exit it
  * CI can run while an operator's script for other hardware is loaded, unless Prism is set to
  one script at a time, see Prism Settings in the documentation
* `--timeout` is how long the test can run.  `timeout-minutes` must be longer than both together
* With `use_https`, see the comment in the workflow
* For a pull request `GITHUB_SHA` is GitHub's test merge, not the last commit of the branch.  Use
  `${{ github.event.pull_request.head.sha }}` for that

## Your Script
* The script must list the `rest` driver, with one channel, and be on the station.  A job can't send one
* Don't use operator prompts, they end the test item at once with an error
* Call `self.rest.set_result()` with a reason when something fails that is not a measurement.  The job
  summary shows it
* Give each item a `timeout`, also the teardown.  A cancelled test still runs its teardown

## Run Example Test
* Start the action-runner (see above).  Prism must be running, nobody has to log in
* In the GitHub repo with the workflow, locate the workflow and run it:

![githubci_run_2](assets/githubci_run_2.png)

* The script runs in Prism, and an operator can watch it in the Test Portal
* The job fails if the test does not PASS.  The summary of the job shows the result, and which items and
  measurements failed
* Cancelling the job stops the test, and its teardown runs

## Debug Example Test
* Check the output of the workflow job, the last lines have the reason:
  * `HTTP 401` - the GitHub secret is not the same as `rest_api_token`
  * `HTTP 404: there is no script` - the station does not have the script, sync it from Lente
  * `HTTP 404, the reply is not JSON` - this version of Prism is too old to load a script
  * `HTTP 409: the most scripts are loaded already` - exit a script in Prism, or increase
    `Test scripts at the same time` in the settings of this Prism in Lente
  * `HTTP 422` - the script or one of its subs can't be used
  * `HTTP 503` - `rest_api_token` is not set in `settings.json`
  * `hardware ... is in use by another script` - exit that script in Prism
  * `the rest driver of this station is too old` - sync the scripts from Lente
  * `Connection refused` - Prism is not running
* The job waits for a runner - check that the action-runner is started, and has the label `prism`
* Check that the action-runner received the job, its terminal shows `Running job: prism_ci_test`
* Check that Prism received the request, `grep "load: " public/log/prism.log`
* `artifact ... is not in ...` means the action-runner is not installed in `public/actions-runner`
