settings.json
#############

`public/settings.json` is the configuration of one Prism or Lente computer.  This page lists every
setting.  To set up a new computer, follow the :doc:`Installation Guide <install_guide>`.

* Each computer has its own file.  Lente does not send it to the stations
* Prism and Lente read it when they start.  After a change, start them again
* `//` comments are allowed
* The file holds passwords.  Don't commit the real one to your repo, the one in the repo is an example
* All your Prism stations can usually use the same file

.. warning::

   A misspelled setting is ignored without a message, and its default is used.  If the file can't be
   parsed, for example because of a missing comma, Prism and Lente don't start, see `Problems`_.


Starter Files
*************

A Prism station needs only this.  The address of its Lente is not in the file, it is the ``--server``
option of `prism.sh`.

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
       same on every computer.  The value in the example file only works with ``"demo": true``.
       See `Check the Site Key`_
   * - ``demo``
     - ``false``
     - Makes the demo accounts, such as `admin@here.com`, with known passwords.  Turn it off for production,
       and delete the accounts, turning it off does not remove them
   * - ``use_https``
     - ``false``
     - Serve over HTTPS.  Needs `cert.pem` and `key.pem` in `public`, and the same value on Lente and all its
       stations, see :ref:`HTTPS <https>`
   * - ``auto_sync_scripts``
     - ``false``
     - On a Prism: its Lente installs new scripts on it automatically.  On a Lente: it takes new scripts from
       the Lente above it, and installs them on the stations below it
   * - ``manifest_check``
     - ``false``
     - Check that the files in `public/prism` were not changed.  Needs a license, see :doc:`Security <_security>`
   * - ``health_checks``
     - no checks
     - Check the free disk space, see `Disk Space Rules`_
   * - ``result_bkup_dir``
     - a folder in `public/result`
     - Where a copy of each sent result is kept.  ``null`` keeps no copy.  On a Prism, ``null`` also
       stops the disk space check from working, it shows an error
   * - ``send_logs_on_startup``
     - ``false``
     - Send the log files to Lente at each start, see `Logs Sent at Startup`_
   * - ``session_inactive_timeout_s``
     - ``600``
     - Seconds without activity before a user is logged out.  ``0`` turns it off, but a user who stays logged
       in blocks `Sync Users` and `Sync Script` to that station.  On a Prism, a running test counts as activity
   * - ``browser_credentials_timeout_h``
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
   * - ``max_runners``
     - ``1``
     - How many test scripts can be loaded at the same time, each in its own Test Portal.  Each script needs its
       own hardware, see :doc:`Drivers <prism_drivers>`
   * - ``load_traveller``, ``load_user``
     - none
     - Load this traveller when this user logs in, see
       :ref:`Auto Load Traveller <prism_travellers:Auto Load Traveller>`.  Both are needed
   * - ``result_encrypt``
     - ``false``
     - Encrypt the results with the `site_key`.  Needs a license
   * - ``rest_api_token``
     - none, the API is off
     - Turns on the REST API, see :ref:`prism_drivers:rest`.  At least 16 characters.  Set it only on stations
       that need it
   * - ``result_stats_time_bucket``
     - ``600``
     - Seconds per bar in the throughput chart of the Test Portal
   * - ``result_stats_max_buckets``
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
     - none, required
     - The database: `user`, `pw` and `ip`, as in the starter file.  `ip` can have a port, for example
       ``"10.0.0.5:5433"``.  In `user` and `pw`, write a ``%`` that is followed by two digits or letters
       a-f as ``%25``.  The name `resultbasekeysv1` can't be changed
   * - ``result_server_url``
     - none, required
     - The Lente above this one, for example ``"http://10.0.0.20:6595"``, or ``null`` when there is none.
       Then enrol with it in the `Station Manager`, see :doc:`System <_system>`
   * - ``root_authority``
     - ``false``
     - ``true`` on the top Lente, where your scripts repo is.  It makes the manifest and has the
       `git pull` button, see :ref:`Lente Git Pull <lente-git-pull>`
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


Disk Space Rules
****************

The rules are checked in order, and the first one that fails is used, so put the most severe first and
give the others larger values.  This example warns twice before testing stops,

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

* `free` is a number with `MB`, `GB` or `%`
* `Warn` and `Error` only show a notice.  `Critical` also stops new tests on a Prism, and a Lente
  refuses results until there is space

.. note::

   The rules in the example `settings.json` have ``10%`` as `Critical` first, then ``100 MB`` and ``200 MB``.  On
   a disk larger than 2 GB, 10% is more than 200 MB, so the first message is already `Critical`.

See :ref:`Health Checks <health-checks>` for when the checks run.


Check the Site Key
******************

Prism and Lente log a `site_key fingerprint` when they start.  It is the same on every computer when the keys
match, and it does not reveal the key.

A station with a different key shows a `site_key does not match Lente` notice, and the `Site Key` column of
the `Station Manager` shows `Mismatch` or `Not set` in red.


Logs Sent at Startup
********************

With ``"send_logs_on_startup": true``, the log files are sent each time the computer starts, the same as
pressing `Send Logs` in the `Admin` menu.  This helps when you support a site from far away.

The logs arrive as a result.  Find them in Lente `Result Search` under the script name
`PRISMSENDLOG_startup` or `LENTESENDLOG_startup` (`..._ui` when sent from the menu).  The computer
name is in the `location` field.  The three newest log files are sent.  A file larger than 1 MB is
skipped, and a notice names it.


Problems
********

`docker logs prism` and `docker logs lente` show why a computer did not start.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Cause
   * - `unable to parse public/settings.json`
     - Not valid JSON, often a missing comma or quote
   * - The Lente web page never opens, and the log ends in an error that names `result_server_url` or `postgres`
     - The setting is missing.  Set `result_server_url` to ``null`` when there is no Lente above this one
   * - `site_key is the demo placeholder`
     - ``demo`` is off, but `site_key` is still the example value.  Make a real one
   * - A change has no effect
     - Prism or Lente was not started again, or the name is misspelled

The :doc:`Prism Assistant <_assistant>` can check a file for you, without showing its passwords.


The Example File
****************

This is `public/settings.json` from the repo.  It is set up for trying Prism and Lente on one computer,

.. literalinclude:: ../../public/settings.json
   :language: javascript
