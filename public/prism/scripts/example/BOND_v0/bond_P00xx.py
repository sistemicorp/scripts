#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2025

"""
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI
import subprocess
import os
import pyudev

from public.prism.drivers.A4401_BOND.A4401_BOND import A4401_BOND, DRIVER_TYPE, DRIVER_TYPE_PROG, \
    DRIVER_TYPE_UPDATE
from public.prism.drivers.A4401_BOND.hwdrv_A4401_BOND import teensy_ports


BOND_ASSETS_PATH = "./public/prism/scripts/example/BOND_v0/assets"
BOND_TEENSY_CLI_LOADER_PATH = './public/prism/drivers/A4401_BOND/server/teensy_loader_cli'

# teensy_loader_cli -w waits for a Teensy bootloader without a limit, and Prism can't interrupt it,
# keep these shorter than the item "timeout" in the script.  Programming takes a few seconds
PROG_TIMEOUT_S = 60  # PROG020_program, time for the operator to press the Teensy button
UPD_TIMEOUT_S = 20   # UPD010_update, each of the 2 attempts

# file and class name must match


class bond_P00xx(TestItem):
    """ Python Methods for BOND

    BOND uses the Teensy4 example as a starting point.

    Tests:
        PROG: program a new BOND (bond_progfresh_0.scr)
        UPD: update the BOND firmware (bond_update_0.scr)
        BOND: BOND self test examples (bond_selftest_0.scr), can be deleted
        Your product tests: your stage name, for example BLT100_voltage

    Helpful:
    https://forum.pjrc.com/threads/66942-Program-Teensy-4-from-command-line-without-pushing-the-button?highlight=bootloader
    https://forum.pjrc.com/threads/71624-teensy_loader_cli-with-multiple-Teensys-connected?p=316838#post316838

    """

    def __init__(self, controller, chan, shared_state):
        super().__init__(controller, chan, shared_state)
        self.logger = logging.getLogger("teensy400xx.{}".format(self.chan))
        self.teensy = None
        self._teensy_port = None
        self._teensy_usb_path = None
        self._teensy_ports_cache = None
        self._bond_name = None  # the name PROG040_config writes, from the driver arguments

    def PROG000_SETUP(self):
        """ Setup for programming BOND

        """
        ctx = self.item_start()  # always first line of test

        # drivers are stored in the shared_state and are retrieved as,
        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE_PROG)
        if not (len(drivers) == 1):
            self.logger.error("Unexpected number of drivers: {}".format(drivers))
            self.log_bullet("Unexpected number of drivers")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        driver = drivers[0]
        self._bond_name = driver["obj"].get("name")

        msg = "teensy4: {}, chan {}".format(driver, self.chan)
        self.logger.info(msg)
        self.log_bullet(f"teensy4 {driver['type']} ch {self.chan}")

        self.item_end()  # always last line of test

    def BOND010_led(self):
        """ Turn on/off LED

            {"id": "BOND010_led",             "enable": true, "set": true },
        """
        ctx = self.item_start()  # always first line of test

        self.expect(self.teensy.led(ctx.item.set))

        self.item_end()  # always last line of test

    def PROG010_check(self):
        """ Check Teensy Connected

        {"id": "PROG010_check",          "enable": true },

        use lsusb to see if there is a Teensy attached, example outputs,
            $ lsusb
            Bus 001 Device 053: ID 16c0:0483 Van Ooijen Technische Informatica Teensyduino Serial
            Bus 001 Device 051: ID 16c0:0486 Van Ooijen Technische Informatica Teensyduino RawHID
            Bus 005 Device 023: ID 16c0:0478 Van Ooijen ... Teensy Halfkay Bootloader

        Note,
            - When 'Serial', likely this is a Teensy that was previously programmed.
            - when 'RawHID', likely this is a fresh Teensy - never programmed, or has been reset.

        """
        ctx = self.item_start()  # always first line of test
        result = subprocess.run(['lsusb'], stdout=subprocess.PIPE).stdout.decode('utf-8')
        self.logger.info(result)

        # find out how many teensys are connected, there should only be ONE!
        # a Teensy is 16c0:04xx, other products (a USBasp) also use the vendor id 16c0
        _cnt = result.count('ID 16c0:04')
        self.log_bullet(f"Teensys on USB: {_cnt}")
        if _cnt != 1:
            self.log_bullet("Unexpected count")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test

    def PROG020_program(self):
        """ Program Teensy
        - the file argument assume path BOND_ASSETS_PATH
        - Used for programming a fresh teensy that has only bootloader running
        - Teensy red LED should be dim RED for this to work... sometimes hard to get
          Teensy into that state...
        - FIXME: this programming doesn't always work.  But maybe most of the time
                 the Teensy is programmed by the Arduino IDE.  So this is here as
                 a prototype...

        {"id": "PROG020_program",        "enable": true, "file": "teensy4_server.ino.hex",
                                         "timeout": 90 },

        """
        ctx = self.item_start()  # always first line of test
        file_path = os.path.join(BOND_ASSETS_PATH, ctx.item.file)

        if not os.path.isfile(file_path):
            self.log_bullet("file not found")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.logger.info(f"programming {ctx.item.file}")
        self.log_bullet(f"{ctx.item.file}")

        # one Teensy CLI loader at a time, released even if the item is stopped
        with self.shared_lock(DRIVER_TYPE_PROG):
            try:
                result = subprocess.run([BOND_TEENSY_CLI_LOADER_PATH,
                                         '--mcu=TEENSY41',
                                         '-w',
                                         '-v',
                                         '-s',
                                         file_path],
                                        stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE,
                                        text=True,
                                        timeout=PROG_TIMEOUT_S)
            except subprocess.TimeoutExpired as e:  # the loader is stopped
                self.logger.error(f"{e} {e.output}")
                self.log_bullet("no Teensy bootloader, press the program button")
                self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
                return

        self.logger.info(result)

        # expected output looks like,
        #  1747 bond_P00xx.py: 119 - teensy400xx.0: PROG020_program() INFO  : Teensy Loader, ...
        # Read ".../BOND_v0/assets/teensy4_server.ino.hex": 116736 bytes, 1.4% usage
        # Found HalfKay Bootloader
        # Programming.................................................................................................
        # Booting

        # check for some key words to confirm success
        if not result.stdout.count('Programming'):
            self.log_bullet("'Programming' did not occur")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        if not result.stdout.count('Booting'):
            self.log_bullet("'Booting' did not occur")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test

    def PROG030_connect(self):
        """ Connect to the new BOND after it is programmed
        - waits for BOND to boot, only one Teensy is on USB (PROG010_check)
        - connects without the full driver init: on its first boot BOND writes the default
          board config, which can fail its self test on a BOND with other parts fitted
        - caches the USB path, to find the port again after the reboot in PROG050_verify

        {"id": "PROG030_connect",       "enable": true, "delay": 24, "timeout": 40 },

        """
        ctx = self.item_start()  # always first line of test
        self.log_bullet(f"{ctx.item.delay}s wait for boot")
        self.sleep(ctx.item.delay)
        self.check_abort()  # BOND may still be in its self test, connect() would wait for it

        ports = teensy_ports()
        self.logger.info(f"Teensy ports {ports}")
        if len(ports) != 1:
            self.log_bullet(f"Teensys on USB: {len(ports)}")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        port, device_path = ports[0]

        self.teensy = A4401_BOND(port, loggerIn=logging.getLogger("teensy.prog"))
        if not self.teensy.connect():
            self.log_bullet("Failed connect")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        self._teensy_usb_path = device_path

        result = self.expect(self.teensy.unique_id())
        _, _, _bullet = ctx.record.measurement("teensy4_id", result['result']['unique_id'],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self.item_end()  # always last line of test

    def _ask(self, question, choices, current, timeout):
        """ Ask the operator to pick one of choices, return its index, or None on timeout/abort
        - the choice equal to current is marked "(current)"
        """
        self.log_bullet(question)
        buttons = [f"{c} (current)" if c == current else c for c in choices]
        response = self.input_button(buttons, timeout=timeout)
        if not response["success"]:
            self.log_bullet(response.get("err") or "no answer")
            return None
        return response["button"]

    def PROG040_config(self):
        """ Board config, ask the operator which parts are fitted on this BOND
        - BOND builds can have different parts fitted, BOND stores them as its board config,
          and uses them in its power up self test, see A4401_BOND.bond_config_set()
        - the operator checks the board (or its BOM) for each part
        - the BOND name is the "name" driver argument of the script (hwdrv_A4401_BOND_prog or
          hwdrv_A4401_BOND_update), the scripts that use this BOND give hwdrv_A4401_BOND the
          same name
        - writes the config and reboots BOND, PROG050_verify checks BOND passes its self test
        - prompt_timeout: seconds to answer each question

        {"id": "PROG040_config",        "enable": true, "prompt_timeout": 120, "timeout": 600 },

        """
        ctx = self.item_start()  # always first line of test

        if self._bond_name is None:
            self.log_bullet('no "name" driver argument')
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        result = self.expect(self.teensy.bond_config_get())
        current = result['result']

        shunts = [f"{mohm} mOhm" for mohm in A4401_BOND.SHUNT_MOHM_CHOICES]

        answer = self._ask("VDUT shunt R50 ?", shunts,
                           f"{current['vdut_shunt_mohm']} mOhm", ctx.item.prompt_timeout)
        if answer is None:
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)
            return
        vdut_shunt_mohm = A4401_BOND.SHUNT_MOHM_CHOICES[answer]

        answer = self._ask("VBAT shunt R27 ?", shunts,
                           f"{current['vbat_shunt_mohm']} mOhm", ctx.item.prompt_timeout)
        if answer is None:
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)
            return
        vbat_shunt_mohm = A4401_BOND.SHUNT_MOHM_CHOICES[answer]

        fitted = ["Fitted", "Not fitted"]
        answer = self._ask("Battery emulator ?", fitted,
                           fitted[0] if current['battemu_fitted'] else fitted[1],
                           ctx.item.prompt_timeout)
        if answer is None:
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)
            return
        battemu_fitted = answer == 0

        # two bullets, Prism cuts off a bullet after 60 characters
        self.log_bullet(f"R50 {vdut_shunt_mohm}, R27 {vbat_shunt_mohm} mOhm, "
                        f"battemu {fitted[0] if battemu_fitted else fitted[1]}")
        name = f"name {self._bond_name}"
        if current.get('name') not in (None, self._bond_name):
            name += f" (was {current['name']})"
        self.log_bullet(name)

        answer = self._ask("Write to BOND ?", ["Write", "Cancel"], None, ctx.item.prompt_timeout)
        if answer != 0:
            self.log_bullet("not written")
            self.item_end(ResultAPI.RECORD_RESULT_FAIL)
            return

        self.expect(self.teensy.bond_config_set(vbat_shunt_mohm, vdut_shunt_mohm, battemu_fitted,
                                                self._bond_name))

        # battemu as text, a boolean measurement of False is a FAIL
        measurement_results = []
        for name, value, unit in (("vdut_shunt", vdut_shunt_mohm, ResultAPI.UNIT_MILLIOHMS),
                                  ("vbat_shunt", vbat_shunt_mohm, ResultAPI.UNIT_MILLIOHMS),
                                  ("battemu", fitted[0 if battemu_fitted else 1].lower(),
                                   ResultAPI.UNIT_STRING),
                                  ("bond_name", self._bond_name, ResultAPI.UNIT_STRING)):
            _, _result, _bullet = ctx.record.measurement(name, value, unit)
            self.log_bullet(_bullet)
            measurement_results.append(_result)

        # BOND uses the config from its next boot
        self.expect(self.teensy.reboot())
        self.teensy.close()

        self.item_end(measurement_results)  # always last line of test

    def PROG050_verify(self):
        """ Verify BOND after the board config was written, see _reconnect_verify()

        {"id": "PROG050_verify",        "enable": true, "delay": 24, "timeout": 40 },

        """
        ctx = self.item_start()  # always first line of test
        self.item_end(self._reconnect_verify(ctx))  # always last line of test

    def UPD000_SETUP(self):
        """ Setup BOND for Update (means its already running a BOND server firmware)
        - the driver is hwdrv_A4401_BOND_update, it accepts any firmware version
        - record the unique id and the firmware version before the update
        - cache the USB path, to find the port again in UPD020_verify

        {"id": "UPD000_SETUP",          "enable": true },

        :return:
        """
        ctx = self.item_start()  # always first line of test

        # drivers are stored in the shared_state and are retrieved as,
        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE_UPDATE)
        if not (len(drivers) == 1):
            self.logger.error("Unexpected number of drivers: {}".format(drivers))
            self.log_bullet("Unexpected number of drivers")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        driver = drivers[0]  # this is a dict from hwdrv_A4401_BOND_update

        id = driver["obj"]["unique_id"]  # save the id of the teensy4 for the record
        _, _, _bullet = ctx.record.measurement("teensy4_id", id, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)
        self.logger.info("Found teensy4: {} {}, chan {}".format(driver, id, self.chan))

        _, _, _bullet = ctx.record.measurement("teensy4_version_old", driver["obj"]["fw_version"],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        # bond_update_0.scr only finds BONDs with the BondName the operator typed
        _, _, _bullet = ctx.record.measurement("bond_name", driver["obj"]["bond_name"],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self._teensy_usb_path = driver["obj"]["usb_path"]  # cache for after update reconnect
        self.teensy = driver["obj"]["hwdrv"]
        self._bond_name = driver["obj"].get("name")  # bond_config_0.scr, see PROG040_config

        self.item_end()  # always last line of test

    def UPD010_update(self):
        """ Update the teensy Firmware

        - BONDs are updated one at a time, the item timeout includes the wait for the others

        {"id": "UPD010_update",         "enable": true, "file": "teensy4_server.ino.hex",
                                        "timeout": 180 },

        :return:
        """
        ctx = self.item_start()  # always first line of test

        file_path = os.path.join(BOND_ASSETS_PATH, ctx.item.file)
        if not os.path.isfile(file_path):
            self.log_bullet("file not found")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(f"{ctx.item.file}")

        # block other instances from reboot/Teensy CLI loader,
        # released even if the item is stopped
        with self.shared_lock(DRIVER_TYPE_UPDATE):
            self.check_abort()  # stopped while it waited for the others, leave this BOND as it is

            # close teensy connection, its going to get rebooted
            self.logger.info("reboot_to_bootloader")
            self.expect(self.teensy.reboot_to_bootloader())

            self.teensy.close()

            # BOND is in its bootloader now, without a serial port the update script does not find
            # it again.  So program it, and try a failed write again, also when the item is stopped
            attempts = 2
            success = False
            while attempts:
                # NOTE: there is a bug somewhere, so we have to try this twice!
                #       see https://forum.pjrc.com/threads/69236-TeensyLoader-CLI-issues

                try:
                    result = subprocess.run([BOND_TEENSY_CLI_LOADER_PATH,
                                             '--mcu=TEENSY41',
                                             '-w',
                                             '-v',
                                             file_path],
                                            stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE,
                                            text=True,
                                            timeout=UPD_TIMEOUT_S)
                except subprocess.TimeoutExpired as e:  # the loader is stopped
                    self.logger.error(f"{e} {e.output}")
                    self.check_abort()  # no bootloader found, don't wait for it again
                    attempts -= 1
                    continue
                self.logger.info(result)

                # expected output looks like,
                #   Teensy Loader, Command Line, Version 2.2
                #   Read ".../BOND_v0/assets/teensy4_server.ino.hex": 116736 bytes, 1.4% usage
                #   Waiting for Teensy device...
                #    (hint: press the reset button)
                #   Found HalfKay Bootloader
                #   Read ".../BOND_v0/assets/teensy4_server.ino.hex": 116736 bytes, 1.4% usage
                #   Programming..................................................................
                #   Booting

                # check for some keywords to confirm success
                if result.stdout.count('Programming') and result.stdout.count('Booting'):
                    success = True
                    break

                attempts -= 1
                self.sleep(0.1)

        if not success:
            self.log_bullet("teensy_loader_cli failed")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test

    @staticmethod
    def _usb_device_path(tty_device_path):
        """ USB device path of a ttyACM device path
        - '/devices/.../usb3/3-2/3-2:1.0/tty/ttyACM0' -> '/devices/.../usb3/3-2'
        - the USB device path is set by the hub port, so it is the same after the
          Teensy re-enumerates, even when the ttyACM number changes
        """
        return os.path.dirname(tty_device_path.split('/tty/')[0])

    def _find_matching_ttyACM_from_usb_path(self, ref_path):
        """ Find the Teensy port on the same USB device path as ref_path

        :param ref_path: tty device path of the Teensy before the update
        :return: port (example /dev/ttyACM0), or None
        """
        ref_usb = self._usb_device_path(ref_path)
        for port, device_path in teensy_ports():
            self.logger.info(f"{port}, {device_path}")
            if self._usb_device_path(device_path) == ref_usb:
                return port

        return None

    def _reconnect_verify(self, ctx):
        """ Find BOND again after it rebooted, and check it with the full driver init
        - on USB re-enumeration the Teensy may be on a different serial port, so the cached
          USB path (self._teensy_usb_path) is used to find the port
        - the full init checks the firmware version, the power up self test (status) and
          the BIST voltages, there is no header definition file here
        - records the unique id, the firmware version and the board config
        - NOTE when BOND boots it has a long self test to run, so there is a large delay

        :return: result for item_end()
        """
        # Teensy should be re-enumerating on USB, using a simple delay to let that happen
        self.log_bullet(f"{ctx.item.delay}s wait for boot")
        TIME_WAIT_FOR_BOOT_S = 0
        TIME_STEP_S = 4
        while TIME_WAIT_FOR_BOOT_S < ctx.item.delay:
            self.sleep(TIME_STEP_S)
            TIME_WAIT_FOR_BOOT_S += TIME_STEP_S
            self.log_bullet(f"{TIME_WAIT_FOR_BOOT_S}s waited")
            if self.aborted.is_set():  # timed out or aborted
                return ResultAPI.RECORD_RESULT_INTERNAL_ERROR

        self.log_bullet("done wait")

        port = self._find_matching_ttyACM_from_usb_path(self._teensy_usb_path)
        if port is None:
            self.log_bullet("Failed find port")
            return ResultAPI.RECORD_RESULT_INTERNAL_ERROR

        self.logger.info("Trying teensy at {}...".format(port))

        self.teensy.set_port(port)
        success = self.teensy.init(skip_max11311=True)
        if not success:
            if self.teensy.fw_mismatch:  # not shown on the BOND display
                self.log_bullet(f"firmware {self.teensy.fw_mismatch}, "
                                f"the driver needs {self.teensy.my_version}")
            else:
                # a wrong board config fails the self test, the BOND display shows the failure
                self.log_bullet("Failed init, see BOND display")
            self.logger.error("failed on {}...".format(port))
            return ResultAPI.RECORD_RESULT_INTERNAL_ERROR

        self.log_bullet("Found teensy")

        result = self.expect(self.teensy.unique_id())
        _, _, _bullet = ctx.record.measurement("teensy4_id", result['result']['unique_id'],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        result = self.expect(self.teensy.version())
        _, _, _bullet = ctx.record.measurement("teensy4_version", result['result']['version'],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        result = self.expect(self.teensy.bond_config_get())
        config = result['result']
        self.log_bullet(f"config: R50 {config['vdut_shunt_mohm']}, "
                        f"R27 {config['vbat_shunt_mohm']} mOhm, "
                        f"battemu {'fitted' if config['battemu_fitted'] else 'not fitted'}")
        _, _, _bullet = ctx.record.measurement("bond_name", config['name'], ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        # the shunts BOND calibrated on its self test load, the difference from the
        # config is the board layout (or a wrong config, which fails the self test)
        names = ["vdut_shunt_cal_mohm"]
        if config['battemu_fitted']:
            names.append("vbat_shunt_cal_mohm")  # VBAT is not calibrated without it
        for name in names:
            _, _, _bullet = ctx.record.measurement(name.replace("_mohm", ""),
                                                   round(config[name], 1),
                                                   ResultAPI.UNIT_MILLIOHMS)
            self.log_bullet(_bullet)
        return ResultAPI.RECORD_RESULT_PASS

    def UPD020_verify(self):
        """ Verify BOND after the firmware update, see _reconnect_verify()
        - the update keeps the board config

        {"id": "UPD020_verify",         "enable": true, "delay": 24 },

        """
        ctx = self.item_start()  # always first line of test
        result = self._reconnect_verify(ctx)
        if result == ResultAPI.RECORD_RESULT_PASS:
            self.log_bullet("! ONLY RUN ONCE !")
        self.item_end(result)  # always last line of test

    def PROG800_usb_tree(self):
        """ USB Tree
        - this is debug code to learn about pyudev.Context()

        {"id": "PROG800_usb_tree",        "enable": true },

        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1')
        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1/1-0:1.0')
        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1/1-2')
        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1/1-2/1-2:1.0')
        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1/1-2/1-2:1.0/tty/ttyACM2')
        Device('/sys/devices/pci0000:00/0000:00:11.0/0000:02:03.0/usb1/1-2/1-2:1.1')
        """
        ctx = self.item_start()  # always first line of test

        context = pyudev.Context()
        for device in context.list_devices(subsystem='tty'):
            _node = str(device.device_node)
            if "ttyACM" in _node:
                self.logger.info(f"{device.device_node} {device.device_type}")
                self.logger.info(dir(device))
                self.logger.info(device.sys_path)
                self.logger.info(device.device_path)
                self.logger.info(device.subsystem)
                self.logger.info(device.parent)
                self.logger.info(device.traverse)
                self.logger.info(dir(device.properties))
                self.logger.info(device.properties.items)

        self.logger.info(
            "===============================================================================")

        self.item_end()  # always last line of test

    def PROG990_TEARDOWN(self):
        """ teardown for programming BOND

        """
        ctx = self.item_start()  # always first line of test
        if self.teensy is not None:
            self.teensy.close()  # a second close does nothing

        self.item_end()  # always last line of test

    def BOND000_SETUP(self):
        """ Setup for testing DUT

        {"id": "BOND000_SETUP",          "enable": true },

        """
        ctx = self.item_start()  # always first line of test

        # drivers are stored in the shared_state and are retrieved as,
        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
        if not (len(drivers) == 1):
            self.logger.error("Unexpected number of drivers: {}".format(drivers))
            self.log_bullet("Unexpected number of drivers")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        driver = drivers[0]  # this is a dict from hwdrv_teensy4

        id = driver["obj"]["unique_id"]  # save the id of the teensy4 for the record
        _, _, _bullet = ctx.record.measurement("teensy4_id", id, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)
        self.logger.info("Found teensy4: {} {}, chan {}".format(driver, id, self.chan))
        self.teensy = driver["obj"]["hwdrv"]
        _, _, _bullet = ctx.record.measurement("bond_name", driver["obj"]["name"],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self.expect(self.teensy.reset())   # set Teensy to a known good state

        self.item_end()  # always last line of test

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

        if not (1 <= ctx.item.hdr <= 4):
            self.logger.error(f"invalid header index, 1 <= {ctx.item.hdr} <= 4")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        response = self.expect(self.teensy.bond_max_hdr_adc_cal(ctx.item.hdr))

        success, _result, _bullet = ctx.record.measurement(f"adc_cal_hdr_{ctx.item.hdr}",
                                                           response['result']['mV'],
                                                           unit=ResultAPI.UNIT_MILLIVOLTS,
                                                           min=EXPECTED_MV - TOLERANCE_MV,
                                                           max=EXPECTED_MV + TOLERANCE_MV)
        self.log_bullet(_bullet)

        self.item_end(_result)  # always last line of test

    def BOND040_voltage_check(self):
        """ Check BOND voltage rails
        - these voltages are checked when BOND driver is installed, see
          the A4401_BOND.init() function.
        - the names of the voltages are "V6V", "V5V", "V3V3A", "V3V3D", see A4401_BOND.BIST_VOLTAGES

        {"id": "BOND040_voltage_check",      "enable": true, "voltage": "V6V" },

        """
        ctx = self.item_start()  # always first line of test
        measurement_results = []

        if ctx.item.voltage not in self.teensy.BIST_VOLTAGES:
            self.logger.error(
                f"invalid voltage name {ctx.item.voltage} not in {self.teensy.BIST_VOLTAGES}")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        response = self.expect(self.teensy.bist_voltage(ctx.item.voltage))

        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage}",
                                                           response['result']['mv'],
                                                           unit=ResultAPI.UNIT_MILLIVOLTS)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage}_pass",
                                                           response['result']['pass'],
                                                           unit=ResultAPI.UNIT_BOOLEAN)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        self.item_end(measurement_results)  # always last line of test

    def BOND050_vbat_check(self):
        """ Check VBAT at voltage, and self test load

            {"id": "BOND050_vbat_check",      "enable": true, "voltage_mv": 3000 },
        """
        ctx = self.item_start()  # always first line of test
        SELFTEST_LOAD_OHMS = 200.0
        TOLERANCE_V = 0.1
        TOLERANCE_MA = 1.0

        measurement_results = []

        self.expect(self.teensy.vbat_set(ctx.item.voltage_mv))
        self.expect(self.teensy.iox_selftest(True))
        self.expect(self.teensy.iox_vbat_con(True))

        self.sleep(0.01)

        response = self.expect(self.teensy.vbat_read())

        _v = float(round(response['result']['v'], 3))
        _min = round(ctx.item.voltage_mv / 1000.0 - TOLERANCE_V, 3)
        _max = round(ctx.item.voltage_mv / 1000.0 + TOLERANCE_V, 3)
        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage_mv}_V",
                                                           _v,
                                                           unit=ResultAPI.UNIT_VOLTS,
                                                           min=_min,
                                                           max=_max)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        _ima_expected = float(round(ctx.item.voltage_mv / SELFTEST_LOAD_OHMS, 1))
        _ma_measured = round(response['result']['ima'], 2)
        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage_mv}_mA",
                                                           _ma_measured,
                                                           unit=ResultAPI.UNIT_MILLIAMPS,
                                                           min=_ima_expected - TOLERANCE_MA,
                                                           max=_ima_expected + TOLERANCE_MA)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        self.expect(self.teensy.iox_vbat_con(False))
        self.expect(self.teensy.iox_selftest(False))

        self.item_end(measurement_results)  # always last line of test

    def BOND020_version(self):
        """ Get Bond firmware version

            {"id": "BOND020_version",        "enable": true },
        """
        ctx = self.item_start()  # always first line of test

        response = self.expect(self.teensy.version())

        success, _result, _bullet = ctx.record.measurement(None,
                                                           response['result']['version'],
                                                           unit=ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)
        self.item_end(_result)  # always last line of test

    def BOND060_vdut_check(self):
        """ Check VDUT at voltage, and self test load

            {"id": "BOND060_vdut_check",      "enable": true, "voltage_mv": 3000 },
        """
        ctx = self.item_start()  # always first line of test
        SELFTEST_LOAD_OHMS = 200.0
        TOLERANCE_V = 0.1
        TOLERANCE_MA = 1.0

        measurement_results = []

        self.expect(self.teensy.vdut_set(ctx.item.voltage_mv))
        self.expect(self.teensy.iox_selftest(True))
        self.expect(self.teensy.vdut_con(True))

        self.sleep(0.01)

        response = self.expect(self.teensy.vdut_read())

        _v = float(round(response['result']['v'], 3))
        _min = round(ctx.item.voltage_mv / 1000.0 - TOLERANCE_V, 3)
        _max = round(ctx.item.voltage_mv / 1000.0 + TOLERANCE_V, 3)
        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage_mv}_V",
                                                           _v,
                                                           unit=ResultAPI.UNIT_VOLTS,
                                                           min=_min,
                                                           max=_max)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        _ima_expected = float(round(ctx.item.voltage_mv / SELFTEST_LOAD_OHMS, 1))
        _ma_measured = round(response['result']['ima'], 2)
        success, _result, _bullet = ctx.record.measurement(f"{ctx.item.voltage_mv}_mA",
                                                           _ma_measured,
                                                           unit=ResultAPI.UNIT_MILLIAMPS,
                                                           min=_ima_expected - TOLERANCE_MA,
                                                           max=_ima_expected + TOLERANCE_MA)
        self.log_bullet(_bullet)
        measurement_results.append(_result)

        self.expect(self.teensy.vdut_con(False))
        self.expect(self.teensy.iox_selftest(False))

        self.item_end(measurement_results)  # always last line of test

    def BOND100_dac(self):
        """ Set BOND DAC pin

        {"id": "BOND100_dac",      "enable": true, "hdr": 1, "pin": 6, "mv": 3300 },

        """
        ctx = self.item_start()  # always first line of test

        if not (1 <= ctx.item.hdr <= 4):
            self.logger.error(f"invalid header index, 1 <= {ctx.item.hdr} <= 4")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.expect(self.teensy.bond_max_hdr_dac(ctx.item.hdr, ctx.item.pin, ctx.item.mv))

        self.item_end()  # always last line of test

    def BOND110_adc(self):
        """ read BOND ADC pin

        {"id": "BOND110_adc",            "enable": true, "hdr": 2, "pin": 14,
                                                       "min": 3200, "max": 3400 },

        """
        ctx = self.item_start()  # always first line of test

        if not (1 <= ctx.item.hdr <= 4):
            self.logger.error(f"invalid header index, 1 <= {ctx.item.hdr} <= 4")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        response = self.expect(self.teensy.bond_max_hdr_adc(ctx.item.hdr, ctx.item.pin))

        success, _result, _bullet = ctx.record.measurement(
            None, response['result']['mV'], min=ctx.item.min, max=ctx.item.max)
        self.log_bullet(_bullet)

        self.item_end(_result)  # always last line of test

    def BOND990_TEARDOWN(self):
        """ teardown BOND

        """
        ctx = self.item_start()  # always first line of test

        # back to the DUT safe state, also after an item stopped part way: VDUT and VBAT
        # disconnected, self test load off, header DACs 0V and header GPOs idle
        if self.teensy is not None:
            self.expect(self.teensy.reset())

        self.item_end()  # always last line of test
