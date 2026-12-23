# Sistemi Lente/Prism PCBA Production Test System

* A framework to develop automated PCBA production test fixtures
* Single PC can control multiple test fixtures
* Write Python scripts to control measurement equipment and other fixtures
* APIs for recording measurements, setting Pass/Fail, locking resources, etc
* Server dashboard to monitor production yield, rate, etc.
* Check out the [PDF](https://github.com/sistemicorp/scripts/blob/master/SistemiLentePrism_Overview.pdf) Overview slide deck for more information
* Check out online documentation [docs](https://sistemicorp.github.io/scripts/build/html/index.html)
* Check out [BOND](https://github.com/sistemicorp/scripts/blob/master/public/prism/drivers/A4401_BOND/a4402-SPC_ProductBrief_01.pdf) Open Source PCBA tester
* postgresql backend
* deployed as Docker containers for easy installation

# AI Assistant
The Prism Assistant is an MCP server in this repo. It lets an AI assistant, such as Claude Code or
Claude Desktop, help you write tests, and plan a deployment or an upgrade. To install it, and run it
with Claude Code (needs the `.venv` of the
[development setup](https://sistemicorp.github.io/scripts/build/html/_development.html#installing-python)),

    cd ~/git/scripts
    source .venv/bin/activate
    pip install -r assistant/requirements.txt
    claude

Approve the `prism-assistant` server when asked. See
[Prism Assistant](https://sistemicorp.github.io/scripts/build/html/_assistant.html) for other AI
assistants, and what it can do.

# Screenshots
![prism_1](docs/source/static/Screenshot_test_01.png)

![prism_2](docs/source/static/Screenshot_lente_throughput.png)


    
# Contact
* email: `info@sistemi.ca`
