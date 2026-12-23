# Sistemi (a44) Bed of Nails Design (BOND) Developer Guide

NOTE: When working with Prism scripts, the Arduino IDE must be closed or else bad things may happen.

See the readme in `server` folder for developing on BOND's Teensy (with Arduino IDE or arduino-cli).

Reference documents in this folder:
- `a4402-SCH_05.pdf`, BOND schematic (project a44, board a4402)
- `a4402-SPC_ProductBrief_01.pdf`, product brief
- The MAX11311 datasheet is not redistributed, download it from Analog Devices.

1) Teensy RPC Development with the CLI

The CLI is a way of testing the BOND Prism API without having to run Prism.  Debugging outside of Prism is easier
and faster.  The downside is that for each API you add, you need to add it to the CLI.  But its worth it.
(Please maintain this CLI for debugging)

    - Using the A4401_BOND_cli.py program is how you will be testing/developing new APIs to the Teensy4 server.
    - The CLI uses `pogo_hdr_definition._json` in this folder for the header pin definitions.
    - The CLI inits BOND every time it is called, because between CLI runs it can't keep state.
      Use `-n` to skip sending the header definition to BOND (the file is still read for pin lookups).
    - The CLI exits with 0 on success and 1 on failure, and with 2 when no command is given.
    - A call that gets no answer within `RPC_TIMEOUT_S` (20 s, `read_adc` adds its sampling time)
      fails and closes the port, so a late answer is not read as the answer to the next call.
      Later calls fail with `not connected, <port> closed after <call> timed out`, there is no
      reconnect: check BOND, then open the driver again (in Prism, load the script again).
    - The driver locks the serial port while it is open. The CLI fails with `<port> is in use by
      another script or program` while Prism has a script loaded on that BOND, and Prism skips
      a BOND that the CLI is using.
    - BOND calibrates the battery emulator at power up. `bond_batt_emu_cal` repeats it.
    - `status`, `version`, `uid`, `bist_voltage`, `pd_status`, `vdut_get_fault`, `bond_config_get`,
      `bond_config_set`, `bond_config_jig_set` and `reboot`
      only connect (no firmware version check, no init), so they also work on a BOND that failed
      its power up self test.
    - Every other command resets BOND first, also with `-n`: VDUT and VBAT are disconnected, the
      header DACs are 0V and the GPOs idle.  So outputs and supplies do not carry over to the
      next CLI call, for example `vdut_con --enable` then `vdut_read` reads a disconnected
      supply.  For a sequence, add a command like `sequence` in `A4401_BOND_cli.py`.  The
      outputs of the last command stay on after the CLI exits.

BOND CLI Examples,

    $ cd ~/git/scripts/public/prism/drivers/A4401_BOND
    $ python A4401_BOND_cli.py -p /dev/ttyACM0 status
           A4401_BOND.py   INFO   81 version 0.2.0
           A4401_BOND.py   INFO  108 installing BOND on port /dev/ttyACM0 using .../pogo_hdr_definition._json
           A4401_BOND.py   INFO  211 version
           A4401_BOND.py   INFO  395 {'success': True, 'method': 'version', 'result': {'version': '0.2.0'}}
           ...
           A4401_BOND.py   INFO  211 bond_max_hdr_init (1, [6, 11], 2, [], 0, [1, 7, 8], 3, [], 0, 3300, 1000)
           A4401_BOND.py   INFO  395 {'success': True, 'method': 'bond_max_hdr_init', 'result': {'hdr': 1}}
           ...
           A4401_BOND.py   INFO  176 Installed A4401BOND on port /dev/ttyACM0
       A4401_BOND_cli.py   INFO  502 status: Namespace(port='/dev/ttyACM0', _skip_init=False, verbose=0, _cmd='status')
           A4401_BOND.py   INFO  395 {'success': True, 'method': 'status', 'result': {'setup_fail_code': 0, 'stack_kb': 401, 'heap_kb': 496, 'psram_kb': 0}}
       A4401_BOND_cli.py   INFO  666 Success
           A4401_BOND.py   INFO  187 closing /dev/ttyACM0
    $ python A4401_BOND_cli.py -p /dev/ttyACM0 -n led --on
    $ python A4401_BOND_cli.py -p /dev/ttyACM0 -n bond_max_hdr_adc_cal --header 3
    $ python A4401_BOND_cli.py -p /dev/ttyACM0 -n bond_ldo_set --mv 3300
    $ python A4401_BOND_cli.py -p /dev/ttyACM0 -n bond_max_hdr_gpo --header 1 --pin 1 --enable


The BOND CLI has many commands, use `--help` to see all of them, and `<command> --help` for a command's
arguments.

      $ python A4401_BOND_cli.py --help
      usage: A4401_BOND_cli.py [-h] -p PORT [-n] [-v] {led,uid,version,...} ...

      options:
        -h, --help            show this help message and exit
        -p PORT, --port PORT  Active serial port
        -n, --no-init         Do not send the header definition to BOND (presumed previously initialized),
                              the file is still read for pin lookups
        -v, --verbose         Increase verbosity


   No USB-PD: with only the Teensy USB connected, BOND waits for USB-PD (VSYS), the Teensy LED
   blinks quickly and the display is blank, as the display I2C pull-ups (R1/R2) are on V3V3D,
   which VSYS makes.  After about 40 s (`VSYS_WAIT_TRIES`) setup fails with `setup_fail_code` 64
   (supply) and does not retry: connect USB-PD and restart BOND (Teensy USB, or `reboot`).

   `setup_fail_code` has a bit per failed setup step, `SETUP_FAIL_*` in `teensy4_server.ino`,
   and the Teensy LED blinks the bit number: 2 (4) INA226 VBAT, 3 (8) INA226 VDUT, 4 (16)
   MAX11311 IO expander, 6 (64) supply, 7 (128) VDUT, 8 (256) battery emulator, 9 (512) header
   MAX11311, 10 (1024) self test, 11 (2048) CYPD3176, 12 (4096) jig closed at power up (only
   with the jig check on, see below).

   VDUT protection (firmware 0.3.1): the TPS55289 current limit is set to 1.5 A (R69 10 mOhm,
   rev 2 and rev 3; VDUT is rated 1 A), its power on default is 5 A.  `loop()` reads the
   TPS55289 STATUS (`vdut_fault_poll()`, every 100 ms, every 1 ms while FB/INT is low or an over
   current is timed).  An over voltage, a short still there after the TPS55289 hiccup restart
   (~80 ms), or an over current on every read for 50 ms, disconnects VDUT and latches the fault:
   the display shows `vdut fault <bits> off`, `vdut_get_fault` returns `latched: True`, and
   `vdut_con(True)` fails until `vdut_reset`, `vdut_en(False)`/`vdut_en(True)` or `reset` (start
   and end of each test).  A DUT capacitance charging at `vdut_con(True)` is reported, not
   latched.  An RPC that keeps `loop()` busy delays the reads, the current limit protects
   meanwhile; after such a gap STATUS is read twice, so a lasting over current still latches.
   FB/INT is D40 on rev 2 and D12 on rev 3, both are read with a pull-up.
   `vdut_reset` and `vdut_en(True)` restart VDUT at 5V and do not change the DUT relay, call
   `vdut_con(False)` first or a DUT that is still connected gets 5V.

   Current range: `vdut_read` and `vbat_read` measure up to ~0.4 A with a 200 mOhm shunt (the
   default), and up to 1.0 A with 50 mOhm.  Above it the INA226 reads its highest value for
   every current, so the Python driver returns the error `current over range, <n> mA max with
   this shunt`.  With `avg`, a load whose peaks are above the range reads low, and is not
   detected.  With 50 mOhm the limit is the 1 A current range the firmware sets, the reading
   above it was not checked on a BOND, do not rely on the error there.


2) BOND Board Config (population options)

   BONDs can be built with different parts fitted.  Each BOND stores the parts it has as its
   board config, in the Teensy EEPROM, and its power up self test uses it.

   | Field             | Part                              | Values       | Default |
   |-------------------|-----------------------------------|--------------|---------|
   | `vdut_shunt_mohm` | R50, INA226 VDUT shunt            | 200 or 50    | 200     |
   | `vbat_shunt_mohm` | R27, INA226 VBAT shunt            | 200 or 50    | 200     |
   | `battemu_fitted`  | battery emulator (VBAT) fitted    | true / false | true    |
   | `jig_check`       | power up jig check (BUTTON1)      | 0, 1 or 2    | 0 (off) |
   | `name`            | BOND name, not a part             | 1-15 of `A-Z a-z 0-9 _ - .` | `EXAMPLE` |

   - A new BOND is asked for its board config when it is programmed: `bond_progfresh_0.scr`
     (item `PROG040_config`) asks the operator which parts are fitted, writes the config and
     reboots BOND.  `bond_config_0.scr` asks again for a BOND that is already programmed.
     The BOND must run the driver's firmware version, update an older one first with
     `bond_update_0.scr`, it keeps the board config.
   - `name`: `hwdrv_A4401_BOND` only uses the BONDs with the name in its script driver
     arguments, `{"hdr_def": <file>, "name": <name>}`.  `bond_progfresh_0.scr` and
     `bond_config_0.scr` write the name in their driver arguments (`{"name": "EXAMPLE"}`),
     `bond_update_0.scr` updates only the BONDs named in its `BondName` field.  BOND shows its name
     on the bottom display line at boot, until the first RPC.  The first RPC after a good setup
     shows the name on the top display line, in place of `SETUP:COMPLETE` (firmware 0.4.1).  `BOND_ALL` in the driver
     arguments (or `BondName`) means every BOND, it can't be a BOND's name.  Pick a naming
     scheme, one name per kind of jig, see the BOND docs (BOND Name).
   - The EEPROM is kept across firmware updates.  A full Teensy memory wipe (program button held
     15 s) erases it.
   - An empty EEPROM (a new Teensy, or a BOND programmed before the board config existed) gets
     the defaults written at boot.  The defaults are the parts of those BONDs, so they run as
     before.
   - A wrong board config fails the power up self test: the display shows `SELFTEST:check config`
     (or `BATTEM:check config`), with the failing step on the line below, for example
     `vdut2 1.99 2.50 10.0` (V, measured mA, expected mA, here a 50 mOhm shunt set as 200).
   - Without the battery emulator, BOND skips its calibration and the VBAT self test, and the
     VBAT RPCs (`vbat_set`, `vbat_read`, `bond_batt_emu_cal`, `iox_vbat_en`, `iox_vbat_con`)
     return the error `battery emulator not fitted`.
   - Shunt calibration: the self test loads VDUT and VBAT with a 200 Ohm resistor (R84, R30), and
     uses the measured current at the highest step to correct the INA226 current reading from then
     on.  The board layout adds to a 50 mOhm shunt (2.5 mOhm is 5%).  `bond_config_get` returns
     the calibrated shunts as `vdut_shunt_cal_mohm` and `vbat_shunt_cal_mohm`.  The loaded
     current must be within 10% (at least 1 mA) of the expected current before the calibration.
   - Power up jig check (`jig_check`): the self test connects VDUT and VBAT, which a Pogo board
     may wire to the DUT.  With 1 (the jig switch, BUTTON1, reads 1 when the jig is closed) or 2
     (it reads 0 when the jig is closed), a jig that is closed at power up shows `SETUP:OPEN JIG`
     and setup waits up to 30 s for it to open.  Still closed, setup fails with `setup_fail_code`
     4096: open the jig and restart BOND.  Check the switch first with
     `read_gpio --pin-number 6`, jig open and closed.  The wrong value treats an open jig as
     closed: `SETUP:OPEN JIG` with the jig open, and setup goes on only when the jig is closed.
     Set it with `bond_config_jig_set`, `bond_config_set` keeps it.  BOND does not answer on USB
     during setup, and a driver call times out after 20 s (`RPC_TIMEOUT_S`): a script loaded
     while BOND waits for the jig gets `no BOND found`.  Wait for BOND to finish setup (the
     display), then load the script again.
   - The firmware is `server/teensy4_server/bond_config.*`.  A new option: add a field before
     `checksum` in `bond_config_t`, bump `BOND_CONFIG_LAYOUT`, give it a default that is the old
     behaviour, and keep the old layout so `bond_config_load()` moves its fields to the new one
     (as layout 1 to 2, which added `name`: a 0.3.x config keeps its fields, named `EXAMPLE`).

   CLI, the config takes effect at the next boot, `bond_config_set` reboots BOND (its USB port can
   change),

       $ python A4401_BOND_cli.py -p /dev/ttyACM0 bond_config_get
           ... 'result': {'vbat_shunt_mohm': 50, 'vdut_shunt_mohm': 50, 'battemu_fitted': True,
                          'jig_check': 0, 'name': 'EXAMPLE', 'vbat_shunt_cal_mohm': 53.2,
                          'vdut_shunt_cal_mohm': 50.4}}
       $ python A4401_BOND_cli.py -p /dev/ttyACM0 bond_config_set --vbat-shunt-mohm 50 \
             --vdut-shunt-mohm 50 --battemu-fitted 1 --name EXAMPLE
       $ python A4401_BOND_cli.py -p /dev/ttyACM0 bond_config_jig_set --jig-check 1


3) BOND Header Pin Configuration

   - Review BOND schematic, specifically the `Header #` pages.
   - Each header is connected up to a MAX11311 whose ports can be configured as an ADC, DAC, GPO or GPI.
   - A json-like file is used to define the setup for each header.  Note the file allows single line
     comments (unlike a pure JSON file).
   - Each pin entry is `{"mode": <mode>, "port": <port>}`, mode is "ADC", "DAC", "GPO", "GPI" or null.
     A pin wired to two ports lists both, for example `{"mode": "ADC,GPO", "port": "6,9"}`.
   - Ports are 0-10, each port may be used once per header. The driver always configures,
     and the file must not list,
       - port 11 of every header, wired to the 2.5V reference for self test, see `bond_max_hdr_adc_cal`
       - HDR3 port 9, the relay that connects VBUS to the External USB-C, see `vbus_en`
   - `gpo_mv` is the GPO logic-high voltage (0-10000 mV) and `gpi_mv` the GPI threshold (0-2500 mV),
     for all GPOs/GPIs on that header.
   - HDR1 pin 1 is an LDO output: its GPO (port 1) enables it, `bond_ldo_set` sets its voltage
     (600-3900 mV), and pin 9 (ADC port 6) reads it back.
   - DAC outputs start at 0V, and `reset` (start and end of every test) sets DACs to 0V and GPOs to
     their idle level.
   - Ranges: ADC and DAC are 0-10000 mV.
   - The file is checked when BOND is installed, an invalid file fails the install.
   - For different Pogo boards, for different DUTs, a different header definition file can be used.
   - The header file is specified in the script, in the `drivers` section.


4) Walk thru of an API call

   - At the top level is the script test item (`public/prism/scripts/example/BOND_v0/bond_selftest_0.scr`),


      {"id": "BOND030_adc_check",      "enable": true, "hdr": 1 },


   - The corresponding code in the associated Python file (`bond_P00xx.py`),


    def BOND030_adc_check(self):
        """ ADC Check/Validate conversion
        - each MAX11311 on each header has an ADC input connected to Voltage Reference
          for self testing each chip
        - BOND's reference voltage is 2500mV

        {"id": "BOND030_adc_check",      "enable": true, "hdr": 1 },

        """
        ctx = self.item_start()  # always first line of test
        EXPECTED_MV = 2500
        TOLERANCE_MV = 15

        ...

        response = self.expect(self.teensy.bond_max_hdr_adc_cal(ctx.item.hdr))    <--- CALLING HERE

        success, _result, _bullet = ctx.record.measurement(f"adc_cal_hdr_{ctx.item.hdr}",
                                                           response['result']['mV'],
                                                           unit=ResultAPI.UNIT_MILLIVOLTS,
                                                           min=EXPECTED_MV - TOLERANCE_MV,
                                                           max=EXPECTED_MV + TOLERANCE_MV)
        self.log_bullet(_bullet)

        self.item_end(_result)  # always last line of test, without _result the item always passes


   - The Python side BOND class method (`A4401_BOND.py`),


    def bond_max_hdr_adc_cal(self, hdr: int):
        """ MAX11311 Header <1-4> read ADC CAL (port 11) voltage
        - expected result is always 2500 +/- error

        :return: {'success': True, 'method': 'bond_max_hdr_adc_cal',
                  'result': {'mV': <int>}}
        """
        return self._call('bond_max_hdr_adc_cal', hdr)

   - `_call()` holds the driver lock, and turns a serial error into `{'success': False, ...}`.

   - The Teensy Arduino server side code (`server/teensy4_server/bond_max_hdr.cpp`),


      String bond_max_hdr_adc_cal(int hdr) {
        JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

        _hdr_t *h = NULL;
        const char *err = _hdr_port(hdr, HDR_PORT_CAL, HDR_MODE_ADC, &h);
        if (err) return rpc_error(doc, err);

        doc["result"]["mV"] = _adc_read_mv(h, HDR_PORT_CAL);
        return rpc_response(doc);  // always the last line of RPC API
      }

   - Note the `response` is passed all the way back to the calling script Python function.
