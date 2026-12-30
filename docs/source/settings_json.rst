settings.json
#############

`public/settings.json` has the settings of one Lente, and the few of a Prism that can't come from Lente.  To set up a
new computer, follow the :doc:`Installation Guide <install_guide>`.

**The settings of a Prism are set in Lente**, see :doc:`Prism Settings <prism_settings>`.  Its `settings.json` only has
the `site_key` and what belongs to that computer.  A Prism without Lente has all its settings in this file.

* Each computer has its own file.  Lente does not send it to the stations, and it is not in the scripts repo
* `install.sh` makes it on a Lente and on a Prism with a Lente, ``./prism.sh admin`` on a Prism without one, and
  ``./proxy.sh setup`` on a Lente behind the proxy.  To make it by hand, use one of the `Starter Files`_
* Prism and Lente read it when they start.  After a change, start them again
* `//` comments are allowed
* The file holds passwords.  Don't commit it to your repo, `.gitignore` leaves it out

.. warning::

   A misspelled setting is ignored without a message, and its default is used.  If the file can't be
   parsed, for example because of a missing comma, Prism and Lente don't start, see `Problems`_.


Starter Files
*************

In a clone of the scripts repo these files are in `docs/source/static`.  Replace the values between ``<`` and
``>``, and let only your account read the file, with ``chmod 600 settings.json``.

A Prism station needs only this, and ``"use_https": true`` if its Lente uses HTTPS.  The address of its Lente is not in
the file, it is the ``--server`` option of `prism.sh`.

.. literalinclude:: static/settings_prism.json
   :language: javascript

A Lente needs its database too,

.. literalinclude:: static/settings_lente.json
   :language: javascript

`site_key` is the same on every computer.  Make one with,

::

    python3 -c "import secrets; print(secrets.token_urlsafe(24))"

In the tables below, `Default` is what is used when the setting is not in the file.

The settings that are marked with `*` are set in Lente for a Prism that has one.  Then they have no effect in the
`settings.json` of that Prism, see :ref:`prism_settings:The Saved File`.


Prism and Lente
***************

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``site_key``
     - none, required
     - Encrypts the scripts package, the manifest, travellers and results.  At least 16 characters, and the
       same on every computer.  See `Check the Site Key`_ and `Change the Site Key`_
   * - ``use_https``
     - ``false``
     - Serve over HTTPS.  Needs `cert.pem` and `key.pem` in `public`, a Prism gets `key.pem` from Lente.  The
       same value on Lente and all its stations, see :ref:`HTTPS <https>`
   * - ``auto_sync_scripts`` `*`
     - ``false``
     - On a Lente: it takes new scripts from the Lente above it, and installs them on all stations below it.  On a
       Prism: its Lente installs new scripts on it, also if this is off on Lente
   * - ``manifest_check`` `*`
     - ``false``
     - Check that the files in `public/prism` were not changed.  Needs a license, see :doc:`Security <_security>`
   * - ``health_checks`` `*`
     - all are on
     - The checks of the computer, see `Disk Space Rules`_ and `Other Health Checks`_
   * - ``product_alerts``
     - no alerts
     - On a Lente: alerts for a low yield and for a test that keeps failing, see `Product Alerts`_
   * - ``result_bkup_dir`` `*`
     - a folder in `public/result`
     - Where a copy of each sent result is kept.  ``null`` keeps no copy
   * - ``send_logs_on_startup`` `*`
     - ``false``
     - Send the log files to Lente at each start, see `Logs Sent at Startup`_
   * - ``session_inactive_timeout_s`` `*`
     - ``600``
     - Seconds without activity before a user is logged out.  ``0`` turns it off, but a user who stays logged
       in blocks `Sync Users` and `Sync Script` to that station.  On a Prism, a running test counts as activity
   * - ``browser_credentials_timeout_h`` `*`
     - ``168`` (a week)
     - Hours before a user must log in again, even when active
   * - ``net_iface``
     - ``"default"``
     - The network interface to take the computer's IP address from, for example ``"tun0"`` for a VPN
   * - ``opcua_server``
     - off
     - OPC-UA server for a factory system, see :doc:`MES Integration <_mes_integration>`


Prism Only
**********

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``max_runners`` `*`
     - ``8``
     - How many test scripts can be loaded at the same time, each in its own Test Portal.  Each script needs its
       own hardware, see :doc:`Drivers <prism_drivers>`
   * - ``load_traveller``, ``load_user`` `*`
     - none
     - Load this traveller when this user logs in, see
       :ref:`Auto Load Traveller <prism_travellers:Auto Load Traveller>`.  Both are needed
   * - ``result_encrypt`` `*`
     - ``false``
     - Encrypt the results with the `site_key`.  Needs a license
   * - ``local_access_only`` `*`
     - ``false``
     - Only this computer can open the Prism pages and use the REST API, other computers can't connect to port
       6590.  Leave it off if a browser or a program on another computer uses Prism.  Lente and OPC-UA are not
       affected.  Prism must be restarted
   * - ``rest_api_token``
     - none, the API is off
     - Turns on the REST API, see :ref:`prism_drivers:rest`.  At least 16 characters.  Set it only on stations
       that need it.  Make one in the same way as the `site_key`, and don't use one of your other passwords
   * - ``result_stats_time_bucket`` `*`
     - ``600``
     - Seconds per bar in the throughput chart of the Test Portal
   * - ``result_stats_max_buckets`` `*`
     - ``20``
     - Number of bars in that chart

`result_server_url` has no effect on a Prism, the ``--server`` option of `prism.sh` sets it.


Lente Only
**********

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``postgres``
     - none, required unless ``mssql`` is set
     - The Postgres database: `user`, `pw` and `ip`, as in the starter file.  `user` and `pw` must
       be those of the database, changing them here does not change them there.  `ip` can have a port, for example
       ``"10.0.0.5:5433"``.  In `user` and `pw`, write a ``%`` that is followed by two digits or letters
       a-f as ``%25``.  The name `resultbasekeysv1` can't be changed
   * - ``mssql``
     - none
     - Microsoft SQL Server, instead of ``postgres``.  Lente does not connect when both are set.  It has the same
       values, and an optional ``ca_file``, see :ref:`Microsoft SQL Server <_database:Microsoft SQL Server>`
   * - ``result_server_url``
     - ``null``
     - The Lente above this one, for example ``"http://10.0.0.20:6595"``, or ``null`` when there is none.
       With a Lente above, enrol with it in the `Station Manager`, see :doc:`System <_system>`
   * - ``root_authority``
     - ``false``
     - ``true`` on the top Lente, where your scripts repo is.  It makes the manifest and has the
       `git pull` button, see :ref:`Lente Git Pull <lente-git-pull>`
   * - ``auto_git_pull``
     - ``false``
     - The root Lente (``root_authority``) pulls new scripts from GitHub by itself.  Needs
       `git_pull_watcher.sh`, which `install.sh` installs, see :ref:`Automatic Git Pull <auto-git-pull>`
   * - ``update_check``
     - ``true``
     - The root Lente (``root_authority``) checks Docker Hub for new Prism and Lente versions once a day, and the
       `Station Manager` shows which computers are outdated.  Nothing is installed, and nothing about your site is
       sent.  Without internet access it shows `not checked`.  ``false`` turns it off, Docker Hub is then only
       used when a Prism asks for its image, or for `Add latest` on the :ref:`Image Update page <image-update>`
   * - ``results_bkup_encrypted``
     - ``false``
     - Keep the copies of encrypted results encrypted.  Results that Prism did not encrypt are not encrypted here
   * - ``scripts_zip_max_mb``
     - ``100``
     - Largest scripts package, in MB before compression, that is sent to stations.  Leave out files with
       `public/prism/scripts_zip.exclude`
   * - ``upload_max_mb``
     - ``20``
     - Largest upload of results from a station, in MB.  A station sends up to 10 results at a time.  A larger
       upload is refused and stays on the station
   * - ``max_stations``
     - ``50``
     - Most stations on record that are only known from a Lente below this one.  When it is reached, new ones are
       not listed until you remove offline stations in the `Station Manager`
   * - ``email``
     - off
     - Email a summary of the results and the health of the stations, see `Email Notifications`_
   * - ``admin_login_code``
     - ``false``
     - Lente emails an Admin a code at login, see :ref:`Login Code <login-code>`.  Set up ``email`` first and send
       each Admin a test email, without email no Admin can log in


Disk Space Rules
****************

For a Prism with a Lente, set the limits in Lente, see :doc:`Prism Settings <prism_settings>`.

These are the rules if there are none in the file, they warn twice before testing stops,

::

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

* The rules are checked in order, and the first one that fails is used.  So put the most severe first and give the
  others larger values
* `free` is a number with `MB`, `GB` or `%`
* `Warn` and `Error` only show a notice.  `Critical` also stops new tests on a Prism, and a Lente
  refuses results until there is space.  Upper and lower case are the same
* ``"disk_space": {"enable": false}`` turns the check off

See :ref:`Health Checks <health-checks>` for when the checks run.


Other Health Checks
*******************

These checks are on without any settings.  Add a check to ``health_checks``, next to ``disk_space``, to change
its limits or to turn it off.  For a Prism with a Lente, do this in Lente,

::

    "health_checks": {
      "result_backlog": {"warn_hours": 4, "error_hours": 48},
      "cpu_temperature": {"enable": false}
    }

.. list-table::
   :header-rows: 1
   :widths: 20 20 60

   * - Check
     - Runs on
     - Settings, with their defaults
   * - ``license``
     - Prism, Lente
     -
   * - ``quarantine``
     - Prism, Lente
     -
   * - ``result_backlog``
     - Prism
     - ``warn_hours`` 1, ``error_hours`` 24
   * - ``clock``
     - Prism
     - ``warn_seconds`` 60, ``error_seconds`` 600
   * - ``memory``
     - Prism
     - ``percent`` 90, ``minutes`` 5
   * - ``cpu_temperature``
     - Prism
     - ``celsius`` 90 (80 on a Raspberry Pi and other Arm computers), ``minutes`` 5
   * - ``database``
     - Lente
     - ``minutes`` 5
   * - ``auto_sync_scripts``
     - Prism, Lente
     -

All of them also have ``enable``.  See :ref:`Health Checks <health-checks>` for what they mean and what to do.


.. _email-notifications:

Email Notifications
*******************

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
======

Lente emails the Admins right away,

* when an Admin logs in from a browser that was not used for the account before
* when there are too many failed logins
* when someone has the password of an Admin, but not the :ref:`login code <login-code>`
* when an Admin account is added, removed or changed

If you don't know of what the alert says, change the password of that account, and check the accounts in
`Account Management`.  At most one of these emails is sent every 10 minutes.


Email Settings
==============

Add this to the `settings.json` of Lente,

::

    "email": {
      "host": "smtp.example.com",
      "port": 587,
      "security": "starttls",
      "user": "lente@example.com",
      "from": "lente@example.com"
    }

and the password to `public/.env`, in single quotes,

::

    SMTP_PASSWORD='the password'

Start Lente again, then press `Send me a test email` in `Account Management`.  It shows the error if the email
can't be sent.

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``enable``
     - ``true``
     - ``false`` turns email off and keeps the settings
   * - ``host``
     - none, required
     - The mail server
   * - ``port``
     - by ``security``
     - ``587`` for ``starttls``, ``465`` for ``tls``, ``25`` for ``none``
   * - ``security``
     - ``"starttls"``
     - ``"starttls"``, ``"tls"`` or ``"none"``.  The certificate of the mail server is always checked.
       ``none`` is not encrypted, so it can't be used with a login
   * - ``user``
     - no login
     - The login name.  Leave it out for a mail server on your network that needs no login
   * - ``from``
     - none, required
     - The sender address.  Most mail servers only accept the address of the login
   * - ``daily_time_utc``
     - ``"12:00"``
     - The time of the daily email, in UTC
   * - ``disk_change_percent``
     - ``5``
     - How much the disk usage has to change, in points, 60% to 66% is 6

Common mail servers,

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Mail server
     - Settings
   * - Your company's relay
     - Ask your IT.  Often port ``25`` with ``"security": "none"`` and no ``user``
   * - A mailbox at a provider
     - Usually port ``587`` with ``starttls``, or ``465`` with ``tls``.  The provider must allow SMTP login
       with a password, many need an `app password`.  A provider that only allows OAuth can't be used
   * - A sending service
     - The host, user and password that the service gives you for SMTP.  The ``from`` address must be
       verified with the service

If an email can't be sent, Lente shows a notice and tries again, at least once an hour.  A Lente that is down
can't send an email, use an outside monitor of its ``/health`` page for that.


.. _product-alerts:

Product Alerts
**************

Lente can watch the results and alert you,

* when the yield of a product is low
* when units fail the same test one after the other, on the same station and channel.  Often that is not the
  product, but a worn probe or a loose cable of the fixture

The alerts are off until you add this to the `settings.json` of Lente, and start Lente again,

::

    "product_alerts": {
      "min_yield": 90,
      "repeated_failures": 3,
      "products": {
        "widget_1": {"min_yield": 97},
        "prototype": {"enable": false}
      }
    }

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``min_yield``
     - no alert
     - The lowest yield that is OK, in %
   * - ``repeated_failures``
     - no alert
     - How many units have to fail the same test one after the other, 2 or more
   * - ``products``
     - none
     - Other limits for a product, by the product name in the results.  A limit that you leave out is the one
       of all products
   * - ``enable``
     - ``true``
     - ``false`` turns the alerts off, of all products or of one product

If a setting is not valid the alerts are off, and the System Log shows which setting it is.

An alert is in the System Log.  With `Email Notifications`_ set up it is also emailed to the users with the
`ADMIN` or `EMAIL` role.  At most one of these emails is sent every 10 minutes, the alerts in between are
sent as one email.  The summary email lists the alerts that are still active.

An alert does not change the health of a station.

In a chain of Lentes, add the setting to one of them.  Otherwise you get an email from each.


Low Yield
=========

The yield is that of the last 50 units of a product in the last 24 hours.  There is no alert before 20 units
are tested.

A unit counts once, with its first result.  So a problem shows up even if every unit passes when it is tested
again.  Units are told apart by `key0`, without it each result counts as a unit.

You get one email when the yield falls below the limit, with the 3 tests that failed most.  You get another one
when the yield is OK again: halfway between the limit and 100%, that is 95% for a limit of 90%.


Test Keeps Failing
==================

You get one email with the test, the station and the channel.  Testing the same bad unit again does not count
as another unit, and a test that was skipped does not count.

The alert ends when the test passes on that channel, there is no email for that.

The email has the name of the station when Prism is up to date.  An older Prism is shown with an ID.


Check the Site Key
******************

Prism and Lente log a `site_key fingerprint` when they start.  It is the same on every computer when the keys
match, and it does not reveal the key.

A station with a different key shows a `site_key does not match Lente` notice, and the `Site Key` column of
the `Station Manager` shows `Mismatch` or `Not set` in red.


Change the Site Key
*******************

Make a new key with::

    python3 -c 'import secrets; print(secrets.token_urlsafe(24))'

Every Lente and Prism needs the same key, so change all of them at the same time, without production.

#. If ``result_encrypt`` is on, let the stations send their staged results first, check that the `stage` folder in
   `public/result` of each station is empty.  Lente can't read them with another key.
#. Put the new key in `settings.json` of each Lente and Prism, and start them again.
#. Press `Sync Script` for each station in the `Station Manager`.
#. Make new traveller PDFs, the old ones can't be read any more.
#. Keep the old key in your password manager, encrypted results in the `bkup` folders need it.

The accounts, the results in the database and the enrolment of the stations are not changed.  A Prism keeps
running tests in the time between.


Logs Sent at Startup
********************

With ``send_logs_on_startup`` on, the log files are sent each time the computer starts, the same as
pressing `Send Logs` in the `Admin` menu.  This helps when you support a site from far away.

The logs arrive as a result.  Find them in Lente `Result Search` under the script name
`PRISMSENDLOG_startup` or `LENTESENDLOG_startup` (`..._ui` when sent from the menu).  The computer
name is in the `location` field.  The three newest log files are sent.  A file larger than 1 MB is
skipped, and a notice names it.

Old logs stay in the database, see :ref:`_database:Purge Old Station Logs` to delete them.


Problems
********

`docker logs prism` and `docker logs lente` show why a computer did not start.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Cause
   * - `prism.sh` or `lente.sh` shows `There is no settings.json`
     - It was not made yet, the message says how.  If this computer was in use before, put the file back from your
       backup.  A new one has another `site_key`, which the other computers don't have
   * - `unable to parse public/settings.json`
     - Not valid JSON, often a missing comma or quote
   * - Lente shows a system notice that `settings.json` has no database, or has two
     - Set one of ``postgres`` and ``mssql``, see `Lente Only`_
   * - `site_key is the demo placeholder`
     - `site_key` is still `demo-site-key-change-me`, from an old example.  It is public, so it is refused, see
       `Change the Site Key`_
   * - A change has no effect
     - Prism or Lente was not started again, or the name is misspelled.  On a Prism with a Lente, the setting is set
       in Lente, see :doc:`Prism Settings <prism_settings>`

The :doc:`Prism Assistant <_assistant>` can check a file for you, without showing its passwords.
