Installation Guide
##################

This guide installs one Lente and its Prism stations for production, from start to finish.  Follow
it in order.  The details of each step are in :doc:`Deployment <_deployment>`.

To only try Prism/Lente on one computer, see :doc:`Try It <try_it>`.  For production on one computer, see
:ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.

An AI assistant can help you with the plan and these steps, see :doc:`Prism Assistant <_assistant>` for how to install and
run it.  Use its `plan_deployment` prompt.


1. Plan
*******

Decide these before you install anything, some are hard to change later.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Decide
     - Notes
   * - Computer names
     - Lente knows each station by its name, and a renamed station must be enrolled again.  See
       :ref:`Prism Computer Names <prism-computer-names>`.
   * - Lente's IP address
     - It must be fixed, every Prism connects to it.  This guide uses `192.168.0.10`.  See
       :ref:`IP Addressing <_prodplan:IP Addressing>`.
   * - HTTPS
     - All computers directly below a Lente use the same as that Lente, see :doc:`Security <_security>`.
   * - Your scripts repo
     - Lente runs from your own private copy of the `scripts` repo, see
       :ref:`Your Own Git Repo <_development:Your Own Git Repo>`.
   * - License
     - Without a license file, a Prism sends only a limited number of results to Lente.  Ask
       info@sistemi.ca for one.

The installation makes a `site_key`, one secret for all your computers.  Keep it and the passwords in
your password manager.  Don't commit them to Git.


2. Prepare Each Computer
************************

Do this on the Lente computer and on each Prism computer.

#. Check the :ref:`System Requirements <_deployment:System Requirements>`, and install Ubuntu 24.04.
#. Make two Ubuntu accounts: one for the operator, and an admin account that has the Prism/Lente
   files.  See :ref:`Ubuntu File System and Users <deployment-ubuntu-filesystem>`.
#. Install Google Chrome, and from the admin account `curl`::

       sudo apt install curl

#. Give the Lente computer its fixed IP address, and connect all computers to a wired network.

The script `install.sh` does the rest.  It installs Docker, sets the name of the computer, and
installs and starts Prism or Lente.  It shows each command that it runs with `sudo`.

.. _install-offline-prism:

**A Prism without internet access.**  It gets everything from Lente, except Docker.  Install Docker
while the computer still has internet access, before it goes on the production LAN::

    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    sudo usermod -aG docker ${USER}


3. Install Lente
****************

Run this on the Lente computer, from the admin account.  It needs internet access::

    curl -fO https://raw.githubusercontent.com/sistemicorp/scripts/master/public/install.sh
    bash install.sh --lente

Without an address after ``--lente`` it installs the root Lente, the one that has no other Lente above it.  For a
Lente that gets its scripts from another one, see :ref:`install_guide:Install a Lente Below Another Lente`.

It asks for,

* the name of the computer
* the SSH address of your scripts repo, for example `git@github.com:my-company/scripts.git`.  It
  shows a key, add it to the repo as a deploy key without write access.  This also works with another
  Git service than GitHub.  If you don't have a repo yet press Enter, you can
  :ref:`change to your own repo <change-scripts-repo>` later
* if the fingerprints of the Git service are right.  Compare them with those on its web site, for GitHub see `GitHub's
  SSH key fingerprints
  <https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints>`__
* the branch of your repo that Lente uses.  The default is the main branch.  With another one, for example
  `release`, you decide what the stations get, by merging into it
* if you want HTTPS.  The browser asks you to accept the certificate the first time, see
  :doc:`Security <_security>`
* an email and a password for your admin account

It makes the `site_key` and the database password, and installs the service for the
:ref:`git pull <lente-git-pull>` button.  At the end it shows the addresses of Lente, and how to see the `site_key`.
From another computer use the address of the network that both computers are on, for example the VPN.
Copy the `site_key` to your password manager, every computer needs it.

.. _find-site-key:

**Find the site_key again.**  On the Lente computer, from the admin account::

    grep -hs site_key ~/git/scripts/public/settings.json ~/lente/public/settings.json

It is a secret, don't send it by email or chat.

Open Lente and log in with your own account.  `Home` shows the `Setup` panel.

.. _setup-panel:

The Setup Panel
===============

The panel lists what is left to do, only for an Admin.  Lente checks each step itself, so there is nothing to
tick.  Do the steps from top to bottom.  You can go on while you wait for something, for example the license.

.. image:: static/Screenshot_lente_setup.png
   :alt: The Setup panel on Home of a new Lente

* **Use your own scripts**: done if you gave the address of your own repo.  Else it shows the command to
  :ref:`change to it <change-scripts-repo>`
* **Add your license**: commit the file to your own repo as `public/sistemi.lic`, see
  :ref:`Add your license <commit-license>`.  Then pull it on Lente and start Lente again.  Lente sends it to the
  stations
* **Create an account for the stations**: see step 4 below.  Done when an active account that is not an Admin has
  `Sync Users`
* **Connect your first Prism**: see step 5 below
* **Send the accounts to the Prism**: Lente does it by itself.  Done when the Prism has them, until then nobody can
  log in to it
* **Run a test**: see step 6 below.  Only results since the first Prism connected count, if you kept an older database
* **Set up email (optional)**: on the `Settings` page, see :ref:`Email <email-notifications>`

`Hide` hides the panel for all Admins, `Setup` in the `Admin` menu opens it again.  When all steps are done, except
the optional one, the panel and the menu entry are gone for good.  Problems after that are in the `Health` column.

A Lente below another Lente gets its scripts and license from there, so it doesn't have these two steps.

If it stops, correct what it says and run the same command again.  It keeps what is already there.
Until Lente has started once it downloads the released image, also if the computer has an older one.

To change how this Lente works, go to `Admin`, `Settings`.  The defaults are good for most sites, see
:doc:`Lente Settings <lente_settings>`.

`install.sh` saved the `site_key`, the database password and what else Lente needs to start in
`~/git/scripts/public/settings.json`.  You don't need to edit this file.  It is not in your repo, so keep a
:ref:`backup <install_guide:7. Back Up Lente>`.


4. Make Your Accounts
*********************

In Lente go to `Admin`, `Account Management`,

#. press `New Account` and make an account to set up and check the stations, with `Active`, `CONFIGMAN` and
   `Sync Users`.  `CONFIGMAN` can select the script to run.  A password needs at least 12 characters
#. make an account for each operator, with `Active`, `OPERATOR` and `Sync Users`.  With `OPERATOR` only, a
   test is started from a traveller.  The login name can be a name like `operator1`, an operator needs no email
#. check your own account.  `install.sh` gave it `ADMIN` and `Sync Users`, which lets Lente send it to the
   stations.  Better remove `Sync Users`, else somebody who gets its password at a station is also an Admin of Lente

See :doc:`Lente Accounts <lente_accounts>` for the other roles.


5. Install a Prism
******************

Do one Prism completely, steps 5 and 6, before you start on the next one.

#. On the Prism computer, open Lente in the browser and log in.
#. In the `Station Manager`, under `Station Credentials`, press `New Code`.  Select the type
   `Prism`, enter the name that the computer will have, for example `line1-eol-01`, and press `Create`.
   Lente adds the type to the name, so this station is `line1-eol-01 Prism`.  The section `Settings` can stay closed,
   the defaults are good for most stations.
#. It shows a command and a code.  Copy the command, and paste it in a terminal of the admin account.
#. Enter the `site_key` and the code when it asks for them.  The `site_key` is in your password manager, or see
   :ref:`Find the site_key again <find-site-key>`.

The command gets `install.sh` from Lente, and checks that it was not changed on the way.  So copy the
command, don't type it.

It gets the Prism image from Lente, the Prism needs no internet access if it has Docker.  Right after
Lente is installed it waits until Lente has the image itself.  At its first start Prism gets its
scripts, license and settings from Lente.  After that it always restarts and runs tests without Lente, also if the
network fails.

Lente then sends it the accounts that have `Sync Users`, by itself.  It takes up to a minute.  Until then nobody can
log in to this Prism.

To change the settings of all Prisms use `Prism Defaults` in the `Station Manager`, and for one Prism `Settings`.  You
don't edit a file on the Prism computer, see :doc:`Prism Settings <prism_settings>`.


6. Check the Station
********************

On the Prism, open https://127.0.0.1:6590 in Chrome, or `http` if you don't use HTTPS, and make a bookmark for
the operator.

#. Log in with the `CONFIGMAN` account of step 4.  The top of the page shows `Lente: connected`.
#. Run a test, see :ref:`Try It <try_it:3. Run a Test>`.  Use one of your own scripts if you have one.
#. Find the result in the Lente `Result Search`.
#. In the Lente `Station Manager`, the station's `Site Key` and `Health` show `OK`, and its
   `Scripts` version is the same as Lente's.
#. Restart the computer.  Prism starts by itself, and connects to Lente.
#. Log in as an operator, from the operator's Ubuntu account.

Restart the Lente computer once too, and check that Lente and the database start by themselves.

Test jigs, scanners and programming tools are in the
:ref:`Prism Computer Checklist <prism-computer-setup>`.


7. Back Up Lente
****************

If the Lente computer fails, you need two backups to replace it.  Keep them on another computer.

**The results**, every day.  This can run while Lente is in use::

    docker exec lente_postgres pg_dump -U postgres -Fc resultbasekeysv1 > results.dump

**The Lente files**, after a change to accounts, stations or settings, also those of a Prism, from the `public`
folder: `.env`, `stations.sqlite`, `users.sqlite`, `settings.json` and `sistemi.lic`, and with HTTPS `cert.pem` and
`key.pem`.  `.env` can only be read with `sudo`.  Without `stations.sqlite` every station must be enrolled again, and
the settings of Lente and the Prisms are lost.  The stations refuse a Lente with another `cert.pem`.  These files have
secrets, keep them private.

The settings of a Prism need no other backup.  To replace a Prism computer, make a new code for the same name, it gets
the settings of the old one.

To restore, install the new computer as in :ref:`install_guide:Install Lente by Hand`, with the same name
and IP address, and with the database password that is in your backup of `settings.json`.  Don't make new
settings.  Before you start Lente, copy the files back to `public`, and load the results::

    docker exec lente_postgres createdb -U postgres resultbasekeysv1
    docker exec -i lente_postgres pg_restore -U postgres -d resultbasekeysv1 < results.dump

If you use the :ref:`station log purge <_database:Purge Old Station Logs>`, make its user first, see
:ref:`Restore a Backup <_database:Restore a Backup>`.

Try a restore on a spare computer before you need it.


8. Next
*******

Once the system works,

* turn on the security features you need, for example manifest checking, see
  :doc:`Security <_security>`
* stay on a fixed version of Prism and Lente, see
  :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`
* send results to a central Lente, see :doc:`System <_system>` and
  :doc:`Lente in the Cloud <lente_cloud>`


Install a Lente Below Another Lente
***********************************

A Lente at a factory can get its scripts and images from the root Lente, and send its results to it.
It needs internet access to install Docker and the database, but no scripts repo.

#. In the `Station Manager` of the Lente above, press `New Code`.  Select the type `Lente`, and
   enter the name that the computer will have, for example `factory-2`.
#. Paste the command that it shows in a terminal of the new computer.
#. Enter the code and the `site_key` when it asks for them, and answer the questions as in step 3.
#. Log in to the new Lente and follow its :ref:`Setup panel <setup-panel>`.

If the Lente above uses HTTPS no command is shown, it must then be behind the proxy, see
:doc:`Lente in the Cloud <lente_cloud>`.  Get the script from GitHub, and give the address of the proxy::

    curl -fO https://raw.githubusercontent.com/sistemicorp/scripts/master/public/install.sh
    bash install.sh --lente https://lente.example.com

Its files are in `~/lente/public`.  The Prisms below it are installed as in step 5, with a code from this
Lente.


Install by Hand
***************

These are the steps of `install.sh`, for a computer where it can't be used.  First install Docker and
set the name of the computer::

    sudo hostnamectl set-hostname line1-eol-01
    sudo apt install curl git
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    sudo usermod -aG docker ${USER}

Restart the computer.


.. _lente-full-install:

Install Lente by Hand
=====================

.. _lente-demo-postgres:

**Database.**  Start Postgres, with your database password in place of `<db password>`::

    mkdir -p ~/lente_postgres_data
    docker run --name lente_postgres --restart=always -p 127.0.0.1:5432:5432 \
        -v ~/lente_postgres_data/datadir:/var/lib/postgresql/data \
        -e POSTGRES_PASSWORD='<db password>' -d postgres:16

Only this computer can reach the database.  The password is set the first time Postgres starts,
changing it in this command later has no effect.

**Settings.**  Clone your scripts repo to `~/git/scripts`, and make `public/settings.json` from the starter file for
Lente, so that only your account can read it::

    cd ~/git/scripts/public
    cp ../docs/source/static/settings_lente.json settings.json
    chmod 600 settings.json

If your repo has no `docs` folder, copy the text from :ref:`settings_json:Starter Files`.  Edit the new file,

* `site_key`: your key, make it with
  ``python3 -c "import secrets; print(secrets.token_urlsafe(24))"``
* `postgres`, `pw`: your database password.  Make it the same way, don't use the `site_key`
* for HTTPS add ``"use_https": true``, and make a certificate, see :doc:`Security <_security>`

**Your account.**  It asks for a password::

    docker run --rm -it --entrypoint python -v $(pwd):/app/public sistemicorp/lente \
        -m web_app.common.add_admin me@example.com

**Start Lente**::

    ./lente.sh --restart=always start

Open http://127.0.0.1:6595 and log in.  The top of the page shows `dB Connected`.

For the `git pull` button see :ref:`Lente Git Pull <lente-git-pull>`.


.. _install-prism-by-hand:

Install a Prism by Hand
=======================

Get `prism.sh` from Lente.  If Lente uses HTTPS, use ``curl -k`` and `https`, and get `cert.pem` the same
way::

    mkdir -p ~/prism/public
    cd ~/prism/public
    curl -O http://192.168.0.10:6595/prism.sh
    chmod +x prism.sh

In the same folder make `settings.json`, with your `site_key`.  Add ``"use_https": true`` if Lente uses it.  All other
settings come from Lente, see :doc:`Prism Settings <prism_settings>`::

    {
      "site_key": "<your site_key>"
    }

Let only your account read it, with ``chmod 600 settings.json``.

Enrol the station with Lente.  It shows the name of the station and waits for a code, see
:ref:`Station Enrolment <station-enrolment>`::

    ./prism.sh --server=192.168.0.10 enroll

Start Prism.  With HTTPS it first gets `key.pem` from Lente::

    ./prism.sh --restart=always start

`prism.sh` remembers its options, so ``--server`` is not needed again after `enroll`.  See
:ref:`Saved Options <saved-options>`.

On a Mac, install Docker Desktop first, see :ref:`_deployment:Prism on macOS`.


If Something Is Wrong
*********************

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Check
   * - Lente does not show `dB Connected`
     - Postgres is running (`docker ps`), and `pw` in `settings.json` is the password it was first
       started with.
   * - Lente doesn't start, `docker logs lente` shows `can't start new thread`
     - Docker is too old, see :ref:`System Requirements <_deployment:System Requirements>`.
   * - The page of a new Prism doesn't open
     - `docker logs prism` shows `new station setup failed` and the reason.  Lente can't be reached, the station is not
       enrolled, or `site_key` is not the same as on Lente.
   * - `prism.sh` shows `The image was not downloaded`
     - The line before it has the reason.  If the offer of Lente is refused, `site_key` is not the
       same as on Lente.  If Lente has no image, it needs internet access, or for a
       downstream Lente, to be enrolled with its upstream Lente.
   * - The code is refused
     - It works once, for one hour, and only for the exact name that Prism shows.  Make a new code.
   * - Nobody can log in to a new Prism
     - The accounts need the role `Sync Users` and `Active`.  The `Accounts` column of the Station Manager shows why
       a station doesn't have them yet.
   * - `Settings` shows `Waiting for Prism`, `Restart needed` or `Can't be used`
     - See :ref:`prism_settings:Use a Change`.
   * - `Site Key` shows `Mismatch`
     - Copy the `site_key` from Lente to the station's `settings.json`, and start Prism again.
   * - Results don't arrive in Lente
     - The top of the Prism page shows if Lente is connected, and how many results are waiting
       (`Staged`).  They are sent when Lente is back.  If the `System Log` shows `not licensed`, check the
       license.
   * - `install.sh` stops
     - It says why.  Correct it, and run the same command again, it continues.  If Docker can't be
       downloaded, see :ref:`A Prism without internet access <install-offline-prism>`.
   * - `docker` says permission denied
     - The account is not in the `docker` group yet.  Log out and in again after `usermod`.

For help contact info@sistemi.ca.
