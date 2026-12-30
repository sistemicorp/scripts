Try It
######

Run Prism and Lente on one computer, test a pretend product, and see your results on the
dashboard.  No test hardware or license is needed.

This is a real installation, made with the same script as in the :doc:`Installation Guide <install_guide>`.
If you like it you can go on with it in production, only the license and your own scripts are missing.

Before You Start
****************

You need a PC with

* Ubuntu 24.04, and internet access
* an Ubuntu account that can use `sudo`
* Google Chrome
* curl: ``sudo apt install curl``

The script installs all the rest, for example Docker and the database.  It can also change the name of the
computer.  It shows each command that it runs with `sudo`.


1. Install Lente
****************

::

    curl -fO https://raw.githubusercontent.com/sistemicorp/scripts/master/public/install.sh
    bash install.sh --lente

Press Enter at each question to take its default, for these too,

* **Name of this computer**: Lente knows the computer by this name, so change it now if you want another one.
  This page uses `station1`
* **SSH address of your scripts repo**: press Enter, it then uses Sistemi's example scripts.  You can
  :ref:`change to your own repo <change-scripts-repo>` later

Only the admin account has no default.  Enter your own email, and a password of at least 12 characters.

At the end it shows the address of Lente, https://127.0.0.1:6595.  Open it in Chrome.  Lente made its own
certificate, so Chrome shows a warning the first time.  Press `Advanced`, and then `Proceed`.

Press `Login`, and use the email and password of your admin account.  The top of the page shows
`dB Connected`.

`Home` has a `Setup` panel with what is left to do.  Lente checks each step itself.  The next two parts of this
page are its first two steps.


2. Connect Prism to Lente
*************************

Lente only accepts stations that you enrol.  In Lente,

#. open `Station Manager`, and press `New Code` under `Station Credentials`
#. select the type `Prism`, enter the name of this computer, for example `station1`, and press `Create`
#. copy the code

.. image:: static/Screenshot_try_code.png
   :alt: Enrolment code in the Lente Station Manager

Don't use the command that is shown with it, that one is for another computer.  Install Prism with::

    bash install.sh https://127.0.0.1

It asks for,

* the `site_key`, a secret that all your computers share.  `install.sh` made it for Lente, see it with::

      grep site_key ~/git/scripts/public/settings.json

  Copy what is between the quotes of the value, it is not shown when you paste it
* the code from Lente

Then send Prism your account.  In the `Station Manager` select the station `station1 Prism`, and press
`Sync Users`.  It takes up to 20 seconds.  Until then nobody can log in to Prism.


3. Run a Test
*************

On its first start Prism gets the test scripts and its settings from Lente, which takes a few seconds.

Open https://127.0.0.1:6590, Chrome can show the same warning again.  Log in with the same email and
password.  The top of the page shows `Lente: connected`.

#. Open `Test Configuration` in the left menu
#. Select the group `example`, and the script `prod_0.scr`
#. Press `Validate`, then `Start Testing`.  The `Test Portal` opens in a new tab

.. image:: static/Screenshot_try_config.png
   :alt: Test Configuration with prod_0.scr validated

Press `START ALL`.  The test asks you to press a button, any one, and then to enter some text, any
text.  It passes after about 15 seconds.

Run it again, and this time don't press the button.  The test fails after 10 seconds, and shows
which test item failed.

.. image:: static/Screenshot_try_results.png
   :alt: Test Portal after a pass, and after a fail


4. See the Results in Lente
***************************

Go back to Lente.  `Home` shows your pass and fail counts, the yield, and your Prism in the list of
stations.

.. image:: static/Screenshot_try_lente_home.png
   :alt: Lente Home with the Setup panel and the results of the tests

* `Result Analytics`, `Failure Pareto` shows which test item failed, and how often
* `Result Search` lists each result.  Select one to see every measurement

.. image:: static/Screenshot_try_pareto.png
   :alt: Failure Pareto with the failed test item

Without a license a Prism sends a limited number of results to Lente, which is enough to try it.  The
`Health` column and the `System Log` show that there is no license.  Results that are not sent stay on the
Prism.


Stop
****

If `docker` says permission denied, log out of Ubuntu and in again first.

::

    cd ~/prism/public
    ./prism.sh stop
    cd ~/git/scripts/public
    ./lente.sh stop
    docker stop lente_postgres

`Error response from daemon: No such container` at the end of a stop is normal.

To continue later, start the database with ``docker start lente_postgres``, then Lente with ``./lente.sh start`` and
Prism with ``./prism.sh start``, each in its own folder.  The station stays enrolled, and the results are kept.


Use It for Production
*********************

The accounts, stations, results and settings stay.

#. Do the open steps of the :ref:`Setup panel <setup-panel>`: your own scripts repo, your license and an
   account for the stations
#. Do what the panel can't check, see the :doc:`Installation Guide <install_guide>`: a fixed IP address, the
   `site_key` in your password manager, and a backup

One computer is enough for one test station, see
:ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.

Until you use your own repo, `git pull` in the `Station Manager` gets Sistemi's changes.  They can need a newer
Prism or Lente image, so update these too, see :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`.


.. _remove-trial:

Remove It
*********

This deletes Prism and Lente with all results, accounts and settings.  It can't be undone.  If you wrote scripts
in `~/git/scripts`, copy them first.

::

    sudo systemctl disable --now lente-git-pull-watcher
    sudo rm /etc/systemd/system/lente-git-pull-watcher.service
    sudo systemctl daemon-reload
    docker rm -f prism lente lente_postgres
    docker rmi sistemicorp/prismng sistemicorp/lente postgres:16
    sudo rm -r ~/prism ~/git/scripts ~/lente_postgres_data

Docker, the installed packages and the name of the computer stay.  If you added a deploy key to your repo,
delete it there.


Next
****

* Write a test yourself, see :doc:`Your First Test <first_test>`
* Plan your system, see :doc:`System <_system>` and :doc:`Production Planning <_prodplan>`
* Talk to us, info@sistemi.ca
