Lente Settings
##############

The settings of a Lente are set on its `Settings` page, in the `Admin` menu.  Only an Admin can open it.  Nobody has to
edit a file on the Lente computer.

This page is for the settings of Lente itself.  Those of its Prisms are in the `Station Manager`, see
:doc:`Prism Settings <prism_settings>`.


Use a Change
************

#. Change the values and press `Save`.  A value that can't be used is not saved, the reason is shown next to it.
#. The page shows `Restart needed`.  Lente still runs with the settings from before, nothing restarts by itself.
#. Press `Restart` when it suits you, and confirm it.  Log in again after about a minute.

Prisms go on testing while Lente restarts, and send their results when it is back.

.. image:: static/Screenshot_lente_settings.png
   :alt: The Settings page of Lente

* Each setting shows if it is the `Default`, or `Changed`.  The arrow next to it goes back to the default.
* A new Lente runs with the defaults, they are good for most sites.
* `Changes`, at the end of the page, lists who changed what and when, with the old and the new value.
* Each Lente has its own page.  A Lente below another one does not get these settings from the Lente above.

A Lente that was started with ``--restart=no`` does not come back after a `Restart`.  The page warns before it, somebody
then has to start it on the computer with ``./lente.sh start``.  Production computers use ``--restart=always``.


All Settings
************

The last column is the name that the `Command to Reset Settings`_ uses.


Scripts
=======

.. list-table::
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - Name
   * - Get new scripts from the Lente above
     - on
     - Only shown on a Lente below another one.  The Lente above installs new scripts on this Lente, when nobody is
       logged in.  It is not about the stations below, each Prism has `Install new scripts automatically` in its own
       :doc:`settings <prism_settings>`
     - ``auto_sync_scripts``
   * - Pull new scripts from the repo automatically
     - off
     - Only on the root Lente, see :ref:`Automatic Git Pull <auto-git-pull>`
     - ``auto_git_pull``
   * - Check that scripts were not changed
     - off
     - Needs a license, see :ref:`_security:Manifest Checking`
     - ``manifest_check``
   * - Largest scripts package, MB
     - 100
     - The size before compression.  Lente does not send a larger one to the stations.  Leave out files with
       `public/prism/scripts_zip.exclude`, see :ref:`_security:Script Sync Exclusions`
     - ``scripts_zip_max_mb``
   * - Check for new versions of Prism and Lente
     - on
     - Only on the root Lente.  It asks Docker Hub once a day, and the `Station Manager` shows which computers are
       outdated.  Nothing is installed, and nothing about your site is sent.  Without internet access it shows
       `not checked`.  If it is off, Docker Hub is only used when a Prism asks for its image, or for `Add latest` on
       the :ref:`Image Update page <image-update>`
     - ``update_check``


Results
=======

.. list-table::
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - Name
   * - Keep a copy of the results
     - on
     - In `public/result`, also of the results that are sent to a Lente above.  They are in the results database too
     - ``keep_results_copy``
   * - Keep encrypted results encrypted in the copy
     - off
     - Results that Prism did not encrypt are not encrypted here
     - ``results_bkup_encrypted``
   * - Largest upload of a station, MB
     - 20
     - A station sends up to 10 results at a time.  A larger upload is refused, and its results wait on the station
     - ``upload_max_mb``
   * - Save the log files at each start
     - on
     - See :ref:`settings_json:Logs Sent at Startup`
     - ``send_logs_on_startup``


Health Checks
=============

The limits of each check, and if it is on.  See :ref:`Health Checks <health-checks>` for what the checks mean and what
to do.

.. list-table::
   :header-rows: 1
   :widths: 27 35 38

   * - Setting
     - Default
     - Name
   * - Free disk space
     - on, `Critical` 5%, `Error` 10%, `Warn` 20%
     - ``health_checks.disk_space``
   * - License
     - on
     - ``health_checks.license``
   * - Results in quarantine
     - on
     - ``health_checks.quarantine``
   * - Results database
     - on, 5 minutes
     - ``health_checks.database``
   * - Shows if scripts are installed automatically
     - on, only shown on a Lente below another one
     - ``health_checks.auto_sync_scripts``

`Critical` free disk space makes Lente refuse results, they wait on the stations.  `Error` and `Warn` only show a
notice.  A limit is a number with `%`, `MB` or `GB`, and an empty one is no limit.


.. _product-alerts:

Product Alerts
==============

Lente can watch the results and alert you,

* when the yield of a product is low
* when units fail the same test one after the other, on the same station and channel.  Often that is not the
  product, but a worn probe or a loose cable of the fixture

The alerts are off until you turn them `On`.  The name of all fields together is ``product_alerts``.

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Field
     - Default
     - What it does
   * - `Lowest yield, %`
     - 90
     - The lowest yield that is OK.  Empty is no alert
   * - `Repeated failures`
     - 3
     - How many units have to fail the same test one after the other, 2 or more.  Empty is no alert
   * - `Products with other limits`
     - none
     - Press `Add a product`, and enter the product name as it is in the results.  An empty limit is the one of all
       products.  Turn `On` off for a product that needs no alerts, for example a prototype

An alert is in the System Log.  With `Email`_ set up it is also emailed to the users with the
`ADMIN` or `EMAIL` role.  At most one of these emails is sent every 10 minutes, the alerts in between are
sent as one email.  The summary email lists the alerts that are still active.

An alert does not change the health of a station.

In a chain of Lentes, turn the alerts on in one of them.  Otherwise you get an email from each.


Low Yield
---------

The yield is that of the last 50 units of a product in the last 24 hours.  There is no alert before 20 units
are tested.

A unit counts once, with its first result.  So a problem shows up even if every unit passes when it is tested
again.  Units are told apart by `key0`, without it each result counts as a unit.

You get one email when the yield falls below the limit, with the 3 tests that failed most.  You get another one
when the yield is OK again: halfway between the limit and 100%, that is 95% for a limit of 90%.


Test Keeps Failing
------------------

You get one email with the test, the station and the channel.  Testing the same bad unit again does not count
as another unit, and a test that was skipped does not count.

The alert ends when the test passes on that channel, there is no email for that.

The email has the name of the station when Prism is up to date.  An older Prism is shown with an ID.


.. _email-notifications:

Email
=====

Lente can email a summary of the test results and the health of the stations.  Every active user with the
`ADMIN` or `EMAIL` role gets it, see :doc:`Accounts <lente_accounts>`.

An email is sent,

* each time Lente starts, after 2 minutes
* once a day, when there are new results, someone logged in, or a computer is not healthy
* when the health of a computer becomes `Warn`, `Error` or `Critical`, gets worse, or recovers
* when the disk usage of a computer changed by more than 5 points since the last email
* when the CPU or memory usage of Lente is 80% or more for 5 minutes

Changes are collected for 5 minutes and sent as one email.  A station that is switched off does not cause
an email, it is listed as `not reported`.

Every email has,

* the :ref:`product alerts <product-alerts>` that are active, if there are any
* the results of the last 24 hours, by location, lot and product, with the yield
* the 5 tests that failed most in the last 24 hours
* the health, disk usage and versions of each computer, and the reason if it is not healthy
* the CPU and memory usage and the free memory of the Lente that sends the email.  Both should be low,
  a value of 80% or more is shown as `High`

The email of an Admin also lists the logins of the last 24 hours: the failed ones per account, and the
addresses they came from.  An address that was not used for the account in the last 90 days is marked `new`.


Alerts
------

Lente emails the Admins right away,

* when an Admin logs in from a browser that was not used for the account before
* when there are too many failed logins
* when someone has the password of an Admin, but not the :ref:`login code <login-code>`
* when an Admin account is added, removed or changed

If you don't know of what the alert says, change the password of that account, and check the accounts in
`Account Management`.  At most one of these emails is sent every 10 minutes.


Turn It On
----------

#. On the `Settings` page, under `Email`, turn it `On`, and enter your mail server and the password of its login.
#. Press `Send me a test email`.  It uses the values on the page, also before they are saved, and shows the error if
   the email can't be sent.
#. When it arrived, press `Save`, then `Restart`.

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Field
     - Default
     - What it does
   * - `On`
     - off
     - Off keeps the other values
   * - `Mail server`
     - none, required
     - Its name or address, for example `smtp.example.com`
   * - `Connection`
     - `STARTTLS`
     - `STARTTLS`, `TLS` or `Not encrypted`.  The certificate of the mail server is always checked.
       `Not encrypted` can't be used with a login
   * - `Port`
     - by `Connection`
     - 587 for `STARTTLS`, 465 for `TLS`, 25 for `Not encrypted`
   * - `Login name`
     - no login
     - Leave it empty for a mail server on your network that needs no login
   * - `Sender address`
     - none, required
     - Most mail servers only accept the address of the login
   * - `Daily email, UTC`
     - 12:00
     - The time of the daily email, in UTC
   * - `Disk change, %`
     - 5
     - How much the disk usage has to change, in points, 60% to 66% is 6
   * - `Password of the mail server`
     - none
     - It is saved as ``SMTP_PASSWORD`` in `public/.env`, and never shown

The name of all fields together is ``email``.  While the login code of the Admins is on, a change of the email settings
is only saved after you typed a code that was sent with the new values.

Common mail servers,

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Mail server
     - Settings
   * - Your company's relay
     - Ask your IT.  Often port 25, `Not encrypted`, and no login name
   * - A mailbox at a provider
     - Usually port 587 with `STARTTLS`, or 465 with `TLS`.  The provider must allow SMTP login
       with a password, many need an `app password`.  A provider that only allows OAuth can't be used
   * - A sending service
     - The mail server, login name and password that the service gives you for SMTP.  The sender address must
       be verified with the service

If an email can't be sent, Lente shows a notice and tries again, at least once an hour.  A Lente that is down
can't send an email, use an outside monitor of its ``/health`` page for that.


Accounts
========

.. list-table::
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - Name
   * - Admins need a code by email to log in
     - off
     - See :ref:`Login Code <login-code>`.  It needs `Email`_, and it is only turned on after you typed a code that
       Lente sent to you
     - ``admin_login_code``
   * - Seconds without activity before logout
     - 600
     - 0 is never
     - ``session_inactive_timeout_s``
   * - Hours before a user must log in again
     - 168, a week
     - Even when active
     - ``browser_credentials_timeout_h``


Limits
======

.. list-table::
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - Name
   * - Stations of the Lentes below, most that are listed
     - 50
     - When it is reached, new stations of a Lente below are not listed until you remove offline stations in the
       `Station Manager`.  Stations that are enrolled with this Lente always are
     - ``max_stations``


Set at the Installation
***********************

`Set at the installation`, at the end of the page, shows what can't be changed there.  It never shows passwords or the
`site_key`.

These settings are in the :doc:`settings.json <settings_json>` of the Lente computer, as Lente needs them to start, or
as they belong to the computer: `site_key`, HTTPS, the results database, the Lente above, the network interface and
OPC-UA.  `install.sh` writes them.

The settings of this page have no effect in `settings.json`.  If some are there, Lente shows a notice with their names.
Set them on the page, and remove them from the file.


Command to Reset Settings
*************************

If no Admin can log in to change a setting, for example as the login code does not arrive, put it back to its default
from a terminal on the Lente computer, in the Ubuntu account that has the Lente files::

    cd ~/git/scripts/public
    docker run --rm -it --entrypoint python -v $(pwd):/app/public sistemicorp/lente \
        -m web_app.common.reset_settings admin_login_code
    docker restart lente

A Lente :ref:`behind the proxy <lente-proxy>` has a shorter command::

    cd ~/git/scripts/public/proxy
    ./proxy.sh settings admin_login_code
    ./proxy.sh stop
    ./proxy.sh start

* Use the names of the tables above.  Several names can be given, and ``--all`` resets all settings
* Without a name it lists the settings that were changed, and changes nothing
* ``email`` also turns off the login code, which needs it
* If Lente is held at a version, use that image, for example `sistemicorp/lente:v<version>`

A value that can't be used, for example after you went back to an older version, does not stop Lente.  It starts with
the default of that setting, and shows a notice.


Backup
******

The settings are in `stations.sqlite`, and the password of the mail server is in `.env`.  Both are in the
:ref:`backup of Lente <install_guide:7. Back Up Lente>`.
