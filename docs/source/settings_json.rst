settings.json
#############

`public/settings.json` has what a Prism or Lente needs to start, and what belongs to that computer.  `install.sh` makes
it, and it is rarely changed.  To set up a new computer, follow the :doc:`Installation Guide <install_guide>`.

**The other settings are set in Lente**, those of a Lente on its `Settings` page, see
:doc:`Lente Settings <lente_settings>`, and those of a Prism in the `Station Manager`, see
:doc:`Prism Settings <prism_settings>`.  Only a Prism without Lente has all its settings in this file.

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
   * - ``rest_api_token``
     - none, the API is off
     - Turns on the REST API, see :ref:`prism_drivers:rest`.  At least 16 characters.  Set it only on stations
       that need it.  Make one in the same way as the `site_key`, and don't use one of your other passwords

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


Prism Without Lente
*******************

A :doc:`Prism without Lente <prism_without_lente>` has these settings in its file too.  With a Lente they are set in the
`Station Manager`, and have no effect here, see :ref:`prism_settings:The Saved File`.

.. list-table::
   :header-rows: 1
   :widths: 27 18 55

   * - Setting
     - Default
     - What it does
   * - ``max_runners``
     - ``8``
     - How many test scripts can be loaded at the same time, each in its own Test Portal.  Each script needs its
       own hardware, see :doc:`Drivers <prism_drivers>`
   * - ``load_traveller``, ``load_user``
     - none
     - Load this traveller when this user logs in, see
       :ref:`Auto Load Traveller <prism_travellers:Auto Load Traveller>`.  Both are needed
   * - ``result_encrypt``
     - ``false``
     - Encrypt the results with the `site_key`.  Needs a license
   * - ``local_access_only``
     - ``false``
     - Only this computer can open the Prism pages and use the REST API, other computers can't connect to port
       6590.  Leave it off if a browser or a program on another computer uses Prism.  Lente and OPC-UA are not
       affected.  Prism must be restarted
   * - ``result_stats_time_bucket``
     - ``600``
     - Seconds per bar in the throughput chart of the Test Portal
   * - ``result_stats_max_buckets``
     - ``20``
     - Number of bars in that chart
   * - ``manifest_check``
     - ``false``
     - Check that the files in `public/prism` were not changed.  Needs a license, see :doc:`Security <_security>`
   * - ``health_checks``
     - all are on
     - The checks of the computer, see `Disk Space Rules`_ and `Other Health Checks`_
   * - ``result_bkup_dir``
     - a folder in `public/result`
     - Where a copy of each sent result is kept.  ``null`` keeps no copy
   * - ``send_logs_on_startup``
     - ``false``
     - Save the log files as a result at each start, see `Logs Sent at Startup`_
   * - ``session_inactive_timeout_s``
     - ``600``
     - Seconds without activity before a user is logged out.  ``0`` turns it off.  A running test counts
       as activity
   * - ``browser_credentials_timeout_h``
     - ``168`` (a week)
     - Hours before a user must log in again, even when active


Disk Space Rules
****************

For a Prism without Lente.  Else set the limits in Lente, see :doc:`Lente Settings <lente_settings>` and
:doc:`Prism Settings <prism_settings>`.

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
* `Warn` and `Error` only show a notice.  `Critical` also stops new tests.  Upper and lower case are the same
* ``"disk_space": {"enable": false}`` turns the check off

See :ref:`Health Checks <health-checks>` for when the checks run.


Other Health Checks
*******************

These checks of a Prism are on without any settings.  Without a Lente, add a check to ``health_checks``, next to
``disk_space``, to change its limits or to turn it off,

::

    "health_checks": {
      "result_backlog": {"warn_hours": 4, "error_hours": 48},
      "cpu_temperature": {"enable": false}
    }

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Check
     - Settings, with their defaults
   * - ``license``
     -
   * - ``quarantine``
     -
   * - ``result_backlog``
     - ``warn_hours`` 1, ``error_hours`` 24
   * - ``clock``
     - ``warn_seconds`` 60, ``error_seconds`` 600
   * - ``memory``
     - ``percent`` 90, ``minutes`` 5
   * - ``cpu_temperature``
     - ``celsius`` 90 (80 on a Raspberry Pi and other Arm computers), ``minutes`` 5

All of them also have ``enable``.  See :ref:`Health Checks <health-checks>` for what they mean and what to do.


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

#. If your Prisms encrypt the results, let the stations send their staged results first, check that the `stage` folder
   in `public/result` of each station is empty.  Lente can't read them with another key.
#. Put the new key in `settings.json` of each Lente and Prism, and start them again.
#. Press `Sync Script` for each station in the `Station Manager`.
#. Make new traveller PDFs, the old ones can't be read any more.
#. Keep the old key in your password manager, encrypted results in the `bkup` folders need it.

The accounts, the results in the database and the enrolment of the stations are not changed.  A Prism keeps
running tests in the time between.


Logs Sent at Startup
********************

With `Send the log files at each start` of a Prism or `Save the log files at each start` of a Lente on, or
``send_logs_on_startup`` for a Prism without Lente, the log files are sent each time the computer starts, the same as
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
     - Prism or Lente was not started again, or the name is misspelled.  Or the setting is set in Lente, see
       :doc:`Lente Settings <lente_settings>` and :doc:`Prism Settings <prism_settings>`

The :doc:`Prism Assistant <_assistant>` can check a file for you, without showing its passwords.
