BOND
####

BOND (Bed of Nails Design) is Sistemi's open source PCBA tester.  It is a Teensy 4.1 based jig
controller with four headers of configurable analog and digital pins, a DUT power supply, a
battery emulator, and pass/fail LEDs.  You design a Pogo board, with the spring probes for
your DUT, that plugs into the BOND headers.

* Product brief: `public/prism/drivers/A4401_BOND/a4402-SPC_ProductBrief_01.pdf`
* Schematic: `public/prism/drivers/A4401_BOND/a4402-SCH_05.pdf`
* Driver developer guide: `public/prism/drivers/A4401_BOND/README.md`
* Example scripts and test code: `public/prism/scripts/example/BOND_v0`
* Pogo board template: `a5800-BONDPogo <https://github.com/sistemicorp/a5800-BONDPogo>`_,
  see `Designing the Pogo Board`_

Getting Started
***************

#. Program the BOND firmware into a new BOND with the example script `bond_progfresh_0.scr`.
   Only one BOND may be plugged in while programming.  A new Teensy that still runs its factory
   sketch may not enter the bootloader by itself: when the loader waits, press the Teensy's
   program button.  After a Teensy memory wipe (program button held 15 s) the Teensy is not on
   USB until its program button is pressed once, press it before running the script.
#. The script then asks which parts are fitted on this BOND, as BONDs can be built with
   different parts: the current sense resistors R50 (VDUT) and R27 (VBAT), 200 or 50 mOhm, and
   the battery emulator.  Check the board or its BOM.  BOND stores the answers as its board
   config, keeps it across firmware updates, and uses it in its power up self test.  To change it
   later, run `bond_config_0.scr`.  See :ref:`prism_bond:BOND Board Config`.
#. The script also writes the BOND name, from its driver arguments (`EXAMPLE` in the example
   scripts).  Your scripts only use BONDs with the name they give, so pick a naming scheme first,
   see :ref:`prism_bond:BOND Name`.
#. Power up BOND from a USB-PD supply, on BOND's USB-PD connector, as well as the Teensy USB
   to the computer.  The display shows each setup step.  When setup fails, the display shows
   the step and the failing supply or part, for example `voltage V6V 5781` (the 6 V supply reads
   5781 mV), the RED LED is on and the Teensy LED blinks the fail code.
#. **USB-PD not connected** is a common mistake at bring up.  With only the Teensy USB connected,
   the display stays blank (it can't be used until USB-PD powers BOND) and the Teensy LED blinks
   quickly while BOND waits for USB-PD.  After about 40 s BOND stops waiting and fails setup
   (fail code 6, supply), and it does not retry: connect USB-PD, then restart BOND by
   unplugging and plugging in the Teensy USB.  A blank display with a blinking Teensy LED means
   check the USB-PD supply and its cable first.
#. With no Pogo board or DUT connected, run the self test script `bond_selftest_0.scr`.
   It checks the BOND supplies, the header ADCs against the 2.5V reference, the battery
   emulator and the DUT supply.
#. Copy the BOND driver to your own folder beside it, for example
   `public/prism/drivers/A4401_BOND_myco`, see `Your Copy of the BOND Driver`_.
#. Copy the example folder to your product, for example
   `public/prism/scripts/myproduct/BLT`, point it at your driver copy, and change the scripts
   and test code, see the example's `README.md`.  The `BOND` test items are examples, add your own tests named for your stage, for example
   `BLT100_voltage`, see :ref:`_prodplan:Test Items`.

`bond_update_0.scr` updates the firmware of a BOND that is already programmed, with any
firmware version, to the firmware in the example's `assets` folder.  The operator types the name of
the BONDs to update in the `BondName` field (a script substitution), only those BONDs are
updated, `BOND_ALL` updates every BOND.  A BOND with firmware before 0.4.0 has no name, it
counts as `EXAMPLE`.  With `prism_dev.py`, give the name with `--sub BondName=<name>`.
`prism_dev.py` only runs channel 0 (the first BOND by USB path), so with more than one BOND
attached run it once per BOND name.  A BOND running another version than the BOND driver is refused by the other scripts, with an error notice such as
`BOND /dev/ttyACM2 runs firmware 0.2.0, the driver needs 0.3.0`, so update it first.  No Pogo board
is needed and the jig does not need to be closed.  The item `UPD020_verify` passes only when the
BOND runs the new firmware.  Run it only once per Prism start, as the BOND's USB port can change
after the update.  The Arduino IDE must be closed while Prism uses BOND.


BOND Board Config
=================

Each BOND stores the parts fitted on it, its board config, and its power up self test uses it.

* `bond_progfresh_0.scr` asks for it when a BOND is programmed, `bond_config_0.scr` asks again
  for a BOND that is already programmed.  Both reboot BOND and check that its self test passes.
  `bond_config_0.scr` needs a BOND with the driver's firmware version, update an older one first
  with `bond_update_0.scr`, it keeps the board config.
* A BOND without a board config, for example one programmed before the board config existed,
  gets the default at its next boot: 200 mOhm current sense resistors and the battery emulator
  fitted.  Those BONDs run as before.
* A wrong board config fails the self test, the display shows `SELFTEST:check config` or
  `BATTEM:check config`.  Run `bond_config_0.scr`.
* Without the battery emulator, BOND does not test it, and the VBAT functions return the error
  `battery emulator not fitted`.  Don't plan VBAT tests for such a BOND.
* Jig check (BOND firmware 0.3.1): the power up self test connects VDUT and VBAT, which a Pogo
  board may wire to the DUT.  With the jig check on, a jig that is closed at power up shows
  `SETUP:OPEN JIG`, and BOND waits up to 30 s for it to open before the self test.  Still
  closed, setup fails (`setup_fail_code` 4096): open the jig and restart BOND.  It is off by
  default, set it with the BOND CLI `bond_config_jig_set --jig-check <0|1|2>`: 1 when the jig
  switch (BUTTON1) reads 1 with the jig closed, 2 when it reads 0 with the jig closed.  Check
  with the BOND CLI `read_gpio --pin-number 6`, jig open and closed, first.  The wrong value treats
  an open jig as closed: `SETUP:OPEN JIG` with the jig open.  While BOND waits it does not answer,
  a script loaded then fails with `no BOND found`: wait for BOND's display, load it again.
* The self test also calibrates the current measurement of VDUT and VBAT on its 200 Ohm load, as
  the board layout adds to the 50 mOhm sense resistors.  `bond_update_0.scr` and
  `bond_config_0.scr` record the calibrated values.
* The board config holds the BOND name, see `BOND Name`_.


BOND Name
=========

Each BOND stores a name (BOND firmware 0.4.0) with its board config.  A script only uses the
BONDs with the name in its driver arguments, so BONDs of different stations, or of different
kinds of jig, can be on the same computer, and a script never takes over a BOND of another jig.

* 1 to 15 characters, `A-Z a-z 0-9 _ - .`, a longer name, or other characters, is refused.
* `BOND_ALL` is never a BOND's name.  In a script it means every attached BOND, whatever its
  name, for example to self test (`bond_selftest_0.scr`) or update (`bond_update_0.scr`) all
  BONDs at once.
* BOND shows its name on the bottom line of its display at boot, until the first call from
  Prism.  After a good setup the top line shows `SETUP:COMPLETE`, the first call from Prism
  replaces it with the name, which then stays on the top line (BOND firmware 0.4.1).
* A BOND with no name set (new, or updated from a firmware before 0.4.0) is `EXAMPLE`.  The
  example scripts use `EXAMPLE`.
* `bond_progfresh_0.scr` and `bond_config_0.scr` write the name in their driver arguments with
  the board config, `{"name": "EXAMPLE"}`.  In your copies, set your name.
* Pick a naming scheme before naming BONDs, especially with more than one kind of BOND based
  jig: one name per kind of jig (or per product and test stage), for example `P1150-BLT` and
  `P1150-FAT`.  The scripts of a jig give its name, and a BOND moved to another jig is renamed
  with `bond_config_0.scr`.
* The script of a jig gives the name with the header definition file, see
  `Header Definition File`_.  When no BOND has the name, the error notice lists the names found,
  for example `no BOND named P1150-BLT found, found BONDs named EXAMPLE`.
* A BOND in use by another script or program is skipped, its name can't be read.  When no BOND is
  left, the notice lists the ports in use, see
  :ref:`prism_drivers:Teensy Ports in Use`.
* The BOND CLI shows the name with `bond_config_get`, and sets it with `bond_config_set --name`.


Your Copy of the BOND Driver
============================

Your test programs use your own copy of the BOND driver, in a folder beside Sistemi's
`public/prism/drivers/A4401_BOND`, never that folder itself.

* You can change your copy, the Python driver or the firmware, for your product.
* A change to Sistemi's BOND driver can break your test programs, for example a changed method
  or a new firmware version that needs every BOND updated.  When you merge Sistemi's `scripts`
  repo into your fork, only `A4401_BOND` changes, your copy does not.  You take the BOND
  changes you want into your copy, one commit at a time, when you are ready to test them.

Make the copy, from the `scripts` folder, with your own name for it,

.. code-block:: bash

    cp -r public/prism/drivers/A4401_BOND public/prism/drivers/A4401_BOND_myco
    rm -rf public/prism/drivers/A4401_BOND_myco/__pycache__
    sed -i 's/public\.prism\.drivers\.A4401_BOND\./public.prism.drivers.A4401_BOND_myco./g' \
        public/prism/drivers/A4401_BOND_myco/*.py
    git add public/prism/drivers/A4401_BOND_myco
    git commit -m "BOND driver copy A4401_BOND_myco, from A4401_BOND $(git rev-parse --short HEAD)"

Only the folder name changes, keep the file names, so Sistemi's BOND commits apply to your copy.
Then in your copy of the example folder, change `public.prism.drivers.A4401_BOND` to
`public.prism.drivers.A4401_BOND_myco` in the `"drivers"` of each `.scr` file and the imports
of `bond_P00xx.py`, and `BOND_TEENSY_CLI_LOADER_PATH` and `BOND_ASSETS_PATH` in
`bond_P00xx.py`.

To take one of Sistemi's BOND commits into your copy, after merging Sistemi's repo,

.. code-block:: bash

    git log --oneline -- public/prism/drivers/A4401_BOND      # Sistemi's BOND commits
    git diff --relative=public/prism/drivers/A4401_BOND <commit>^ <commit> | \
        git apply -3 --directory=public/prism/drivers/A4401_BOND_myco

Take them oldest first.  `git apply -3` keeps your own changes, and marks a conflict where
Sistemi changed the same lines, fix it and `git add` the file.  When the commit changes the
firmware (`server/teensy4_server`), build it from your copy, see `server/README.md` in the
driver folder, copy the `.hex` and `.elf` into your example copy's `assets` folder, and update
each BOND with `bond_update_0.scr`.

When you change your copy's firmware yourself, give it a version of your own in
`server/teensy4_server/version.h`, for example `0.3.100` from `0.3.0`, three numbers only.  The
driver refuses a BOND running another version, so a BOND with Sistemi's firmware is not used by
mistake.  `version.h` then conflicts each time you take a Sistemi firmware commit: keep your
own version, the next one.


Designing the Pogo Board
************************

Start your Pogo board from Sistemi's template, the Altium Designer project
`a5800-BONDPogo <https://github.com/sistemicorp/a5800-BONDPogo>`_.  It has the four BOND
headers already placed where they mate with BOND, a spring pin part, the BOND schematic and a 3D
model of BOND.  You add the spring pins for your DUT's test points, and wire each one to a header
pin.  The template's `README.md` lists its files.

The stack up, from the top,

* the DUT, with its test points facing down,
* the spring pins, on the Pogo board,
* the Pogo board, with the four headers TH1-TH4 (Molex 90151-2120) on its bottom side,
* BOND, with its headers facing the Pogo board, and its components facing away from it.

Plan the test points and their header pins first, see :doc:`PCBA Test Coverage <_coverage>`,
sections Pin Budget, Test Point Location and From the Pin Map to the Pogo Board.


Start a Pogo Board Project
==========================

Your Pogo board is usually private, and a GitHub fork of a public repo can't be private.  Clone
the template, and push it to a new, empty private repo,

::

    git clone https://github.com/sistemicorp/a5800-BONDPogo.git myproduct-Pogo
    cd myproduct-Pogo
    git remote rename origin sistemi
    git remote add origin git@github.com:<your org>/myproduct-Pogo.git
    git push -u origin master

The `sistemi` remote lets you fetch later changes to the template.  In Altium, rename the project
and the title blocks to your own part number.


Schematic
=========

* In `Top.SchDoc`, copy the spring pin `TP1` once for each DUT test point.  Name each after the
  test point and its net, for example `TP1-VDD`, `TP2-IN5`, the same as the Pin Map.
* Use several GND spring pins, `TPG1`, `TPG2`..., spread over the DUT.
* Connect each test point to a net of the header sheets `TH1`-`TH4`.  Each sheet gives the BOND
  function and range of its pins, for example `VDUT` (1-20V, 1A), `VBAT` (2-5V, 0.8A),
  the open drain outputs, UART, I2C, JTAG/SWD and USB, and the general purpose `PORT` pins
  (ADC, DAC, GPO or GPI, set in the `Header Definition File`_).
* Circuits that BOND controls, such as switched loads, dividers or relays, go on the Pogo board
  too, see :ref:`_coverage:Pogo Board Circuits`.
* The ADC input impedance is about 100k.  A DUT node measured by an ADC needs a source impedance
  of less than 10k, otherwise add a voltage buffer on the Pogo board, see
  :ref:`_coverage:ADC Source Impedance`.

BOND has some flexibility: some header pins depend on how the BOND is populated, for example
header 3 pin 2 to the BNC connector, or the divider on header 1 pin 8.  Check your BOND against
the BOND schematic `public/prism/drivers/A4401_BOND/a4402-SCH_05.pdf`, and change the template
to match it.


Layout
======

* Do not move the headers TH1-TH4, or change their footprints.  They must line up with the BOND
  headers.
* The board outline can change to suit your DUT and jig, the headers stay where they are.
* Place the spring pins under the DUT test points, from the DUT's layout.  Keep the trace from
  each spring pin to its header pin short, see :ref:`_coverage:Test Point Location`.
* The template board is 2 mm thick, which keeps the spring pins straight and the board flat
  under the force of the pins.
* Parts on the top of the Pogo board must clear the DUT and the parts on its bottom side.  The
  bottom of the Pogo board sits over BOND, keep it clear apart from the headers.


Stack Up STEP Model
===================

The template layout has a 3D model of BOND (`a4402-CAD_PCB1_01.step`) mated to the Pogo board,
and the template's `a5800-CAD_3DwBOND_01.step` is the two boards together.  Add the 3D model of
your DUT on its spring pins, and export a STEP of the whole stack up, BOND, Pogo board and DUT.
The jig's mechanical design (the base, the DUT nest, the lid and its hold downs) starts from that
model.


Mechanical
==========

These are typical values, check them against the spring pin's datasheet and your jig.

* Spring pins: the template uses `S13-503-SISTEMI`.  When the jig is closed, compress each pin
  to about two thirds of its travel, so every pin has force even when the DUT is not flat.
* DUT test pads: about 1 mm across, at least 2.54 mm (100 mil) apart centre to centre where you
  can, 1.27 mm at the least.  Keep pads a few mm from tall parts, and on one side of the DUT.
* Alignment: two non-plated tooling holes on the DUT, at opposite corners, with guide pins in the
  nest or on the Pogo board.  Pin to pad accuracy comes from the tooling holes, not the board
  edge.
* Hold down: push the DUT down with hold down fingers in the lid, placed over the spring pins,
  so the DUT does not bend.  Many spring pins add up to a large force.
* Through hole connector pins and the programming header can be probed too, see
  :doc:`PCBA Test Coverage <_coverage>`.

Before ordering the Pogo board, check its schematic against the Pin Map and the header
definition file, pin by pin.


Header Definition File
**********************

Each Pogo board has a header definition file, which sets how each header pin is used: `ADC`,
`DAC`, `GPO`, `GPI` or not used.  The file is given with the driver in the script `config`,
with the name of the BONDs the script uses (see `BOND Name`_),

::

  "config": {
    "fail_fast": true,
    "drivers": [["public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND",
                 {"hdr_def": "public/prism/scripts/myproduct/BLT/assets/pogo_hdr_definition._json",
                  "name": "P1150-BLT"}]]
  },

* Start from the example `assets/pogo_hdr_definition._json`, and use the BOND schematic
  `Header #` pages to map your Pogo board's signals to header pins.
* Each pin is `{"mode": <mode>, "port": <port>}`.  A pin wired to two ports lists both, for
  example `{"mode": "ADC,GPO", "port": "6,9"}`.
* ADC and DAC ranges are 0-10000 mV.  Each header has one GPO high level (`gpo_mv`) and one GPI
  threshold (`gpi_mv`).
* A header number, or a pin number within a header, listed twice is an error.  Before, the
  earlier entry was silently dropped.
* HDR1 pin 1 is an adjustable LDO output (600-3900 mV), set with `bond_ldo_set`.
* The file is checked when the driver loads, an invalid file fails the script `Validate`.
* Different DUTs use different Pogo boards, each with its own file.

The full rules are in the driver `README.md`, section `BOND Header Pin Configuration`.

To plan which DUT test points go to which header pins, and the Pogo board circuits, see
:ref:`_coverage:Pin Budget` in :doc:`PCBA Test Coverage <_coverage>`.


Test Code
*********

The setup item gets the BOND for its channel from the drivers, and records BOND's id for
traceability, see :doc:`Traceability <_traceability>`,

::

    drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
    driver = drivers[0]
    _, _, _bullet = ctx.record.measurement("teensy4_id", driver["obj"]["unique_id"],
                                           ResultAPI.UNIT_STRING)
    self.teensy = driver["obj"]["hwdrv"]

Each BOND method returns a dict, `{'success': True, 'method': ..., 'result': {...}}`.  Pass it
to `self.expect()`, which ends the item as `INTERNAL_ERROR` when `success` is `False`, see
:ref:`Test Equipment Errors <prism_programs:Test Equipment Errors>`,

::

    response = self.expect(self.teensy.bond_max_hdr_adc(hdr=1, pin=9))
    success, _result, _bullet = ctx.record.measurement("v3v3", response['result']['mV'],
                                                       ResultAPI.UNIT_MILLIVOLTS,
                                                       ctx.item.min, ctx.item.max)

The main methods, see `A4401_BOND.py` for all of them and their arguments,

* header pins: `bond_max_hdr_adc`, `bond_max_hdr_dac`, `bond_max_hdr_gpo`, `bond_max_hdr_gpi`
* DUT supply (VDUT, 1-20V): `vdut_set` sets the voltage, `vdut_con` connects it to the DUT
  (relay), `vdut_read`, `vdut_get_fault`.  Turn VDUT on and off with `vdut_con`.  `vdut_en`
  is low level and not needed, the VDUT supply is enabled at BOND power up.  `vdut_en(False)`
  resets the supply, `vdut_en(True)` then starts it again at 5V.  VDUT is current limited to
  ~1.5 A (rated 1 A).  A short, an over voltage, or an over current that lasts 50 ms disconnects
  VDUT and latches the fault: `vdut_get_fault` returns `latched: True`, and `vdut_con(True)`
  returns an error until `reset` (start and end of each test) or `vdut_reset`.  The DUT
  capacitance charging at `vdut_con(True)` does not latch.  (BOND firmware 0.3.1)
  `vdut_reset` and `vdut_en(True)` do not open the relay, so a DUT that is still connected gets
  5V until the next `vdut_set`.  Call `vdut_con(False)` first
* battery emulator (VBAT, 1.5-5V): `vbat_set` sets the voltage, `iox_vbat_con` connects it to
  the DUT (relay), `vbat_read`.  Turn VBAT on and off with `iox_vbat_con`.  `iox_vbat_en` is
  low level and not needed, the battery emulator is enabled at BOND power up and by `reset`.
  After `iox_vbat_en(False)` it has no output, and `vbat_set` fails with `VBAT not enabled`
* current range: `vdut_read` and `vbat_read` measure up to ~0.4 A with the default 200 mOhm
  shunts, and up to 1.0 A with 50 mOhm shunts.  Above that they return an error, as the real
  current is not known.  With 50 mOhm this was not checked on a BOND, do not rely on the error
  there.  Keep the `max` limit of a current measurement below the range
* averaging: `vdut_read(avg)` and `vbat_read(avg)` average the voltage and current over `avg`
  samples, 1 (default), 4, 16, 64, 128, 256 or 512.  Each sample is 2.2 ms, so the read takes
  `avg` x 2.2 ms (512 is ~1.1 s).  Use it for a load that is not steady, such as a PWM driven
  LED: `avg=64` (~140 ms) averages over ~19 periods of a 7.5 ms PWM,

  ::

      response = self.expect(self.teensy.vbat_read(avg=64))

* SPI: `spi_xfer(tx, mode, lsb_first)` sends the bytes `tx` (1-64) on chip select 2 to a part
  on the mezzanine board, J14-9 MOSI, J14-11 SCLK, J14-13 MISO, J14-15 CS2, 3.3V logic, SCLK
  ~200 kHz.  `mode` is the SPI mode 0-3 (default 0), `lsb_first` the bit order (default
  `False`, MSB first).  CS2 is low for the whole call.  `result['rx']` is the bytes read on
  MISO as hex, `bytes.fromhex(response['result']['rx'])`.  MOSI, SCLK and MISO are shared with
  BOND's MAX11311s, so the part must release MISO while CS2 is high.  An AD9833 (mode 2,
  16-bit words), 1 kHz sine with a 25 MHz MCLK, one word per call,

  ::

      # reset, FREQ0 low 14 bits, FREQ0 high 14 bits, PHASE0, run
      for word in ("2100", "69f1", "4000", "c000", "2000"):
          self.expect(self.teensy.spi_xfer(bytes.fromhex(word), mode=2))

* other: `bond_ldo_set`, `vbus_en`, `led`, `version`, `unique_id`, `temperature`, `reset`,
  `pd_status` (USB-PD supply voltage and current)

BOND is reset at the start and end of every test, which sets the DACs to 0V and the GPOs to
their idle level.  The BOND driver also gives Prism the jig closed detect (`play`) and the
pass/fail LEDs (`show_pass_fail`), see :doc:`Drivers <prism_drivers>`.


Command Line
************

`A4401_BOND_cli.py` runs BOND methods without Prism, for bringing up a Pogo board and debugging,

::

    cd ~/git/scripts/public/prism/drivers/A4401_BOND
    python A4401_BOND_cli.py -p /dev/ttyACM0 status
    python A4401_BOND_cli.py -p /dev/ttyACM0 -n bond_max_hdr_adc_cal --header 3
    python A4401_BOND_cli.py --help

Stop Prism, or close the script in Prism, before using the CLI, only one program can use the
BOND serial port at a time.  Otherwise the CLI fails with `<port> is in use by another script or
program`.
