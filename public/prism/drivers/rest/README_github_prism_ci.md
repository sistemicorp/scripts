# Example GitHub CI Integration

## Overview
* Tests a firmware build on real hardware, from a GitHub workflow
  * GitHub workflow (GitHub) --> self-hosted action-runner (Prism's host OS) --> `prism_rest_cli.py` --> Prism REST API --> script
* Uses the REST driver, see [README.md](README.md)
* Files of the example:
  * [github_prism_ci.yml](github_prism_ci.yml)
  * [public/prism/scripts/example/prod_v0/githubci_0.scr](../../scripts/example/prod_v0/githubci_0.scr)
  * [public/prism/scripts/example/prod_v0/tstGitHubCIxx.py](../../scripts/example/prod_v0/tstGitHubCIxx.py)
* The workflow downloads the artifact into Prism's `public` folder, and sends its path and the commit
  hash as the start data

## Setup GitHub Self-Hosted Action-Runner
(See GitHub documentation [add-runners](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
for more details.  Note warning regarding public repositories)
* The action-runner executes on the system that is hosting the Prism Docker
* From your GitHub repo that generates the artifact to be used in testing
  * Click 'Actions' (1), then 'Runners' (2), then 'New runner' (3)
![github_runner1](assets/github_action_runner_setup_1.png)

  * Click 'New self-hosted runner' (4)

![github_runner2](assets/github_action_runner_setup_2.png)

  * Select 'Linux' (5) and 'x64' (6) and follow instructions 'Download' (7) and 'Configure' (8)
    * On the system hosting the Prism docker, start in the 'scripts/public' directory (the first step
    should create scripts/public/actions-runner)
    * 'token' (9) is specific to this attempt to install a self-hosted action-runner and is only
    valid for about 1/2 hour.
      * Refresh page or click 'New self-hosted runner' again to generate a new token.

![github_runner3](assets/github_action_runner_setup_3.png)
* The action-runner must be started for the integration to work
  * To manually start, see last instruction of 'Configure' above
  * It can be installed as a service to start when the machine starts
    * [Configuring the self-hosted runner application as a service](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-application)

## GitHub Workflow Setup
* Set `rest_api_token` in Prism's `settings.json`, and add the same value to the GitHub repo as an
  Actions secret with the name `PRISM_REST_TOKEN`
* The workflow is part of the repository that generates the artifact being tested
  * Copy [github_prism_ci.yml](github_prism_ci.yml) to its '.github/workflows' directory, and update
  as required

![github_workflow1](assets/github_workflow_setup_1.png)

## Run Example Test
* Start the action-runner (see above)
* In Prism, select the script `public/prism/scripts/example/prod_v0/githubci_0.scr`, Validate, then
  Start Testing
* In the GitHub repo with the workflow, locate the workflow and run it:

![githubci_run_2](assets/githubci_run_2.png)

* The script runs in Prism, and the workflow job shows its result.  The job fails if the test does not
  PASS.

## Debug Example Test
* Check the output of the workflow job, the last line has the reason:
  * `HTTP 404: no loaded script has the target FW_CI` - the script is not started in Prism
  * `HTTP 409` - the channel is already testing
  * `HTTP 401` - the GitHub secret is not the same as `rest_api_token`
  * `HTTP 503` - `rest_api_token` is not set in `settings.json`
  * `Connection refused` - Prism is not running
* Check that the action-runner received the job, its terminal shows `Running job: prism_ci_test`
* Check that Prism received the request, `grep "play: target" public/log/prism.log`
* `artifact ... is not in ...` in the Prism log means the action-runner is not installed in
  `public/actions-runner`
