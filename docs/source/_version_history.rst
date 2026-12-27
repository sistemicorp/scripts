###############
Version History
###############

Version history and migration guide.  For each release changes may affect Prism, or Lente, or both.
A Migration Guide section is provided if any changes on the client side are required.

Some features are implemented in a previous version as experimental, and when that is the case it
is mentioned.  Note that not all cited versions are released as Docker images.

Prism/Lente version should match major/minor version.  For example Prism/Lente version should match `0.8.x`,
where `x` can/will be different.  Do not use Prism 0.8.x with Lente 0.7.x, or vice versa.


.. _upgrading:

*********
Upgrading
*********

An upgrade to a new major or minor version (for example `0.8` to `0.9`) changes every Prism and
Lente of the deployment.  Plan it for a time without production, and try it on a spare Lente and
Prism first.

An AI assistant can help you with an upgrade, see :doc:`Prism Assistant <_assistant>` for how to install and
run it.  Use its `migrate_version` prompt.

#. Read the Migration Guide of the new version, and of every version in between.
#. Merge the new Sistemi `scripts` into your fork, on a branch, see
   :ref:`Getting Updates From Sistemi <fork-updates>`.  Fix your scripts and drivers as the
   Migration Guide says, and check them with `prism_dev.py --lint`.
#. Update the `settings.json` of each computer, as the Migration Guide says.  `settings.json`
   is not synced by Lente.
#. Let the stations send their staged results to Lente before upgrading, check that each
   station's `public/result/.../stage` folder is empty.
#. Stop Lente, and back up the results database and the Lente files, see
   :ref:`Back Up Lente <install_guide:7. Back Up Lente>`.  Copy the backup to another computer.  Do this
   for every upgrade: a new Lente can change the tables of the results database when it first
   starts, and there is no step that changes them back.  The stations keep new results until
   Lente is back.
#. Upgrade Lente: `update` the image, then `start` Lente, see
   :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`.  Use `--image=` with the new tag
   if the deployment is held at a version.
#. Merge your branch, and update Lente's scripts (`git pull`).
#. Upgrade each Prism the same way, and check it with the
   :ref:`Prism Computer Checklist <prism-computer-setup>`.

For a Lente in the cloud, read :ref:`lente_cloud:Upgrade a Cloud Lente` first.


.. _going-back:

**********
Going Back
**********

Keep the previous image tag written down, so you can go back with `--image=<old tag>`.

Go back with the backup you made before the upgrade.  Running the old Lente on a results database that the
new Lente has changed is not tested.

#. Stop Lente, with ``./lente.sh stop``.
#. Keep a copy of the results as they are now, then replace them with the backup,

   ::

       docker exec lente_postgres pg_dump -U postgres -Fc resultbasekeysv1 > results_new.dump
       docker exec lente_postgres dropdb -U postgres resultbasekeysv1
       docker exec lente_postgres createdb -U postgres resultbasekeysv1
       docker exec -i lente_postgres pg_restore -U postgres -d resultbasekeysv1 < results.dump

#. Put back the Lente files from the backup, and the `scripts` commit you had.
#. Start Lente with the old image, ``--image=<old tag>``.
#. Put each Prism back to its old image and `settings.json` too, Prism and Lente must have the same
   major and minor version.

Results that Lente received after the backup are only in `results_new.dump`, and in the `bkup` folder of the
stations that made them, see :ref:`Moving Result Files Manually <move-result-files>`.


*********
Ver 0.9.x
*********

The major change in `0.9` is a new user interface for both Prism and Lente, built on NiceGUI,
replacing the Flask/Bokeh interface.  See :doc:`Prism <prism_screenshots>` and :doc:`Lente <lente_screenshots>`
screenshots.

* Lente Results Analytics page, with yield, pareto, test runtime and measurement charts
* Lente Measurement chart shows a histogram of a numeric measurement with its limits, and statistics
  including `Ppk`
* Lente Throughput & Yield chart can group results by lot
* Lente Throughput & Yield chart can count unique units (`product` + `key0`), using each unit's
  last result (final yield) or first result (first pass yield)
* Lente yield charts leave a gap for a period with no results, instead of joining the line across it
* Lente Station Manager can automatically sync scripts to stations, `auto_sync_scripts`
* Lente Station Manager `git pull` button, see `public/git_pull_watcher.sh`
* Script sync sends all of `public/prism`, and the station replaces its whole `public/prism`
  folder, so files removed on Lente are also removed on the stations
* Script sync size limit and exclusions, see :ref:`Script Sync Exclusions <_security:Script Sync Exclusions>`
* `site_key` in `settings.json` replaces the built-in encryption keys, and the Station Manager
  shows any station whose `site_key` does not match
* Lente runs the :ref:`Health Checks <health-checks>`, and refuses result uploads when `Critical`.
  The Station Manager shows the health of each station
* License files are signed, see Migration Guide below
* New Prism stations no longer need a `git clone` of the scripts repo.  Lente serves `prism.sh`,
  and on first start Prism downloads its scripts from Lente.
  See :doc:`Deployment <_deployment>`.
* `install.sh` installs a Prism or Lente on a new computer.  The Station Manager shows the command for it with
  a new code.  See :doc:`Installation Guide <install_guide>`
* `prism.sh` and `lente.sh` remember their options, and `update` starts Prism/Lente again if it was
  running.  See :ref:`Saved Options <saved-options>` and Migration Guide
* A Prism gets its Docker image from its Lente, only the root Lente needs internet access.  See
  :ref:`Prism/Lente Docker Images <prism-image-from-lente>`
* An administrator updates Prisms and downstream Lentes from the Station Manager of the root Lente, one, some or
  all of them, and can hold a computer at a version or go back.  See
  :ref:`Update From the Station Manager <image-update>` and Migration Guide
* Lente builds the scripts package for stations on demand, when it is missing or older than
  `public/VERSION`
* Station Manager user sync matches users by email.  Synced users that are left out of a later
  sync are deactivated on the station.
* The role that lets Lente send an account to its stations is shown as `Sync Users`, like the button.
  It was `SERVERSYNC` in older versions
* Each station is enrolled with Lente by an admin, and can be revoked on its own, see
  :ref:`Station Enrolment <station-enrolment>`
* Vendor programming tools are no longer bundled, see Migration Guide below
* Lente DASHBOARD role, a read-only results viewer that is not logged out when idle,
  see :doc:`Accounts <lente_accounts>`
* Lente and Prism Home pages have new images, and show the versions, host name and IP, and the license
  operator or that there is no valid license
* Lente can email a summary of the results and the health of the stations, see
  :ref:`Email Notifications <email-notifications>`
* The root Lente checks Docker Hub for new Prism and Lente versions once a day, and the Station Manager
  shows which computers are outdated.  To turn it off set `update_check` to `false`, see
  :doc:`settings.json <settings_json>`
* Lente menus only list the pages the user's roles can open
* Prism and Lente side menus show each page as an icon row, with the current page highlighted
* Test Portal channel logs, and the log on the Lente record page, use a monospace font and keep
  the indent of test item lines.  The Lente record page log now reads oldest line first.
* System Log notices start with `SYS:` instead of `SYSTEM:`
* `add_key()` returns `False` when `<name>:<value>` is longer than 64 characters, or the slot is
  out of range, so the error shows on the station instead of when Lente stores the result
* With `use_https`, stations only connect to a computer with the site's `cert.pem`,
  see :ref:`HTTPS <https>`
* Test Portal channel number buttons start just that channel, while other channels keep testing
* Station Manager `Restart` asks for confirmation when a selected station is in use
* Station Manager `Offline Stations` lists stations that have stopped pinging, and an admin can
  remove stations that are no longer in service
* Station Manager actions are sent in the reply to the station's ping, Lente no longer connects to
  stations, so only stations need to reach Lente.  Actions expire after 2 minutes.
  `use_rpc_over_status_updates` is removed from `settings.json`.
* Test programs can use `self.sleep()` and `self.check_abort()` so an item stops on timeout or abort,
  see :ref:`Timeouts and Aborts <prism_programs:Timeouts and Aborts>`
* A test item still running after its timeout is forced to stop, and Prism shows a notice
  if it does not respond.  Prism no longer hangs on restart or exit while an item is stuck.
* Headless mode, `prism_run.pyc` in the Prism Docker image runs a script, or uploads the stored
  results, with no web page or login, for CI or when other software starts the tests, see
  :doc:`Headless Mode <prism_headless>`.  The Prism Assistant suggests it when a GUI is not needed
  (Prism Assistant 0.6.0)
* REST API, a program on the same computer or LAN can start a loaded script, exchange JSON with it
  and read its result, with the new `rest` driver.  It is off until `rest_api_token` is set in
  `settings.json`.  See :ref:`prism_drivers:rest`.
* The example `settings.json` disk space rules warn at 20% free, show an error at 10% and stop testing
  at 5%.  Before, a disk larger than 2 GB had no warning before testing stopped at 10%.  Copy the
  new rules to the `settings.json` of each computer, see :ref:`settings_json:Disk Space Rules`
* Template for a Postgres job that deletes old station logs, see :ref:`_database:Purge Old Station Logs`
* New example `first_test`, see :doc:`Your First Test <first_test>`
* A script can name its test jigs, and is then only listed and run on the Prism computers of those
  jigs, see :ref:`Jigs.JSON File <jigs-file>`
* Barcode scanner counting example, see :doc:`Barcode Count Example <prism_barcode_count>`
* A HW driver can set `play_poll_sec` to call its `play` function more often than once a second,
  see :doc:`Drivers <prism_drivers>`
* `prism_dev.py` runs scripts with `subs`, using each sub's default or first choice
* The `brother_ql` driver supports one printer per channel, or with `{"shared": true}` one
  printer shared by all channels, see :ref:`Shared Drivers <prism_drivers:Shared Drivers>`
* The `agilent_dso_usb_1` driver can find the scope on Ethernet, with
  `{"interface": "ethernet", "ip": "<ip>"}`, see :ref:`VISA <prism_drivers:VISA>`.  USB is
  still the default.
* The `agilent_dso_usb_1` driver supports one scope per channel, or with `{"shared": true}`
  one scope shared by all channels, like `brother_ql`.  On Ethernet, `ip` can be a list with
  one IP per channel, see :ref:`prism_drivers:agilent_dso_usb_1`.
* The `only_one` argument of the `brother_ql` and `agilent_dso_usb_1` drivers is renamed
  `shared`, a script with `only_one` fails to load
* Drivers documentation: how to add test equipment to a jig, per jig or shared, locking shared
  equipment, and a section for each included driver, see :doc:`Drivers <prism_drivers>`
* Prism Assistant `add_equipment` prompt, and the assistant records test equipment serial
  numbers for traceability, see :doc:`Prism Assistant <_assistant>`
* PCBA test coverage analysis: Short, Open and Value per part, test points, BOND techniques and
  common gaps, see :doc:`PCBA Test Coverage <_coverage>`, and the Prism Assistant
  `analyze_coverage` prompt
* Key slot plan: use each `key#` for the same id in every test stage and product, from one
  key slot table, see :ref:`_traceability:Key Slot Plan`.  The Prism Assistant asks for the
  table when writing scripts and planning traceability
* Designing the Pogo board from Sistemi's template
  `a5800-BONDPogo <https://github.com/sistemicorp/a5800-BONDPogo>`_: schematic, layout, stack up
  STEP model and mechanical guidance, see :ref:`prism_bond:Designing the Pogo Board`.  The
  Prism Assistant points to the template when a Pogo board is designed
* Script design: a script is a list of tests with their limits, that a technician can change
  without a programmer, and the test code stays simple, see :ref:`prism_scripts:Script Design`.
  The Prism Assistant writes scripts this way, and has a `review_test_script` prompt.  Test
  code is written flat like the examples: one class inheriting only from ``TestItem``, drivers,
  ``ctx.record.measurement`` and the ``ResultAPI.UNIT_*`` constants called directly, no base
  classes, fixture classes, step objects or unit maps (Prism Assistant 0.4.1)
* Script linter: a ``fail`` ``msg`` must be a string of at most 64 characters, a terse hint for
  the operator.  The Prism Assistant writes them this way and checks the test code calls
  ``ctx.record.fail_msg()`` (Prism Assistant 0.4.2)
* Script Design: record a pass/fail check as a ``UNIT_BOOLEAN`` that is ``True`` when it passes,
  log every measurement, no placeholder measurements, write and change scripts in your scripts
  fork (not copied in from another repo).  The Prism Assistant writes and reviews to these rules
  (Prism Assistant 0.4.3)
* Test programs pass each driver response to ``self.expect()``, which ends the item as
  ``INTERNAL_ERROR`` when the test equipment fails, instead of an ``if not response["success"]``
  block after each driver call, see
  :ref:`Test Equipment Errors <prism_programs:Test Equipment Errors>`.  Older programs keep
  working.  The examples use it, and the Prism Assistant writes code with it and has a
  ``migrate_test_code`` prompt to move older code to it (Prism Assistant 0.5.0)
* ``ctx.record.measurement()`` takes ``fail=ctx.item.fail[i]``, and attaches that fail message
  to the record when the measurement fails, instead of an
  ``if _result == ResultAPI.RECORD_RESULT_FAIL: ctx.record.fail_msg(...)`` block after it, see
  :ref:`Binning Failures <prism_programs:Binning Failures>`.  Older programs keep working.  The
  examples use it, and the Prism Assistant writes code with it and its ``migrate_test_code``
  prompt moves older code to it (Prism Assistant 0.5.1)
* A DUT protocol library returns the driver dict, ``{"success": ..., "method": ..., "result": {...}}``,
  so test code passes each DUT command's response to ``self.expect()`` too.  ``success`` means the
  command ran and returned a value, never a test result.  A command that a fault on the board can
  stop, such as a missing part on a bus, is checked in the item and ends as ``FAIL`` with its
  ``fail`` message, see :ref:`DUT Command Errors <prism_programs:DUT Command Errors>`.  No change
  to Prism.  The Prism Assistant writes and reviews DUT code this way, and its
  ``migrate_test_code`` prompt moves older libraries and test code to it (Prism Assistant 0.5.2)
* ``ctx.record.measurement()`` takes one sided limits: give only ``min`` or only ``max`` (for
  example ``max=100`` for a rail that must be off), and only that limit is checked; the other is
  stored empty.  Before, this was ``INTERNAL_ERROR``.  Scripts no longer need a made-up second
  limit.  The Prism Assistant writes and reviews one sided checks this way (Prism Assistant 0.5.3)
* The example scripts follow the :ref:`_prodplan:Naming Proposal`: test items are named
  `<STAGE>nnn_<description>` (for example `TST010_meas`, `PROG020_program`, `BOND030_adc_check`),
  with `<STAGE>000_SETUP` and `<STAGE>990_TEARDOWN`, and limits and other values are fields on the
  item (`"min": 0`), not in `args`.  `args` still works
* BOND board config (BOND firmware 0.2.1): BONDs can be built with different parts fitted, the
  current sense resistors R50/R27 (200 or 50 mOhm) and the battery emulator.  Each BOND stores
  its parts in the Teensy EEPROM, and its power up self test uses them.  `bond_progfresh_0.scr`
  asks the operator for them when a BOND is programmed, the new `bond_config_0.scr` asks again
  for a programmed BOND, and the CLI has `bond_config_get` / `bond_config_set`.  A BOND without a
  board config gets the default at its next boot (200 mOhm, battery emulator fitted), so BONDs
  in the field run as before.  Without the battery emulator its self test is skipped and the
  VBAT functions return `battery emulator not fitted`.  The self test now calibrates the VDUT and
  VBAT current measurement on its 200 Ohm load, and its current limit is 10% (was 1 mA) before
  the calibration.  New RPCs `bond_config_get`, `bond_config_set`, `reboot`.  Update each BOND
  with `bond_update_0.scr`, see :ref:`prism_bond:BOND Board Config`.  The BOND CLI's `status`,
  `version`, `uid`, `bist_voltage` and config commands work on a BOND that failed its self test.  The Prism Assistant
  knows the board config and the "USB-PD not connected" symptoms (blank display, blinking Teensy
  LED), and its Use BOND prompt checks both first (Prism Assistant 0.5.4)
* BOND USB-PD status (BOND firmware 0.2.2): new RPC / driver method `pd_status` (also in the
  BOND CLI) reads the USB-PD controller (CYPD3176): the USB-PD supply voltage (`vbus_mv`, 100 mV
  steps) and current (`ibus_ma`, 50 mA steps), and the contract with the supply.  BOND shows the
  USB-PD voltage and current on its display at power up.  Update each BOND with
  `bond_update_0.scr`
* BOND VDUT up to 20 V (BOND firmware 0.2.3, BOND rev2 and rev3): `vdut_set` accepts
  1000-20000 mV (was 1000-9000).  The VDUT supply (TPS55289) is a buck-boost from the USB-PD
  supply (15 V on BOND rev2, 20 V on rev3), so VDUT can be at or above it.
  `vdut_set` waits for VDUT to ramp to the new voltage (up to ~35 ms for a full 1-20 V step)
  before it checks the measured voltage.  The self test still checks VDUT at 2-8 V.  Update each
  BOND with `bond_update_0.scr`
* BOND current averaging (BOND firmware 0.2.5): `vbat_read` and `vdut_read` take `avg`, the
  number of samples the INA226 averages, 1 (default, as before), 4, 16, 64, 128, 256 or 512.
  Each sample is 2.2 ms, so `avg=64` takes ~140 ms.  For a load that is not steady, such as a
  PWM driven LED, test code no longer has to average many reads itself.  The BOND CLI has
  `--avg`.  Update each BOND with `bond_update_0.scr`
* BOND SPI on chip select 2 (BOND firmware 0.2.6): new RPC / driver method `spi_xfer(tx, mode,
  lsb_first)` sends 1-64 bytes to a part on the mezzanine board (J14) on chip select 2 and
  returns the bytes read, SPI mode 0-3, ~200 kHz.  Test code no longer bit-bangs SPI with
  `write_gpio`/`read_gpio`.  The BOND CLI has `spi_xfer --tx <hex> --mode <0-3>`.  Update each
  BOND with `bond_update_0.scr`
* BOND firmware 0.3.0: the release of the BOND firmware 0.2.x changes above, no other change.
  Update each BOND with `bond_update_0.scr`
* BOND VDUT protection and jig check (BOND firmware 0.3.1, rev 2 and rev 3): VDUT is current
  limited to 1.5 A (was the TPS55289 default, 5 A).  A short, an over voltage, or an over current
  that lasts 50 ms disconnects VDUT from the DUT and latches the fault, `vdut_get_fault` returns
  `latched`, and `vdut_con(True)` fails until `reset` (start and end of each test) or
  `vdut_reset`.  A DUT capacitance charging does not latch.  New board config option
  `jig_check` (RPC / driver method / CLI `bond_config_jig_set`): BOND waits at power up for a
  closed jig to open before its self test connects VDUT and VBAT, off by default.  Built with
  Teensy core 1.62.0.  The Prism Assistant knows the VDUT limit and the latched fault (Prism
  Assistant 0.5.8).  Update each BOND with `bond_update_0.scr`, see Migration Guide
* BOND name (BOND firmware 0.4.0): each BOND stores a name (1 to 15 characters,
  `A-Z a-z 0-9 _ - .`, default `EXAMPLE`) with its board config, and shows it on the bottom
  display line at boot.  `hwdrv_A4401_BOND` takes `{"hdr_def": <file>, "name": <name>}` and only
  uses the BONDs with that name, `BOND_ALL` uses every BOND.  `bond_progfresh_0.scr` and
  `bond_config_0.scr` write the name in their driver arguments, `bond_update_0.scr` updates the
  BONDs named in its `BondName` field (or `BOND_ALL`).  `bond_config_set` takes the name (CLI
  `--name`).  See :ref:`prism_bond:BOND Name`.  The Prism Assistant asks for a BOND naming
  scheme (Prism Assistant 0.5.9).  Update each BOND with `bond_update_0.scr`, see Migration Guide
* BOND firmware 0.4.1: the first call from Prism after a good setup shows the BOND name on the
  top display line, in place of `SETUP:COMPLETE`.  Update each BOND with `bond_update_0.scr`
* `bond_config_0.scr`: the operator types the BOND name to write in the `BondName` field, it was
  always `EXAMPLE` (Prism Assistant 0.6.4)
* `prism_dev.py --sub KEY=VALUE` gives a script sub its value, instead of its default
* `prism_dev.py` logs a warning when the drivers find more than one channel, it only runs
  channel 0 (the first device by USB path)
* Script linter: warns about an ``items`` list with only one item, use a SETUP and a TEARDOWN
  item, see :ref:`_development:Script Lint`
* BOND driver copy: your test programs use your own copy of the BOND driver, in a folder beside
  `public/prism/drivers/A4401_BOND`, so you can change it for your product, and a change to
  Sistemi's BOND driver can't break them.  Take Sistemi's BOND commits into your copy one at a
  time, see :ref:`prism_bond:Your Copy of the BOND Driver`.  The Prism Assistant tells you to
  make the copy (Prism Assistant 0.5.6)
* BOND header ADCs have an input impedance of about 100k: a DUT node they measure needs a source
  impedance of less than 10k, otherwise a voltage buffer on the Pogo board, see
  :ref:`_coverage:ADC Source Impedance`.  The Prism Assistant checks this when it plans test
  coverage and Pogo boards (Prism Assistant 0.5.7)
* `ctx.record.measurement()`: an int value with a float `min`/`max` is checked as a float,
  instead of failing with `INTERNAL_ERROR`
* `prism_dev.py` exits with 1 when the result is not PASS (or `--result-scan` finds duplicate
  keys), so it can be used in CI, and `prism_result_scan.py` exits with 1 on duplicate keys.
  The module teardown, the result file, and each driver's `jig_reset` and `close` now also run
  when test code raises or the run is stopped with Ctrl-C
* `ble_listener` 0.3.0: devices are kept per address, and `is_uid_present()` takes `since=` (only
  devices seen at or after a time) and `address=` (only that device), as a UUID is usually the
  same for every unit and the listener is shared by all channels.  The `prod_v0` BLE example
  uses `since=`, and its item timeout (30 s) now covers its 20 s poll
* Lente in the cloud: steps for a WireGuard VPN, backups, and upgrading a Lente that is already in
  the cloud, see :doc:`Lente in the Cloud <lente_cloud>`.  If you followed that page before, check
  its database step: your Postgres port must not be open to other computers
* The Prism Assistant's `migrate_version` prompt also covers the backup, station enrolment, a cloud
  Lente, the drivers changed in your fork and the tests of the repo, and `plan_deployment`
  follows the :doc:`Installation Guide <install_guide>` (Prism Assistant 0.6.1)
* The Prism Assistant helps more when you merge Sistemi's updates into your fork: it can read
  Sistemi's newest docs before the merge, and warns when your version comes from Sistemi's tags or your
  branch misses commits of your own `origin` (Prism Assistant 0.6.2)
* `nrfprog` and `stlinkv3mods` stop the programmer tool after `timeout_s` (default 60 s), the
  call returns return code 124.  A hung `nrfjprog` or `STM32_Programmer_CLI` held the channel

Bug fixes,

* [BUGFIX] `prism_dev.py` result record: a SKIP or DISABLED item replaced a PASS result while
  the script ran, and a later item replaced a `TIMEOUT` or `INTERNAL_ERROR`.  The result now
  keeps the first failing state, a record with no items fails, and the RUID is no longer
  changed when the result is written, so a label printed during the test matches the record
* [BUGFIX] `prism_dev.py`: with `fail_fast`, a SKIP item ended the run, and an
  `INTERNAL_ERROR` or `TIMEOUT` item did not stop later modules.  The enabled items that did not
  run are now recorded as INC, an item that returns without `item_end()`, or calls
  `item_end([])`, as `INTERNAL_ERROR`, and `self.add_key()` in an item works
* [BUGFIX] `prism_subs.py` replaced parts of longer names (`%%Lot` in `%%LotNumber`), did not
  escape quotes or backslashes in the values, and accepted a `num` value that is not a number.
  `prism_dev.py` now stops with an error for such a value instead of crashing
* [BUGFIX] The `pre-commit` hook failed with no message when there is no release tag, it now
  says so.  `prism_dev.py`: drivers with a `slot` field were not sorted by slot when the first
  driver was slot 0
* [BUGFIX] `brother_ql`: a label the printer did not print (cover open, no media, no
  confirmation) was reported as printed.  `brother_ql_print.py` now exits with 2 when the
  printer reports an error and 3 when it does not confirm the print, and the print fails.  A
  print helper that timed out (cover open) was left running, holding the printer, and printed
  its label later, it is now stopped
* [BUGFIX] `stlinkv3mods`: `sn=` was passed outside the connect option, where
  `STM32_Programmer_CLI` ignores it and uses the first probe found, so on a station with more
  than one probe a channel could program another channel's DUT.  It is now in the connect
  option (`-c port=SWD sn=<serial>`), and the serial keeps its leading zeros, the CLI needs them.
  A connect option given as one string is refused, see Migration Guide
* [BUGFIX] Channel order by USB path sorted port 10 before port 2 (`teensy4`, `A4401_BOND`,
  `nrfprog`, `stlinkv3mods`, `segger`, `scanners`), see Migration Guide
* [BUGFIX] BOND firmware 0.2.4: after `iox_vbat_en(False)`, `vbat_set` failed with
  `set vbat beyond tolerance limit` (the battery emulator was off, VBAT read ~200 mV), and
  it stayed off in every later test, as BOND `reset` did not enable it again.  `reset` (start
  and end of each test) now enables the battery emulator again, and `vbat_set` with it disabled
  returns `VBAT not enabled, iox_vbat_en(True)`.  Use `iox_vbat_con` to turn VBAT on and off at
  the DUT, the battery emulator is enabled at BOND power up.  The Prism Assistant writes VBAT
  tests this way, and its review flags `iox_vbat_en` in test code (Prism Assistant 0.5.5).
  Update each BOND with `bond_update_0.scr`
* [BUGFIX] BOND firmware 0.2.3: after `vdut_en(False)` then `vdut_en(True)`, VDUT stayed at 5 V
  and `vdut_set` did not change it until `vdut_reset`.  `vdut_en(True)` now re-initializes the
  VDUT supply (TPS55289), VDUT is then 5 V until `vdut_set`.  `vdut_set` with VDUT disabled
  returns `VDUT not enabled` (was `TPS55289 i2c write`).  Use `vdut_con` to turn VDUT on and
  off at the DUT, the VDUT supply is enabled at BOND power up and stays enabled
* [BUGFIX] BOND firmware 0.2.2: the CYPD3176 (USB-PD) registers read 0, except its ID.  The
  firmware sent one byte of the 16-bit register address, and wrote a stray byte after each read
* [BUGFIX] BOND_v0 example: `P1100_ADC_check` and `P1300_ADC` passed whatever the measurement,
  the firmware update items could leave the shared lock held when stopped, and the teardown
  did not turn the self test load off.  teensy4_v0 had the same lock bug.
* [BUGFIX] BOND_v0 example: `bond_update_0.scr` could not update a BOND running another
  firmware version, as its driver refused that BOND.  It now uses `hwdrv_A4401_BOND_update`, which
  accepts any firmware version and needs no Pogo board or closed jig.  After the update the BOND is
  found again by its USB port, and must pass the full driver init with the new version.
* [BUGFIX] BOND firmware 0.2.1: the display stayed blank when BOND setup failed on its supplies,
  because setup waited for VSYS to be exactly 6.00 V before it started the display.  Setup now
  waits only for VSYS to be on (USB-PD negotiated), starts the display, then checks each supply.
  A failing supply and its reading are shown on the display, for example `voltage V6V 5781`, and
  `setup fail code` moved to its own line.  V6V passes from 5.60 to 6.15 V, as some BONDs set
  VSYS lower than 6 V.
* [BUGFIX] Station Manager user sync (`SYNCUSERS`) failed on Prism, and sent every user instead of
  only `SERVERSYNC` users
* [BUGFIX] Stations with `auto_sync_scripts` off were treated as on by Lente
* [BUGFIX] Auto script sync could start more than one sync for a station, and its timer
  was not reset
* [BUGFIX] Auto script sync did not try a station again after a failed sync, and synced a
  downstream Lente only once until it was restarted
* [BUGFIX] Script sync to a downstream Lente that uses the proxy's address failed
* [BUGFIX] Lente to upstream Lente result uploads used the wrong password
* [BUGFIX] Prism and Lente were slow to exit on shutdown
* [BUGFIX] After a test item timeout, the teardown item's waits and prompts were skipped and it
  was recorded as an error
* [BUGFIX] Exit Script Runner > Abort-All, and stopping Prism, skipped the teardown item and
  wrote no result.  Prism now waits for the teardown, and the teardown item is no longer cut
  short by the abort.
* [BUGFIX] With `use_https`, script sync from Lente failed
* [BUGFIX] Script and user syncs could interrupt a station's test runner once the operator
  logged out.  Syncs now wait until the Script Runner is exited.
* [BUGFIX] Auto script sync could restart a station a user had just logged in to, logging them
  out.  Prism now refuses a script sync while a user is logged in.
* [BUGFIX] Logging out of Prism left the Script Runner loaded, which blocked syncs.  Logging out
  now exits the Script Runner, once any running tests finish.
* [BUGFIX] Prism logged out an operator who was watching a long test.  The idle timeout now starts
  when the test ends.
* [BUGFIX] Prism allowed a second user to log in from another browser
* [BUGFIX] A Prism browser closed without logging out blocked other browsers from logging in
  until the idle timeout.  Closing the browser now logs out, and a login can take over the
  other browser's session.
* [BUGFIX] Prism, Lente and scripts versions showed the number of the previous commit.
  Prism and Lente logs now include the commit hash.
* [BUGFIX] With manifest checking on, a file missing from `public/prism` stopped Prism from
  starting, instead of failing the check.  See :ref:`Manifest Checking <_security:Manifest Checking>`.
* [BUGFIX] Lente Result Analytics charts kept showing the previous results when the filters were
  not valid, or the results database could not be read
* [BUGFIX] The `brother_ql` driver was always shared, even without `{"shared": true}`, and
  when shared did not report finding more than one printer
* [BUGFIX] `prism_dev.py` accepted a shared driver (0 channels) with no driver items, which Prism
  rejects
* [BUGFIX] `teensy4_Update_0.scr` looked for the updated Teensy4 by the longest matching
  device path, which could pick a neighbouring USB port, or fail when the `ttyACM` number changed
  (for example `ttyACM10` to `ttyACM9`).  It now finds the Teensy4 on the same USB port.
* [BUGFIX] The BOND example teardown (`BOND990_TEARDOWN`) only switched off VDUT, VBAT and the
  self test load, it now calls `reset()`, which also sets the header DACs to 0V and the GPOs idle
* [BUGFIX] `prism_dev.py` cut test item bullets at 50 characters, Prism at 60, so a long
  measurement bullet lost its PASS/FAIL in `prism_dev.py` only
* [BUGFIX] `A4401_BOND` and `teensy4` calls waited forever for a board that stayed on USB but
  stopped answering.  A call now times out (BOND 20 s, Teensy4 10 s), and the board's port is
  closed until the script is loaded again
* [BUGFIX] A BOND header definition file with a header or pin number listed twice silently
  dropped the earlier entry, it is now an error
* [BUGFIX] `A4401_BOND_cli.py` and `Teensy4_cli.py` without a command reported success
* [BUGFIX] A BOND or Teensy4 running another firmware version than its driver was only reported
  as `no BOND found` (or one channel fewer).  An error notice now names the port, the firmware
  version and the version the driver needs
* [BUGFIX] Loading a BOND or Teensy4 script opened the ports of BONDs and Teensy4s that another
  program was testing with, and the two read each other's answers.  The `A4401_BOND` and `teensy4`
  drivers now lock their port, and skip a port in use, see
  :ref:`prism_drivers:Teensy Ports in Use`
* [BUGFIX] `teensy4_Update_0.scr` left the Teensy4's port open after the update
* [BUGFIX] `A4401_BOND` and `teensy4`: when Prism stopped a test item during a call (item timeout,
  Abort-All), every later call returned the answer of the call before it, with `success` True, also
  for the next DUT, until the script was loaded again.  See Migration Guide
* [BUGFIX] `A4401_BOND` and `teensy4`: after a call with an argument that can't be sent (out of
  range, `None`, text for a number) the board took the start of the next call as the argument, and
  that call, for example the teardown's `reset()`, was lost
* [BUGFIX] `A4401_BOND` and `teensy4`: loading a script waited forever on a Teensy whose sketch
  prints text all the time
* [BUGFIX] `hwdrv_A4401_BOND` with `JIG_CLOSE_GPIO = None` waited forever for the jig to close
* [BUGFIX] `A4401_BOND_cli.py vdut_get_fault` never showed a latched fault, as the CLI reset BOND
  first
* [BUGFIX] `brother_ql`: two printers printing at the same time could print each other's label
* [BUGFIX] BOND_v0 and teensy4_v0 examples: `PROG020_program` and `UPD010_update` waited forever
  when there was no Teensy bootloader.  The loader is now stopped after 60 s and 20 s, and the
  items have a longer `timeout`
* [BUGFIX] BOND_v0 and teensy4_v0 examples: after Abort-All, `UPD010_update` still updated the
  boards that waited for their turn
* [BUGFIX] Script linter: an item that ends in the `try` or `except`, with a `finally` that only
  cleans up, was refused with `can return without item_end()`.  A script without a `config` section
  crashed the linter, it now reports the missing section
* Script linter: a test module that imports a ``public.`` module that does not exist, for example a
  library removed from your fork, is an error, see :ref:`_development:Script Lint`
* [BUGFIX] `prism_dev.py` ran a module that is disabled with `"enable": false` in its `options`, and
  crashed when a test has no `options`, or when the text typed at a button prompt is not a number.
  That text now counts as a timeout, like a number out of range
* [BUGFIX] `ctx.record.blob()`: a `name` key in the blob replaced the blob's name, and passed the
  checks for a duplicate or too long name.  See Migration Guide
* [BUGFIX] prod_v0 example: a failed test played the pass sound, and `TST120_blob_xy` passed when its
  measurement failed.  See Migration Guide
* [BUGFIX] prod_v0 example, `prod_2.scr`: `Lot` accepted more than five digits, and the location
  `buffalo` was misspelled
* [BUGFIX] `prism.sh` and `lente.sh`: `update` stopped the running container when the `docker pull`
  failed, for example without a network.  It now stops with an error, and Prism/Lente keeps running
* [BUGFIX] `prism.sh` and `lente.sh`: flags after the command were ignored, for example
  `./lente.sh update -i <image>`.  A short flag without its value, `./lente.sh -i`, waited forever
* [BUGFIX] `git_pull_watcher.sh`: after a power cut or crash during a `git pull`, every later pull
  was refused.  Restart the watcher after you update the scripts
* [BUGFIX] `check_exposed.sh --server`: on a computer without the `timeout` command, for example a
  Mac, ports 6595 and 5432 were reported as closed without a check.  See Migration Guide
* [BUGFIX] `check_exposed.sh` without `--insecure` or `--resolve` failed every check on a Mac
* [BUGFIX] `udev-install-usbusers.sh` was not executable
* [BUGFIX] The Prism Assistant could read the proxy's Postgres password and certificate keys, the
  GitHub runner's private key, and copies of refused files, such as `settings.json.bak` and
  `key.pem.old`.  It could also read a `public/settings.json` that is a link to a file with another
  name (Prism Assistant 0.6.3)
* [BUGFIX] `public/actions-runner` was not in `.gitignore`, so the GitHub runner's private key could
  be committed.  See Migration Guide


Migration Guide
---------------

* The `prism_play` driver is removed, use the `rest` driver, see :ref:`prism_drivers:rest`.
  `prism_play_cli.py` is replaced by `prism_rest_cli.py`.
* `prism.sh` and `lente.sh`: the flags `-n` (instance number) and `-b` (bridge network) are removed,
  and are now refused as an unknown option.  One Prism per computer is supported.  `stop` and
  `update` don't stop a container that was started with `-n`, for example `prism2`.  Stop it with
  ``docker update --restart=no prism2``, then ``docker stop prism2`` and ``docker rm prism2``.
* `prism.sh` and `lente.sh` now remember their options.  Give all of them once with the new scripts,
  for example ``./prism.sh --server=192.168.0.10 --restart=always start``, also ``--image=`` if the
  computer is held at a version.  Leaving out ``--image=`` no longer goes back to `latest`, use
  ``--image=latest``.
* Do this `start` once on every Prism, and on every Lente that is not the root.  It gives them access to
  Docker, without it they can't be updated from the Station Manager, see
  :ref:`Update From the Station Manager <image-update>`.
* This update is the last one by hand on every computer.  Update the root Lente first, then the downstream
  Lentes, then the Prisms, see :ref:`Moving to Station Enrolment <migrate-enrolment>`.  After it only the root
  Lente is updated by hand.
* A station with another `site_key` than its Lente gets no actions from the Station Manager any more, also not
  `Restart` or `Get Log`.  The Station Manager shows it as `Mismatch`.  Correct its `settings.json`.
* `prism_dev.py` and `prism_result_scan.py` now exit with 1 on a failed result or duplicate
  keys, a CI job that ran them now fails on a failing test.
* `ctx.record.blob(name, blob)`: a blob with its own `name` key is now stored with the name
  `<module>.<item>.<name>`, like every other blob, and its own `name` is not stored.  Rename that key
  in your test code to keep its value, and change any query that looks for the old name.
* If you ran `check_exposed.sh --server` on a computer without the `timeout` command, for example a
  Mac, run it again with the new version.  Its PASS for ports 6595 and 5432 meant nothing.
* If you use the GitHub runner, check that its private key was not committed.  In your scripts repo run
  ``git log --all --oneline -- public/actions-runner``.  If it lists a commit, the key is in the repo's
  history, also when `git ls-files public/actions-runner` lists nothing now.  Then,

  #. On GitHub, in the repo the runner is registered with, remove the runner (`Settings`, `Actions`,
     `Runners`).  Its key then no longer works.
  #. Run ``git rm -r -q --cached public/actions-runner``, commit and push.  This keeps the files on
     your computer.  Other clones, such as Lente's, lose the folder at their next `git pull`.
  #. Set up the runner again in an empty `public/actions-runner` folder, see
     `public/prism/drivers/rest/README_github_prism_ci.md`.

* Test code copied from the prod_v0 example (`tst00xx.py`): in `TST990_TEARDOWN`, call
  `play_sound(True)` for a pass and `play_sound(False)` for a fail, `play_sound("fail")` plays the
  pass sound.  In an item copied from `TST120_blob_xy`, end with `self.item_end(_result)`, the item
  passed when its measurement failed.
* `stlinkv3mods`: the probe serial number (`unique_id`, `serial_num`, recorded as `stlink_sn`
  in the example) keeps its leading zeros, it no longer matches records made before.  Pass
  `cli_cmd()` each part of the connect option as its own string, `["-c", "port=SWD"]`, a
  `"-c port=SWD"` string is refused.
* Channels ordered by USB path (`teensy4`, `A4401_BOND`, `nrfprog`, `stlinkv3mods`, `segger`,
  `scanners`) compare port numbers as numbers.  A station with a device on USB port 10 or
  higher, or on bus `usb10` or higher, can get new channel numbers, check the jig labels.
  Devices on different host controllers keep their order.
* BOND firmware 0.3.1: update each BOND with `bond_update_0.scr`, the driver refuses a BOND
  running 0.3.0.  Take the BOND commit into your copy of the BOND driver, see
  :ref:`prism_bond:Your Copy of the BOND Driver`.  A DUT that draws more than ~1.5 A from VDUT,
  or more than the limit for 50 ms, now has VDUT disconnected.
* BOND firmware 0.4.0 (BOND name): update each BOND with `bond_update_0.scr`, type `EXAMPLE`
  (or `BOND_ALL`) in `BondName`, a BOND before 0.4.0 has no name and counts as `EXAMPLE`.  It
  keeps its board config and is named `EXAMPLE`.  Pick a BOND naming scheme, one name per kind of
  jig, name each BOND with `bond_config_0.scr` (type the name in `BondName`).  Change the
  `hwdrv_A4401_BOND` driver argument in your scripts from the header definition file path to
  `{"hdr_def": <path>, "name": <BOND name>}`, the path alone fails to load.  Take the BOND
  commit into your copy of the BOND driver.
* BOND firmware 0.4.1: update each BOND with `bond_update_0.scr`, the driver refuses a BOND
  running 0.4.0.
* Take the serial port lock commit into your copies of the BOND and Teensy4 drivers, a copy
  without it can still disturb a running test.  In a copy of `teensy4_P00xx.py`, also take the
  `UPD020_verify` and `PROG030_verify` changes, otherwise the Teensy4 can be reported as in use
  after an update.
* Take the commit "BOND, Teensy4, brother_ql: driver and update fixes" into your copies of the BOND,
  Teensy4 and `brother_ql` drivers.  A copy of the BOND or Teensy4 driver without it can record the
  measurements of one call as the result of another, after a test item timed out or was aborted.
  The firmware does not change.
* In a copy of `bond_P00xx.py` or `teensy4_P00xx.py`, take the `PROG020_program` and `UPD010_update`
  changes together with the item `timeout` in the `.scr` files (90 and 180 seconds).  Without the
  `timeout` the item times out after 10 s, while it is still programming.
* A BOND header definition file (`pogo_hdr_definition._json`) with a header or pin number listed
  twice now fails the script `Validate`, remove the extra entry.
* Every station must be enrolled, see :ref:`Moving to Station Enrolment <migrate-enrolment>`.
* `manifest_pw` is no longer used and can be removed from `settings.json`.
* Copy the updated `hooks/pre-commit` into your scripts repo's `.git/hooks`, see
  :doc:`Development <_development>`.
* `site_key` must be set in `settings.json`, the same on every computer.  It replaces
  `result_encrypt_pw`, which can be removed.  Travellers, manifests and encrypted results made
  by earlier versions can't be read, so travellers must be recreated.
  See :ref:`settings.json <deploy-settings-file>`.
* License files (`public/sistemi.lic`) from earlier versions are no longer accepted.
  Contact Sistemi for a new license file.
* Vendor programming tools (Nordic `nrfjprog`, ST `STM32CubeProgrammer`) are no longer included
  in `public/prism/drivers`.  They will be installed on the host computer.
* With `"demo": false` the demo `@here.com` users are deactivated at startup, see
  :ref:`Demo Users and the First Admin <first-admin>`.
* Prism no longer has a self sign up page, accounts are created by an Admin.
* With `use_https`, a Lente and the Prisms directly below it need the same `public/cert.pem`.  A Prism gets
  `public/key.pem` from its Lente.  An upstream Lente needs a certificate from a public certificate authority.
  See :ref:`HTTPS <https>`.
* Scripts using the `brother_ql` driver without `{"shared": true}` now get one printer per
  channel, and the number of printers must match the other drivers' number of channels.  Add
  `{"shared": true}` to keep one shared printer.  Get the printer with
  `get_drivers(self.chan, type=...)`, as in the `brother_v0` example.
* The same applies to the `agilent_dso_usb_1` driver: add `{"shared": true}` to keep one
  shared scope, and get it with `get_drivers(self.chan, type=...)`, as in the `dso_v0` example.
* The example test items were renamed.  A script of yours that uses an example module directly
  (for example `public.prism.scripts.example.BOND_v0.bond_P00xx`) must use the new item ids, see
  the example's `.scr` files, and `prism_dev.py --lint` lists the old ones.  Copies of the
  examples in your own folders are not affected.


.. _migrate-enrolment:

Moving to Station Enrolment
~~~~~~~~~~~~~~~~~~~~~~~~~~~

`prism_lente_pw` and `lente_lente_pw` are no longer used.  Each station is enrolled instead, see
:ref:`Station Enrolment <station-enrolment>`.  Upgrade every Lente and station of a site at the
same time, versions before and after this change don't work together.

#. Prepare to go back.  Keep a copy of each `settings.json`, write down the `scripts` commit of
   each Lente, and on every computer give the image in use a second name.  Without it `update`
   replaces the `latest` image, and the old one may not be on Docker Hub.  `docker ps` shows the
   image in use, for example,

   ::

       docker tag sistemicorp/prismng:latest sistemicorp/prismng:before-enrol
       docker tag sistemicorp/lente:latest sistemicorp/lente:before-enrol

#. Make sure that somebody can log in after the upgrade.  With ``"demo": false`` the `@here.com` users
   don't work, and a Prism that has only those has nobody who can log in.  On each Lente check that,

   * you have your own account with `ADMIN` and `Active`, if not make it now, see
     :ref:`Demo Users and the First Admin <first-admin>`
   * your account and the operators' accounts have the role `Sync Users`.  Lente only sends those to the
     stations, and an account made before may not have it

#. Decide if any Prism computer gets a new name, and rename it before it is enrolled, see
   :ref:`Prism Computer Names <prism-computer-names>`.  A computer renamed later must be enrolled
   again.
#. Let the stations send their staged results to Lente, `public/result/prism/stage` is then empty.
   Results made during the upgrade stay on the station, and are sent after it is enrolled.
#. Stop each Lente and back it up, see :ref:`Back Up Lente <install_guide:7. Back Up Lente>`.  The new Lente
   changes the results database when it first starts.
#. Upgrade the top Lente first, then each downstream Lente.  For a Lente behind the proxy update
   `scripts` too, then run `./proxy.sh update`, `./proxy.sh stop` and `./proxy.sh start`, and
   check it with `./check_exposed.sh`.
#. Enrol each downstream Lente with its upstream Lente.
#. Upgrade each Prism and browser station, and enrol it with its own Lente.  On a Prism, either

   * get the new `prism.sh` from Lente, the one on the station can't enrol, then enrol and start.
     Run these in the `public` folder of the station.  With `use_https` the first one is
     ``curl -k -O https://192.168.0.10:6595/prism.sh``,

     ::

         curl -O http://192.168.0.10:6595/prism.sh
         ./prism.sh --server=192.168.0.10 update
         ./prism.sh --server=192.168.0.10 enroll
         ./prism.sh --server=192.168.0.10 --restart=always start

   * or start the new image, log in as `ADMIN`, and enter the code on the page `Admin`, `Lente`.
     This needs an account on the Prism that is not a demo user

#. In the Lente `Station Manager` select the stations, and press `Sync Users`.  It takes up to 20 seconds.
   Then log in to each Prism with your own account.
#. Enrol each headless Prism with the Prism GUI first, see
   :ref:`Headless Mode <headless-enrol>`.
#. Remove `prism_lente_pw` and `lente_lente_pw` from every `settings.json`.
#. Check each Lente's `Station Manager`: every station is Active under `Station Credentials`, and is
   in the station list with a recent `Last Ping`.  On each station `public/result/prism/stage` is
   empty again.
#. Back up `public/stations.sqlite` and `public/.env` of each Lente.

To go back, do this for every Lente and station, a mix of versions doesn't work,

#. Stop Lente and Prism.
#. On each Lente restore the results database from the backup, see :ref:`Going Back <going-back>`.
#. On each Lente check out the `scripts` commit you wrote down.  Then put back the copies of
   `settings.json` on every computer, and the other Lente files from the backup.
#. Start with the old image, for example ``--image=sistemicorp/prismng:before-enrol``.  For a Lente
   behind the proxy set ``LENTE_IMAGE`` in `public/proxy/.env`.  Don't run `update`, the name is
   only on this computer.
#. Sync the scripts to the stations.


*********
Ver 0.8.x
*********

This is the first version where this type of information will be tracked.

The major features released in `0.8` are,

* support for OPCUA, which is a Manufacturing Execution System (MES)
  to facilitate the monitoring of the Prism/Lente deployment by other OPCUA tools.
* Docker Image OS uses Ubuntu 24.04.
* Update to Python 3.12 for development and Docker Image.

In addition new features have been added to make it easier to debug deployment issues, get logs, and
otherwise monitor the system.


Prism
-----

0.8.37
~~~~~~

* [BUGFIX] Fix/improve getting self IP address (implemented in 0.7.52)
* Support for OPC UA, see :ref:`OPCUA <mes-integration>`
* Test portal layout supports up to 8 test channels (jigs per Prism PC) (implemented in 0.7.43)
* Index page shows time and date (implemented in 0.7.56)
* Auto config test on startup, see :ref:`settings.json <deploy-settings-file>` (implemented in 0.7.64)
* Test Portal layout includes script Info section in title bar
* Health Checks, see :ref:`Health Checks <health-checks>`
* [BUGFIX] Text entry box entry was incorrect when user timeout occurred (fixed in 0.7.73)


Lente
-----

0.8.21
~~~~~~

* [BUGFIX] Fix/improve getting self IP address
* Support for OPC UA, see :ref:`OPCUA <mes-integration>`
* Station Management portal can remotely,

  * request Prism Log (implemented in 0.7.48)
  * reboot Prism computer (implemented in 0.7.66)


Migration Guide
---------------

* None


*********
Ver 0.7.x
*********

Prism/Lente version 0.7.x are deprecated and no longer supported.  However the images are still available on Docker Hub
and can be used via the helper scripts `prism.sh/lente.sh`.


Prism
-----

0.7.40
~~~~~~

* the last build


Lente
-----

0.7.28
~~~~~~

* the last build