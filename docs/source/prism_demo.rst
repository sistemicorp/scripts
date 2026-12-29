Prism Demo
##########


.. _prism-full-install:

Sistemi Lente/Prism programs are deployed as Docker containers, which allows the programs to run in a virtual
environment, and be independent of your host operating system.  This means, for example, that you don't have
to worry about python packages, versions of modules, etc..

This is the program that runs the tests on the production floor, and interfaces with test equipment and the Device Under Test (DUT)

This page runs Prism on its own.  To see Prism and Lente working together, see :doc:`Try It <try_it>`.
There Prism has its own folder, as Prism and Lente can't use the same one.

Requirements
************

* Operating System

  * All these instructions are for Ubuntu 24.04
  * The Docker Prism image is based on Ubuntu 24.04

* Outside Software Requirements

  * Google Chrome browser (other browsers are not tested)
  * install Docker CE (https://docs.docker.com/install/linux/docker-ce/ubuntu/)

    * Several installation methods are described.  The "convenience script" works well.

::

    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh


* Don't miss the step of adding the current user (its well hidden in their instructions)

::

        sudo usermod -aG docker ${USER}


* reboot Ubuntu

* install additional packages

::

    sudo apt update
    sudo apt install git build-essential python3-dev

Clone Sistemi Scripts
=====================

* There is a prescriptive directory structure to use, and that is stored on `github` in a project called ``scripts``
* This `github` repo is where you would ultimately store and version control your own scripts

  * To make the repo your own, instead of cloning the repo, you would *fork* (copy) it,
    making it your own, and then add your own code

* The instructions below will create a folder called *git/scripts* which `git` will copy the required files into

* Clone ``scripts``,

::

    mkdir ~/git
    cd ~/git
    git clone https://github.com/sistemicorp/scripts.git

* Python requirements are only needed on the host for script development, see
  :ref:`_development:Installing Python`.


* The **Prism** Docker container must be `pulled` from docker hub

  * run this pull command to check for updates to **Prism**

::

    docker pull sistemicorp/prismng

* Run Prism

::

    cd ~/git/scripts/public
    ./prism.sh --server=none --restart=no start


* Open Google Chrome to

    http://127.0.0.1:6590

  * The Prism Home page should appear.  It says there is no valid license, this demo does not need one.

.. image:: static/Screenshot_prism_demo_2.png


* Press the Login button (upper right corner)

  * Prism login user/password is admin@here.com/password
  * Other users passwords are `password`
  * These demo users exist because `"demo": true` is set in `public/settings.json`.  For production
    see :ref:`Demo Users and the First Admin <first-admin>`.

* Its a good idea to bookmark this URL, and display bookmark bar in the browser.
* After login the `Scan Traveller` page is shown, the starting point to begin testing.

  * In real production environment, the operator would scan a traveller to
    configure Prism to test a product.  Since this is a demo, we will select a
    test manually.
  * Select `Test Configuration` in the left menu (1)

.. image:: static/Screenshot_prism_demo_1.png

* Run your first script after logging in,

  * Select Group select `example` (1)
  * Select Script select `prod_0.scr` (2)
  * Press button `Validate` (3)
  * If everything checked out, the `Start Testing` button will become enabled, solid blue. (4)
  * The script that will be run is shown (5)

.. image:: static/Screenshot_prism_demo_3.png

* Press `Start Testing` (4) to proceed to the testing view.

.. image:: static/Screenshot_prism_demo_4.png

* Press the `START ALL` (1) button to begin the test.  To test just one channel, press its
  number at the top left of the channel.
* Logging from the test will be shown in each channel's log (2).
* Historical stats of your testing will be shown in the throughput chart (3).
* **Note:** Example tests have delays in them for demo effect.
* `prod_0.scr` test script, demonstrates many features

  * the user will be shown buttons to press, any button will pass.
  * the user will have to enter some text, any text will pass

* this Demo shows only one active "Jig".  Up to eight jigs are supported.

* Prism can be stopped with this command,

::

./prism.sh stop


.. _first-admin:

Demo Users and the First Admin
******************************

This is for a Prism that has no Lente.  The first admin of Lente is made by `install.sh`, see the
:doc:`Installation Guide <install_guide>`, or behind the proxy with ``./proxy.sh admin``, see
:ref:`lente-proxy`.  Lente then sends the accounts to its Prisms with `Sync Users`.

The `@here.com` users exist only because `public/settings.json` has `"demo": true`.  On a fresh install
with `"demo": false` there are no users, and nobody can log in.  For a real deployment,

1. start with `"demo": true` and log in as `admin@here.com`
2. in Account Management, create your own admin account
3. log in as your admin, and delete all the `@here.com` accounts (recommended)
4. set `"demo": false` and restart

With `"demo": false` any remaining `@here.com` accounts are deactivated at startup, and turning
demo back on reactivates them.  There is no self sign up, accounts are created by an Admin.
