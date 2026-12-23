#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2021-2023
Martin Guthrie

"""
import logging
from core.test_item import TestItem
from public.prism.api import ResultAPI
import subprocess
import os
import pyudev

from public.prism.drivers.teensy4.Teensy4 import Teensy4
from public.prism.drivers.teensy4.hwdrv_teensy4 import teensy_ports

DRIVER_TYPE = "TEENSY4_PROG"
DRIVER_TYPE_UPDATE = "TEENSY4_UPDATE"  # matches hwdrv_teensy4_update driver type

TEENSY4_ASSETS_PATH = "./public/prism/scripts/example/teensy4_v0/assets"

# teensy_loader_cli -w waits for a Teensy bootloader without a limit, and Prism can't interrupt it,
# keep these shorter than the item "timeout" in the script.  Programming takes a few seconds
PROG_TIMEOUT_S = 60  # PROG020_program, time for the operator to press the Teensy button
UPD_TIMEOUT_S = 20   # UPD010_update, each of the 2 attempts


# file and class name must match
class teensy4_P00xx(TestItem):
    """ Python Methods for Teensy 4

    This test script programs Teensy devices with driver code
    developed in public/prism/drivers/teensy4
    That driver contains the API for interfacing between Prism test scripts
    and the Teensy based interface board hardware.

    The Teensy (loaded software) is either,
    1) Fresh, or Memory Wiped, and runs the built in LED flash code.
       For this state use script teensy4_ProgFresh_0.scr
       Having multiple Teensy's connected over USB is not yet supported.

    2) Running the Prism Server code and thus has a serial port connection.
       For this state use script teensy4_Update_0.scr
       The serial port connection will be closed during update.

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

    def PROG000_SETUP(self):
        ctx = self.item_start()  # always first line of test

        # drivers are stored in the shared_state and are retrieved as,
        drivers = self.shared_state.get_drivers(self.chan, type=DRIVER_TYPE)
        if len(drivers) > 1:
            self.logger.error("Unexpected number of drivers: {}".format(drivers))
            self.log_bullet("Unexpected number of drivers")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return
        driver = drivers[0]

        msg = "teensy4: {}, chan {}".format(driver, self.chan)
        self.logger.info(msg)
        self.log_bullet(f"teensy4 {driver['type']} ch {self.chan}")

        self.item_end()  # always last line of test

    def PROG010_check(self):
        """ Check Teensy Connected

        {"id": "PROG010_check",          "enable": true },

        use lsusb to see if there is a Teensy attached, expected output,
            $ lsusb
            Bus 001 Device 053: ID 16c0:0483 Van Ooijen Technische Informatica Teensyduino Serial
            Bus 001 Device 051: ID 16c0:0486 Van Ooijen Technische Informatica Teensyduino RawHID
            Bus 005 Device 023: ID 16c0:0478 Van Ooijen ... Teensy Halfkay Bootloader

        Note,
            - When 'Serial', likely this is a Teensy that was previously programmed.
            - when 'RawHID', likely this is a fresh Teensy - never programmed, or has been reset.
            - when 'Halfkay Bootloader', the Teensy button was pressed, a memory wiped Teensy
              is only on USB after that.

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
        - the file argument assume path TEENSY4_ASSETS_PATH

        {"id": "PROG020_program",        "enable": true, "file": "teensy4_server.ino.hex",
                                         "timeout": 90 },

        """
        ctx = self.item_start()  # always first line of test
        file_path = os.path.join(TEENSY4_ASSETS_PATH, ctx.item.file)

        if not os.path.isfile(file_path):
            self.log_bullet("file not found")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(f"{ctx.item.file}")
        self.log_bullet("Press Teensy Button")

        # one Teensy CLI loader at a time, released even if the item is stopped
        with self.shared_lock(DRIVER_TYPE):
            try:
                result = subprocess.run(['./public/prism/drivers/teensy4/server/teensy_loader_cli',
                                         '--mcu=TEENSY41',
                                         '-w',
                                         '-v',
                                         '-s',
                                         file_path],
                                        stdout=subprocess.PIPE,
                                        timeout=PROG_TIMEOUT_S).stdout.decode('utf-8')
            except subprocess.TimeoutExpired as e:  # the loader is stopped
                self.logger.error(f"{e} {e.output}")
                self.log_bullet("no Teensy bootloader, press the program button")
                self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
                return
        self.logger.info(result)

        # expected output looks like,
        #   Teensy Loader, Command Line, Version 2.2
        #   Read ".../teensy4_v0/assets/teensy4_server.ino.hex": 70656 bytes, 0.9% usage
        #   Waiting for Teensy device...
        #    (hint: press the reset button)
        #   Found HalfKay Bootloader
        #   Read ".../teensy4_v0/assets/teensy4_server.ino.hex": 70656 bytes, 0.9% usage
        #   Programming..................................................................
        #   Booting

        # check for some key words to confirm success
        if not result.count('Programming'):
            self.log_bullet("Unexpected Programming")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        if not result.count('Booting'):
            self.log_bullet("Unexpected Booting")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.item_end()  # always last line of test

    def PROG030_verify(self):
        """ Verify Teensy
        - by verifying that we can install instance of driver

        {"id": "PROG030_verify",         "enable": true },

        """
        ctx = self.item_start()  # always first line of test
        self.log_bullet(f"{ctx.item.delay}s wait for boot")
        self.sleep(ctx.item.delay)
        self.check_abort()  # Teensy may still be booting, init() would wait for it
        self.log_bullet("done wait")

        port_candidates = teensy_ports()
        self.logger.info("Serial Ports to look for Teensy {}".format(port_candidates))

        found_teensy = False
        for port, _usb_path in port_candidates:
            self.logger.info("Trying teensy at {}...".format(port))

            # create an instance of Teensy(), PROG990_TEARDOWN closes it
            self.teensy = Teensy4(port, loggerIn=logging.getLogger("teensy.try"))
            success = self.teensy.init()
            if not success:
                self.log_bullet("Failed init")
                self.logger.error("failed on {}...".format(port))
                self.teensy.close()

            else:
                self.log_bullet("Found teensy")
                found_teensy = True
                break

        if not found_teensy:
            self.log_bullet("Teensy not found")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        result = self.expect(self.teensy.unique_id())

        unique_id = result['result']['unique_id']
        _, _, _bullet = ctx.record.measurement("teensy4_id", unique_id, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        result = self.expect(self.teensy.version())

        version = result['result']['version']
        _, _, _bullet = ctx.record.measurement("teensy4_version", version, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self.teensy.close()
        self.item_end()  # always last line of test

    def UPD000_SETUP(self):
        """ Setup teensy for Update (means its already running a Teensy4 server firmware)
        - the driver is hwdrv_teensy4_update, it accepts any firmware version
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
        driver = drivers[0]  # this is a dict from hwdrv_teensy4_update

        id = driver["obj"]["unique_id"]  # save the id of the teensy4 for the record
        _, _, _bullet = ctx.record.measurement("teensy4_id", id, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)
        self.logger.info("Found teensy4: {} {}, chan {}".format(driver, id, self.chan))

        _, _, _bullet = ctx.record.measurement("teensy4_version_old", driver["obj"]["fw_version"],
                                               ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self._teensy_usb_path = driver["obj"]["usb_path"]  # cache for after update reconnect
        # self._teensy_port = driver["obj"]["port"]  # cache for after update reconnect
        self.teensy = driver["obj"]["hwdrv"]

        self.item_end()  # always last line of test

    def UPD010_update(self):
        """ Update the teensy Firmware

        - Teensys are updated one at a time, the item timeout includes the wait for the others

        {"id": "UPD010_update",         "enable": true, "file": "teensy4_server.ino.hex",
                                        "timeout": 180 },

        :return:
        """
        ctx = self.item_start()  # always first line of test

        file_path = os.path.join(TEENSY4_ASSETS_PATH, ctx.item.file)
        if not os.path.isfile(file_path):
            self.log_bullet("file not found")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet(f"{ctx.item.file}")

        # block other instances from reboot/Teensy CLI loader,
        # released even if the item is stopped
        with self.shared_lock(DRIVER_TYPE):
            self.check_abort()  # stopped while it waited for the others, leave this Teensy as it is

            # close teensy connection, its going to get rebooted
            self.logger.info("reboot_to_bootloader")
            self.expect(self.teensy.reboot_to_bootloader())

            self.teensy.close()

            # Teensy is in its bootloader now, without a serial port the update script does not find
            # it again.  So program it, and try a failed write again, also when the item is stopped
            attempts = 2
            success = False
            while attempts:
                # NOTE: there is a bug somewhere, so we have to try this twice!
                #       see https://forum.pjrc.com/threads/69236-TeensyLoader-CLI-issues

                try:
                    result = subprocess.run(
                        ['./public/prism/drivers/teensy4/server/teensy_loader_cli',
                         '--mcu=TEENSY41',
                         '-w',
                         '-v',
                         file_path],
                        stdout=subprocess.PIPE,
                        timeout=UPD_TIMEOUT_S).stdout.decode('utf-8')
                except subprocess.TimeoutExpired as e:  # the loader is stopped
                    self.logger.error(f"{e} {e.output}")
                    self.check_abort()  # no bootloader found, don't wait for it again
                    attempts -= 1
                    continue
                self.logger.info(result)

                # expected output looks like,
                #   Teensy Loader, Command Line, Version 2.2
                #   Read ".../teensy4_v0/assets/teensy4_server.ino.hex": 70656 bytes, 0.9% usage
                #   Waiting for Teensy device...
                #    (hint: press the reset button)
                #   Found HalfKay Bootloader
                #   Read ".../teensy4_v0/assets/teensy4_server.ino.hex": 70656 bytes, 0.9% usage
                #   Programming..................................................................
                #   Booting

                # check for some keywords to confirm success
                if result.count('Programming') and result.count('Booting'):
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
        - '/devices/.../usb1/1-2/1-2.1/1-2.1:1.0/tty/ttyACM3' -> '/devices/.../usb1/1-2/1-2.1'
        - the USB device path is set by the hub port, so it is the same after the
          Teensy re-enumerates, even when the ttyACM number changes
        """
        return os.path.dirname(tty_device_path.split('/tty/')[0])

    def _find_matching_ttyACM_from_usb_path(self, ref_path):
        """ Find the Teensy port on the same USB device path as ref_path
        - only Teensy ports are considered, see teensy_ports()

        :param ref_path: tty device path of the Teensy before the update
        :return: port (example /dev/ttyACM0), or None
        """
        ref_usb = self._usb_device_path(ref_path)
        for port, device_path in teensy_ports():
            self.logger.info(f"{port}, {device_path}")
            if self._usb_device_path(device_path) == ref_usb:
                return port

        return None

    def UPD020_verify(self):
        """ Verify Teensy
        - by verifying that we can re-install instance of driver after the update
        - this is difficult because on USB re-enumeration teensy may be on a different
          serial port.  So use the usb_path to find the correct port.

        {"id": "UPD020_verify",         "enable": true, "delay": 5 },

        """
        ctx = self.item_start()  # always first line of test

        # Teensy should be re-enumerating on USB, using a simple delay to let that happen
        self.log_bullet(f"{ctx.item.delay}s wait for boot")
        self.sleep(ctx.item.delay)
        self.check_abort()  # Teensy may still be booting, init() would wait for it
        self.log_bullet("done wait")

        port = self._find_matching_ttyACM_from_usb_path(self._teensy_usb_path)
        if port is None:
            self.log_bullet("Failed find port")
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.logger.info("Trying teensy at {}...".format(port))

        # the same instance, so Prism closes the port when it closes the driver
        self.teensy.set_port(port)
        success = self.teensy.init()
        if not success:
            self.log_bullet("Failed init")
            self.logger.error("failed on {}...".format(port))
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
            return

        self.log_bullet("Found teensy")

        result = self.expect(self.teensy.unique_id())

        unique_id = result['result']['unique_id']
        _, _, _bullet = ctx.record.measurement("teensy4_id", unique_id, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        result = self.expect(self.teensy.version())

        version = result['result']['version']
        _, _, _bullet = ctx.record.measurement("teensy4_version", version, ResultAPI.UNIT_STRING)
        self.log_bullet(_bullet)

        self.log_bullet("! ONLY RUN ONCE !")
        self.item_end()  # always last line of test

    def PROG990_TEARDOWN(self):
        """ teardown for programming Teensy

        {"id": "PROG990_TEARDOWN",      "enable": true },

        """
        ctx = self.item_start()  # always first line of test
        if self.teensy is not None:
            self.teensy.close()  # a second close does nothing

        self.item_end()  # always last line of test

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
