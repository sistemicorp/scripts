Installation Guide
##################

This guide installs one Lente and its Prism stations for production, from start to finish.  Follow
it in order.  The details of each step are in :doc:`Deployment <_deployment>`.

To only try Prism/Lente on one computer, see :doc:`Try It <try_it>`.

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
   * - `site_key`
     - One secret for all your computers.  Make it with
       ``python3 -c "import secrets; print(secrets.token_urlsafe(24))"``
   * - Database password
     - Make it the same way.  Don't use the `site_key`.
   * - Your scripts repo
     - Lente runs from your own private copy of the `scripts` repo, see
       :ref:`Your Own Git Repo <_development:Your Own Git Repo>`.
   * - License
     - Without a license file, a Prism sends only a limited number of results to Lente.  Ask
       info@sistemi.ca for one.

Keep the `site_key` and the passwords in your password manager.  Don't commit them to Git.


2. Prepare Each Computer
************************

Do this on the Lente computer and on each Prism computer.

#. Check the :ref:`System Requirements <_deployment:System Requirements>`, and install Ubuntu 24.04.
#. Make two Ubuntu accounts: one for the operator, and an admin account that has the Prism/Lente
   files.  See :ref:`Ubuntu File System and Users <deployment-ubuntu-filesystem>`.
#. Set the computer's name::

       sudo hostnamectl set-hostname line1-eol-01

#. From the admin account install the tools and Docker, and let this account use Docker::

       sudo apt install curl git
       curl -fsSL https://get.docker.com -o get-docker.sh
       sudo sh get-docker.sh
       sudo usermod -aG docker ${USER}

#. Install Google Chrome.
#. Restart the computer.

Give the Lente computer its fixed IP address, and connect all computers to a wired network.


3. Install Lente
****************

On the Lente computer, from the admin account.

**Database.**  Start Postgres, with your database password in place of `<db password>`::

    mkdir -p ~/lente_postgres_data
    docker run --name lente_postgres --restart=always -p 127.0.0.1:5432:5432 \
        -v ~/lente_postgres_data/datadir:/var/lib/postgresql/data \
        -e POSTGRES_PASSWORD='<db password>' -d postgres:16

Only this computer can reach the database.  The password is set the first time Postgres starts,
changing it in this command later has no effect.

**Settings.**  Clone your scripts repo to `~/git/scripts`, and edit `public/settings.json`,

* `site_key`: your key
* `postgres`, `pw`: your database password
* leave ``"demo": true`` for now, it is needed to make the first account

This file now has secrets.  Don't commit it.  See
:doc:`settings.json <settings_json>` for all the settings.

**License.**  Save your license file as `public/sistemi.lic`.  Lente sends it to the stations.

**Start Lente**::

    cd ~/git/scripts/public
    ./lente.sh --restart=always start

Open http://127.0.0.1:6595 and log in as `admin@here.com`, password `password`.  The top of the page
shows `dB Connected`.


4. Make Your Accounts
*********************

In `Admin`, `Account Management`,

#. press `New Account` and make an account for yourself, with `Active`, `ADMIN` and `SERVERSYNC`.
   A password needs at least 12 characters
#. make an account for each operator, with `Active`, `OPERATOR` and `SERVERSYNC`

`SERVERSYNC` lets Lente send the account to the stations.  See :doc:`Lente Accounts <lente_accounts>`
for the other roles.

Then turn off the demo accounts,

#. log out, and log in with your own account
#. delete all the `@here.com` accounts
#. in `public/settings.json` set ``"demo": false``
#. start Lente again with ``./lente.sh start``, it remembers ``--restart=always``

Check that you can still log in, and that `admin@here.com` can't.


5. Install a Prism
******************

Do one Prism completely, steps 5 and 6, before you start on the next one.

On the Prism computer, from the admin account, get `prism.sh` from Lente::

    mkdir -p ~/prism/public
    cd ~/prism/public
    curl -O http://192.168.0.10:6595/prism.sh
    chmod +x prism.sh

In the same folder make `settings.json`, with your `site_key`.  The same file works for every Prism.

::

    {
      "demo": false,
      "site_key": "<your site_key>",
      "auto_sync_scripts": true,
      "send_logs_on_startup": true,
      "health_checks": {
        "disk_space": {
          "enable": true,
          "rules": [
            {"free": "5%",  "level": "Critical"},
            {"free": "10%", "level": "Error"},
            {"free": "20%", "level": "Warn"}
          ]
        }
      }
    }

Enrol the station with Lente::

    ./prism.sh --server=192.168.0.10 enroll

The first time it gets the Prism image from Lente, this Prism needs no internet access.  Right after
Lente is installed it waits until Lente has the image itself.

It shows the name of the station and waits for a code.  In the Lente `Station Manager`, under
`Station Credentials`, press `New Code`, enter that exact name, select the type `Prism`, and press
`Create`.  Enter the code on the Prism.  See :ref:`Station Enrolment <station-enrolment>`.

Start Prism.  It gets its scripts and license from Lente the first time::

    ./prism.sh --restart=always start

`prism.sh` remembers its options, so ``--server`` is not needed again after `enroll`.  See
:ref:`Saved Options <saved-options>`.

Send it the accounts.  In the Lente `Station Manager` select the station, and press `Sync Users`.
It takes up to 20 seconds.  Until then nobody can log in to this Prism.


6. Check the Station
********************

On the Prism, open http://127.0.0.1:6590 in Chrome and make a bookmark for the operator.

#. Log in with your own account.  The top of the page shows `Lente: connected`.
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

**The Lente files**, after a change to accounts, stations or settings, from the `public` folder:
`.env`, `stations.sqlite`, `users.sqlite`, `settings.json` and `sistemi.lic`.  `.env` can only be read
with `sudo`.  Without `stations.sqlite` every station must be enrolled again.  These files have
secrets, keep them private.

To restore, install the new computer with steps 2 and 3, with the same name and IP address.  Before
you start Lente, copy the files back to `public`, and load the results::

    docker exec lente_postgres createdb -U postgres resultbasekeysv1
    docker exec -i lente_postgres pg_restore -U postgres -d resultbasekeysv1 < results.dump

If you use the :ref:`station log purge <_database:Purge Old Station Logs>`, make its user first, see
:ref:`Restore a Backup <_database:Restore a Backup>`.

Try a restore on a spare computer before you need it.


8. Next
*******

Once the system works,

* turn on the security features you need, for example HTTPS and manifest checking, see
  :doc:`Security <_security>`
* let an admin update the scripts from the Station Manager, see :ref:`Lente Git Pull <lente-git-pull>`
* stay on a fixed version of Prism and Lente, see
  :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`
* send results to a central Lente, see :doc:`System <_system>` and
  :doc:`Lente in the Cloud <lente_cloud>`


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
     - Press `Sync Users` for it in the Station Manager.  The accounts need `SERVERSYNC` and `Active`.
   * - `Site Key` shows `Mismatch`
     - Copy the `site_key` from Lente to the station's `settings.json`, and start Prism again.
   * - Results don't arrive in Lente
     - The top of the Prism page shows if Lente is connected, and how many results are waiting
       (`Staged`).  They are sent when Lente is back.  If the `System Log` shows `not licensed`, check the
       license.
   * - `docker` says permission denied
     - The account is not in the `docker` group yet.  Log out and in again after `usermod`.

For help contact info@sistemi.ca.
