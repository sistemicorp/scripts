Prism Without Lente
###################


.. _prism-full-install:

Prism can run on its own, without Lente.  Use it to develop scripts, or for a single station that needs no
dashboard.  It runs the same scripts, and keeps the results in files on the computer.

Without Lente

* you get the scripts with `git`, not with `Sync Script`
* you make the accounts on the Prism itself
* the results are in `public/result/prism/stage`, there is no database, chart or search

To see Prism and Lente working together, see :doc:`Try It <try_it>`.  There Prism has its own folder, as Prism and
Lente can't use the same one.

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

Get the Scripts
***************

The example scripts are in a `git` repo called ``scripts``.  To write your own scripts, *fork* (copy) the repo and
clone your fork instead.

::

    mkdir -p ~/git
    cd ~/git
    git clone --filter=blob:none https://github.com/sistemicorp/scripts.git

``--filter=blob:none`` makes the download smaller, see :ref:`Clone Your Repo <partial-clone>`.

Python is only needed on the host for script development, see :ref:`_development:Installing Python`.


.. _first-admin:

Make the First Admin
********************

A new Prism has no accounts.  Add your own, with the role `ADMIN`::

    cd ~/git/scripts/public
    ./prism.sh admin me@example.com

`me@example.com` is the login name, it can also be a name like `admin1`.  Prism sends no emails.

It asks for a password of at least 12 characters.  If the Prism image is not on the computer it is downloaded first,
which takes a few minutes.

If there is no `settings.json` in the folder it makes one, with a `site_key` of its own.  Only your Ubuntu account
can read the file.  A `settings.json` that is there is not changed.

To change a setting of this Prism edit that file, and start Prism again.  The last column of
:ref:`prism_settings:All Settings` has their names, and :doc:`settings.json <settings_json>` has examples.

* There is no self sign up.  Make the other accounts in `Admin`, `Account Management`.
* If it says that the image is too old, update it with ``./prism.sh --server=none update``.

This is only for Prism.  The first admin of Lente is made by `install.sh`, see the
:doc:`Installation Guide <install_guide>`, or behind the proxy with ``./proxy.sh admin``, see :ref:`lente-proxy`.
Lente then sends the accounts with the role `Sync Users` to its Prisms by itself.


Start Prism
***********

::

    ./prism.sh --server=none start

Open http://127.0.0.1:6590 in Google Chrome.  The Prism Home page says that there is no valid license, you don't
need one to run tests.

.. image:: static/Screenshot_prism_demo_2.png

Press the Login button (upper right corner), and use the login name and password of your admin account.

``--server=none`` is saved, next time ``./prism.sh start`` is enough.


Run a Test
**********

* After login the `Scan Traveller` page is shown, the starting point to begin testing.

  * In real production environment, the operator would scan a traveller to
    configure Prism to test a product.  Here we select a test manually.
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

* This example shows only one active "Jig".  Up to eight jigs are supported.

* Prism can be stopped with this command::

    ./prism.sh stop


.. _forgotten-prism-password:

Forgotten Password
******************

If another Admin can log in, they set a new password in `Account Management`.  This also works for all other
accounts.

If no Admin can log in, set a new password from a terminal on the Prism computer::

    cd ~/git/scripts/public
    ./prism.sh admin --reset me@example.com

* Prism can keep running, and a running test goes on.  Whoever is logged in with this account is logged out.
* The account must be an Admin.  It keeps its roles, and is made `Active`.
* If you don't know the login name of the Admin account, leave out ``--reset`` and use another one.  This adds a new
  Admin, who can see all accounts in `Account Management`.
* After many failed logins Prism refuses more of them for up to 10 minutes, also with the new password.
* Don't delete `public/users.sqlite`, it has all the accounts.

**A Prism with a Lente** gets its accounts from Lente.  Set the password there, Prism gets it
by itself.  If Lente can't be used, for example because it is down, both commands also work on this Prism, in
`~/prism/public`.  When Lente is back it replaces the password of an account that came from Lente.


.. _prism-gets-lente:

Connect It to a Lente Later
***************************

Install Prism again with `install.sh`, see :ref:`Install a Prism <install_guide:5. Install a Prism>`.

* It asks for the `site_key` of Lente, and makes a new folder, `~/prism/public`.  Lente sends it the scripts and its
  settings, and the accounts with the role `Sync Users`.
* If you changed settings of this Prism, set them in Lente too, see :doc:`Prism Settings <prism_settings>`.
* Your clone of the scripts repo is not changed.  Don't connect the clone itself to Lente, `Sync Script` replaces
  all of its `public/prism`.
* The results of before stay in the old folder, they are not sent to Lente.

**The other way**, a Prism that had a Lente and is started with ``--server=none``, goes on with the settings that it
got from Lente, see :ref:`prism_settings:The Saved File`.

If you do use the same folder with a Lente, first replace the `site_key` in its `settings.json` with the one of
Lente.  With another `site_key` Lente's scripts and image are refused.
