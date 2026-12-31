Prism Settings
##############

The settings of a Prism are set in Lente, in the `Station Manager`.  Only an Admin can change them.  Nobody has to
edit a file on the Prism computer.

The settings of Lente itself are on another page, see :doc:`Lente Settings <lente_settings>`.

This page is for a Prism with a Lente.  A :doc:`Prism without Lente <prism_without_lente>` has the same settings in
its :doc:`settings.json <settings_json>`.

.. important::

   **A Prism always restarts and runs tests without Lente.**  Only the first start of a new Prism needs Lente, to
   get its scripts and its settings.  After that Prism has all it needs on its own disk.  If the network or Lente
   fails, it starts with its last settings, without waiting, for as long as it takes.


Where to Set Them
*****************

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - In the Station Manager
     - For
   * - `Prism Defaults`
     - All Prisms that are enrolled with this Lente.  Start here, the values that a new Lente has are good for most
       sites
   * - `New Code`, `Settings`
     - A new Prism that needs other values.  Open the section `Settings` before you press `Create`, and Prism has
       them at its first start.  Normally there is nothing to change
   * - `Settings`
     - One Prism.  Select it in the list of stations.  If it is off or not installed yet, select it under
       `Station Credentials`

.. image:: static/Screenshot_lente_prism_settings.png
   :alt: The settings of one Prism in the Lente Station Manager

Each value shows if it is the `Default`, or `Set for this Prism`.  The arrow next to it goes back to the default.
A change of `Prism Defaults` is for each Prism that uses that default, a value that is set for a Prism stays.

A value that can't be used is not saved, the reason is shown next to it.

A setting with an info icon has a help text, point at it to read it.  `Docs` opens this page at that section.

A Prism below another Lente gets its settings from that Lente.  The Lente above shows its marks, but can't change
its settings.


Use a Change
************

#. Change the value and press `Save`.
#. The column `Settings` of the station shows `Waiting for Prism`.  A Prism that is on gets the change in less than a
   minute, also while it runs a test.  It goes on with the settings that it started with.
#. The column shows `Restart needed`.  Press `Restart` when the station is free.  Nothing restarts by itself.
#. The mark is gone when Prism runs with the settings.

`Sync Script` and an image update restart Prism too, so they also use the change.

.. list-table::
   :header-rows: 1
   :widths: 22 39 39

   * - Mark
     - Meaning
     - Do this
   * - `Waiting for Prism`
     - Prism did not get the settings yet
     - Nothing if it is off, it gets them when it is back.  If it is on and the mark stays, the `System Log` of that
       Prism has the reason, for example a `site_key` that is not the same as on Lente
   * - `Restart needed`
     - Prism has saved the settings, and still runs with the ones from before
     - `Restart`
   * - `Can't be used`
     - Prism refused the settings, and keeps all of its last ones.  Point at the mark for the reason.  Usually this
       Prism is older than Lente and does not know the value
     - Update Prism, or change the value.  Prism does not ask for the same settings again until it restarts

A Prism that was started with ``--restart=no`` does not come back after a `Restart`.  Lente warns before it, somebody
then has to start it on the computer with ``./prism.sh start``.  Production computers use ``--restart=always``.

On the Prism, `Admin`, `Lente` shows the settings that it runs with, and if a restart is needed.  They can't be
changed there.


Record of Changes
*****************

`Changes`, at the end of `Settings` and `Prism Defaults`, lists who changed what and when, with the old and the new
value.


All Settings
************

`Default` is the value of `Prism Defaults` on a new Lente.  The last column is the name in `settings.json`, for a
Prism without Lente.  Its defaults are in :ref:`settings_json:Prism Without Lente`.

.. _prism-settings-scripts:

.. list-table:: Scripts
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - In settings.json
   * - Install new scripts automatically
     - on
     - Lente installs new scripts on this Prism, when nobody is logged in and no script is loaded.  If it is off,
       somebody has to press `Sync Script`
     - ``auto_sync_scripts``
   * - Check that scripts were not changed
     - off
     - Needs a license, see :ref:`_security:Manifest Checking`
     - ``manifest_check``

.. _prism-settings-results:

.. list-table:: Results
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - In settings.json
   * - Encrypt the results
     - off
     - With the `site_key`.  Needs a license
     - ``result_encrypt``
   * - Keep a copy of the results that were sent
     - on
     - In `public/result/prism/bkup`
     - ``result_bkup_dir``, the folder, or ``null`` to keep no copy
   * - Send the log files at each start
     - on
     - See :ref:`settings_json:Logs Sent at Startup`
     - ``send_logs_on_startup``

.. _prism-settings-testing:

.. list-table:: Testing
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - In settings.json
   * - Test scripts at the same time
     - 8
     - How many scripts can be loaded, each in its own Test Portal.  Each script needs its own hardware, see
       :doc:`Drivers <prism_drivers>`
     - ``max_runners``
   * - Load a traveller at login
     - none
     - Load this traveller when this user logs in, see
       :ref:`Auto Load Traveller <prism_travellers:Auto Load Traveller>`.  Both are needed
     - ``load_traveller``, ``load_user``
   * - Throughput chart, seconds per bar
     - 600
     - In the Test Portal
     - ``result_stats_time_bucket``
   * - Throughput chart, number of bars
     - 20
     - In the Test Portal
     - ``result_stats_max_buckets``

.. _prism-settings-users:

.. list-table:: Users
   :header-rows: 1
   :widths: 27 12 38 23

   * - Setting
     - Default
     - What it does
     - In settings.json
   * - Seconds without activity before logout
     - 600
     - A running test counts as activity.  0 is never, but a user who stays logged in blocks `Sync Script`
     - ``session_inactive_timeout_s``
   * - Hours before a user must log in again
     - 168, a week
     - Even when active
     - ``browser_credentials_timeout_h``
   * - Only this computer can open the Prism pages
     - off
     - Other computers can't connect to port 6590, also not to the REST API.  Leave it off if a browser or a program
       on another computer uses Prism.  Lente and OPC-UA are not affected
     - ``local_access_only``

.. _prism-settings-health-checks:

**Health Checks**

The limits of each check, and if it is on.  Free disk space is 5% for `Critical`, 10% for `Error` and 20% for `Warn`.
`Critical` stops new tests, `Error` and `Warn` only show a notice.  A limit is a number with `%`, `MB` or `GB`, and
an empty one is no limit.

See :ref:`Health Checks <health-checks>` for what the checks mean and what to do, and
:ref:`settings_json:Disk Space Rules` for ``health_checks`` in `settings.json`.


.. _prism-local-settings:

What Stays on the Prism Computer
********************************

These are only in the `settings.json` of the Prism, see :doc:`settings.json <settings_json>`.  `install.sh` writes the
first two, the others are rarely needed.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Setting
     - Why it is not in Lente
   * - ``site_key``, ``use_https``
     - Prism needs them to connect to Lente
   * - ``net_iface``
     - Depends on the computer
   * - ``rest_api_token``
     - A secret, only for the stations that use the REST API
   * - ``opcua_server``
     - It can use certificate files of the computer


The Saved File
**************

Prism saves what it gets from Lente in `public/station_settings.json`, and reads that file when it starts.  Each
setting is taken from the first of these that has it,

#. `station_settings.json`
#. `settings.json`
#. the built-in default

So a setting that is on this page has no effect in the `settings.json` of a Prism with a Lente.

* Don't edit the file, and don't copy it to another station.  Change the settings in Lente.
* It needs no backup.  Lente has the settings of all its Prisms in `stations.sqlite`, which is in the
  :ref:`backup of Lente <install_guide:7. Back Up Lente>`.
* If the file is missing or damaged, Prism starts with `settings.json` and the defaults, and shows a notice.  It gets
  the settings again when Lente can be reached, and then needs a restart.
* ``--server=none`` keeps using it.  To run with only `settings.json`, stop Prism and delete the file.
* `git` ignores it, and Lente does not send it to other stations.

**Replace a Prism computer.**  Use the same name for the new one, and make a new code for that name.  It gets the
settings of the old one.  `Revoke` keeps the settings of a Prism, `Delete` under `Station Credentials` removes them.
