Screenshots
###########

Lente screenshots.

The left menu has `Home`, `Station Manager`, `Result Search`, `Result Analytics`, `Create Traveller`, and under
`Admin`, `Account Management`, `Settings`, `Shutdown` and `Send Logs`.  Until a new Lente is set up, `Admin` also has
`Setup`.  Any logged in user can open `Result Search` and `Result Analytics`.  `Create Traveller` needs the Admin,
ConfigMan or Developer role, the other pages need Admin.

`Result Search` shows the same filters and results table as `Result Analytics`, without the charts.
Both pages have an `Export CSV` button, and a `Copy SQL Hint` button which copies the SQL query behind the table.

Home
****

Before login, Home shows the license operator, or that there is no valid license, the Lente and scripts versions,
and the Lente host name and IP.  Use these to check a setup when communications fail.

.. image:: static/lente_main_01.png

After login, Home is a summary of the production line.  On a new Lente an Admin also sees what is left to do, see
:ref:`The Setup Panel <setup-panel>`.
The top chart shows the throughput and yield of all stations over the last `Days` (1 to 30), in hourly bars
for up to 2 days and daily bars after that.  It refreshes within seconds of a new result.

Below the chart is the stations table, with each station's health, running script, users and last ping.

Result Analytics
****************

The Result Analytics dashboard is for detailed results analysis.  Results shown graphically and in
the table are filtered by the current state of the "Select/Date" filters.

If a date filter is not valid, or the results database cannot be read, the table shows
`Results Data not valid` and the charts are emptied.

The dashboard has four views, selected by the tabs across the top,

* `Throughput & Yield` - history of Pass/Fail/Yield numbers
* `Failure Pareto` - which tests are failing, ranked by how often
* `Test Runtime` - where the test time is being spent
* `Measurement` - how the values of a measurement are spread between its limits

The `Results Summary` panel on the right totals the Pass/Fail/Yield for the current filter selection.

The table below the filters is each result.  By selecting a result in this table, a new tab is opened with the
result details.

The `Throughput & Yield` tab charts the units tested over time; Pass and Fail as stacked bars against the left
axis, and Yield as a line against the right axis.  The period selector sets the size of each bar, for
example `Daily`.  Use this to track production output and yield trend.
A period with no results has no yield, and the Yield line has a gap there.

Select `Lot` in the period selector to get one bar per lot instead, ordered by the date each lot was first
tested.  Results without a lot are grouped as `(none)`.  Use the date and `Lot` filters to limit which lots
are shown.

The count selector sets what is counted.  `All results` counts every test result, so a unit tested twice
counts twice.  The unique choices count each unit once, where a unit is the `product` and `key0`, for example
a serial number.  Results without a `key0` each count as one.

* `Unique units, last result` - each unit's latest result, the final yield.  A unit that failed, was
  repaired and passed counts as one pass.
* `Unique units, first result` - each unit's first result, the first pass yield.

A unit is counted in the period or lot of the result chosen for it.  To use the unique counts, scripts
must save the unit's serial number in `key0`, see :ref:`_database:record`.

.. image:: static/Screenshot_lente_throughput.png

The `Failure Pareto` tab ranks the failing tests by quantity, and shows each as a percentage of the failed runs
and of all runs.  Use this to find which tests are costing you the most yield.

.. image:: static/Screenshot_lente_pareto.png

The `Test Runtime` tab breaks down where the test time is being spent.  Select the `Script` and the `Script Result`
to report on.  The table gives the average time of each test item and its percentage of the total, and the pie
chart shows the same proportions.  Use this to find which test items to optimize to reduce cycle time.

.. image:: static/Screenshot_lente_runtime.png

The `Measurement` tab shows a histogram of one measurement, with its limits as dashed lines, and its statistics.
Set the `Script` filter first, then select the `Measurement`.  Only numeric measurements with a min or a max
limit are listed.  Use this to see if a process is centered, or drifts to a limit, before units fail.

The other filters limit which results are used, for example `Lot` or the dates.  Every measurement counts, so a
unit tested twice counts twice.  Note that the `Result` filter set to `PASS` leaves out the failed units.

* The bars are the measurements that passed and failed, by the limits at the time of the test.
* If the limits changed, all of them are drawn, and a warning is shown.  Use the date filters to select the
  results of one set of limits.
* Values far from the others, for example of an open circuit, are not on the chart.  The number of them is
  shown under it, as `below` or `above`.  They are included in the statistics.
* `Ppk` is the distance from the mean to the nearest limit, divided by three standard deviations.  Above 1.33 is
  commonly seen as good.  It is only valid for values with a normal distribution.  It is not shown with
  fewer than 30 values, or when the limits are not all the same.

.. image:: static/Screenshot_lente_measurement.png


Station Manager
***************

Prism and Lente Station management console, Admin only.

* View station stats - version, scripts, backups, disk usage, health, settings, the script running, the test
  runner state, active users, and last ping
* `Prism Defaults` sets the settings of all Prisms that are enrolled with this Lente, `Settings` those of the selected
  Prism, see :doc:`Prism Settings <prism_settings>`.  The `Settings` column shows `Waiting for Prism`,
  `Restart needed` or `Can't be used` when a Prism does not run with the settings that it should have
* The `Accounts` column is empty when the station has the accounts that Lente sends, see :ref:`Sync Users <sync-users>`.
  Else it shows why not,

  * `sent shortly`: with one of the next pings
  * `a test is running`: they are sent when it ends
  * `failed, sent again later`: the log of the station has the reason
  * `the station needs an update`: it gets no accounts, as its version can't tell which ones it has.  The accounts
    that it has still work

* Select stations and take actions - `Ping`, `Get Log`, `Restart`, `Sync Script`

  * Lente never connects to a station.  An action is sent in the reply to the station's next
    ping, about every 20 seconds, so stations behind a firewall or NAT can be managed.  The `Cmd`
    column shows the action as `pending`, then `sent`.  An action not picked up within 2 minutes
    is dropped and shown as `expired`.
  * `Sync Script` is disabled while a user is logged in to the selected station, or while its test runner has a
    script loaded (`Runner` is `IDLE` or `RUNNING`).  Prism also refuses it then, because installing scripts
    restarts Prism.  Log out on the station to allow it, logging out exits the Script Runner.
  * `Restart` asks for confirmation when a selected station has a user logged in or a script
    loaded, because restarting aborts any running tests.  Restart stays available to recover a
    station that is not responding.  It also warns if a station does not start again by itself, because it was
    started with ``--restart=no``.
  * Lente syncs scripts automatically to each Prism that has `Install new scripts automatically` on in its
    settings, when the scripts version changes, no user is logged in, and the station's test runner has no script
    loaded.  If a user logs in before the sync starts, it waits and runs after they log out.

* `git pull` (shown only on the root Lente, `"root_authority": true`) updates the Lente scripts from
  GitHub.  `Up to date`, or a new version on GitHub, is shown next to the button.  Its tooltip has the
  installed version, the branch and the commit.
  While connected stations get the new scripts automatically, it shows for example
  `Up to date. Auto Sync to 1 of 4 stations`.  The tooltip lists the stations that are left, and those that are
  in use, which wait until the user logs out.
  It is best to do a `git pull` when all stations are online, a line below the button says so if some are offline.
  Those get the new scripts when they are back, if `Install new scripts automatically` is on in their settings.
  It requires `public/git_pull_watcher.sh` to be running on the Lente host, see
  :ref:`Lente Git Pull <lente-git-pull>`.
* `Latest release` (shown only on the root Lente) is the newest Prism and Lente version on Docker Hub.
  A computer with an older version has `(outdated)` after its version.  Update it with
  `Image Update`, there is no need to if you hold your deployment at a version.
  To turn the check off, see :doc:`Lente Settings <lente_settings>`.
* `Image Update` (shown only on the root Lente) opens the page to update Prisms and downstream Lentes, or to
  hold them at a version, see :ref:`Update From the Station Manager <image-update>`.
* `Offline Stations` lists every station that has pinged this Lente but is not pinging now, with its
  last version, IP and when it was last seen.  Stations from downstream Lentes are included.
  The list is kept in `public/stations.sqlite`, so it survives a Lente restart.  A station moves
  back to the live list when it pings again.

  * `Remove` and `Remove All` permanently delete offline stations from the list, for stations
    that are no longer in service.  A removed station that pings again is added back.

* `Station Logs` below lists station events, filtered by the Type/Computer/Version/Cause and date selections

  * click `Station Logs` to open or close the list.  It starts closed, and the page remembers
    your choice

.. image:: static/Screenshot_lente_station_mgr.png

`Prism Defaults`, for all Prisms of this Lente,

.. image:: static/Screenshot_lente_prism_defaults.png


Settings
********

The settings of this Lente, Admin only, see :doc:`Lente Settings <lente_settings>`.

.. image:: static/Screenshot_lente_settings.png


Account Management
******************

A single page manages all of the Account Management features.

The table at the top summarizes the Users; their login name, email, whether they are Active, their Language, and their
Roles.  The line under it shows which stations have the accounts.

* `New Account` creates a User
* Selecting a User in the table loads them into the editor below

The editor sets the User's `Email`, Language, whether the account is `Active`, and which Roles they hold.  `Set Password`
sets the User's password.  `Update` saves the changes, `Reset` discards them, and `Delete` removes the User.

.. image:: static/Screenshot_lente_acct_mgt.png