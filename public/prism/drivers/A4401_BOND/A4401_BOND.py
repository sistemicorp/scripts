#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2023-2026
Owen Li, Martin Guthrie

"""
import errno
import io
import os
import traceback
import json
import jstyleson
import threading
import re
import struct
import time
from simple_rpc import Interface
from simple_rpc.io import write as simple_rpc_write
from serial import SerialException, SerialTimeoutException

try:
    # run locally
    from stublogger import StubLogger
except ImportError:
    # run from prism
    from public.prism.drivers.common.stublogger import StubLogger

DRIVER_TYPE = "A4401_BOND"
DRIVER_TYPE_PROG = "A4401_BOND_PROG"
DRIVER_TYPE_UPDATE = "A4401_BOND_UPDATE"


class PortInUseError(SerialException):
    """ The serial port is locked by another script or program """


def _raise_on_short_read(connection):
    """ Make a read on the simpleRPC serial port raise SerialTimeoutException when it times out
    - with a timeout, pyserial returns fewer bytes than asked for. simple_rpc then raises
      struct.error, or for a string answer keeps reading empty bytes forever

    :param connection: the serial port of a simple_rpc Interface
    """
    serial_read = connection.read

    def read(size=1):
        data = serial_read(size)
        if len(data) < size:
            raise SerialTimeoutException(f"no answer within {connection.timeout} s")
        return data

    connection.read = read


def _limit_time(serial_read, timeout_s):
    """ A read for the simpleRPC handshake, it raises SerialTimeoutException when the handshake
    takes longer than timeout_s from its first byte
    - a Teensy with another sketch can print text all the time.  Every read then gets its byte,
      and simple_rpc looks for the end of the text forever

    :param serial_read: read method of the serial port
    :param timeout_s: time limit in seconds, a handshake takes milliseconds
    :return: read method to use for the handshake only
    """
    deadline = None

    def read(size=1):
        nonlocal deadline
        data = serial_read(size)
        if deadline is None:
            deadline = time.monotonic() + timeout_s
        elif time.monotonic() > deadline:
            raise SerialTimeoutException(f"no simpleRPC server, still sending after {timeout_s} s")
        return data

    return read


def _no_duplicate_keys(pairs):
    """ json object_pairs_hook, a repeated key (header or pin number) is an error
    - json keeps only the last value of a repeated key, the earlier entry would be dropped
    """
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key '{key}'")
        obj[key] = value

    return obj


def _open_rpc(port, timeout_s):
    """ Open a simpleRPC Interface whose reads time out
    - simple_rpc 2.4.2 opens the serial port with no timeout, a read then waits forever
      for a board that stays on USB but stops answering
    - the handshake is also limited to timeout_s, see _limit_time()
    - the port is locked (exclusive) until it is closed.  The lock only stops programs that
      also ask for it, so everything that opens a Teensy port must open it exclusive

    :param port: serial port
    :param timeout_s: read timeout in seconds
    :return: simple_rpc Interface
    :raises PortInUseError: another script or program has the port open
    """
    rpc = Interface(port, autoconnect=False)
    rpc._connection.timeout = timeout_s
    rpc._connection.exclusive = True
    _raise_on_short_read(rpc._connection)
    serial_read = rpc._connection.read
    rpc._connection.read = _limit_time(serial_read, timeout_s)
    try:
        rpc.open()
        rpc._connection.read = serial_read

    except Exception as e:
        rpc._connection.close()
        # simple_rpc raises a plain IOError, the pyserial error is its context
        if getattr(e.__context__, "errno", None) == errno.EWOULDBLOCK:
            raise PortInUseError(f"{port} is in use by another script or program") from e
        raise

    return rpc


class A4401_BOND:
    """ BOND (a4401) Teensy 4.1 simpleRPC based driver

    Adding new RPC calls...

    1) Write the RPC function in the matching server/teensy4_server module (*.cpp), and
       declare it in the module header. See rpc_helpers.h for the shape of an RPC function.
    2) Export the function by adding a name and description to interface() in loop(),
       teensy4_server.ino.
    3) Write a method in this class that calls it with self._call().
    4) Add the command to A4401_BOND_cli.py and test it there.
    5) Call it from your test script, see scripts/example/BOND_v0/bond_P00xx.py

    version.h:
    ----------
    There is a version for teensy4_server.ino and for the python code. The version number must be
    the same for testing to run.

    Header definition file:
    -----------------------
    A JSON-like file (// comments allowed) maps each DUT header pin to a MAX11311 port and mode,
    see pogo_hdr_definition._json. A pin may have several modes on different ports, for example
    {"mode": "ADC,GPO", "port": "6,9"}. The header APIs take a header and pin, and look up the
    port for the requested mode.

    """
    GPIO_MODE_INPUT = "INPUT"
    GPIO_MODE_OUTPUT = "OUTPUT"
    GPIO_MODE_INPUT_PULLUP = "INPUT_PULLUP"
    GPIO_MODE_LIST = [GPIO_MODE_INPUT, GPIO_MODE_OUTPUT, GPIO_MODE_INPUT_PULLUP]

    JIG_CLOSE_GPIO = 6  # BUTTON1 GPIO number for Jig Closed detect, set to None if not using
    SPI_XFER_MAX_BYTES = 64  # most bytes in one spi_xfer() call, firmware limit
    JIG_CLOSED_STATE = 1  # BUTTON1 reads 1 when the jig is closed

    GPIO_NUMBER_MIN = 0
    GPIO_NUMBER_MAX = 41

    BIST_VOLTAGES = ["V6V", "V5V", "V3V3A", "V3V3D", "V2V5NEG"]

    HDR_NUMBERS = [1, 2, 3, 4]
    HDR_PORT_MIN = 0
    HDR_PORT_MAX = 10  # port 11 is reserved for the self test reference
    HDR_PORT_CAL = 11
    HDR_VBUS = 3
    HDR_VBUS_PORT = 9
    # ports the driver always configures, they are not in the header definition file
    # - port 11 of every header reads the 2.5V reference for self test
    # - HDR3 port 9 drives the VBUS relay for the External USB-C, see vbus_en()
    HDR_FIXED_PORTS = {1: {"ADC": [HDR_PORT_CAL]},
                       2: {"ADC": [HDR_PORT_CAL]},
                       3: {"ADC": [HDR_PORT_CAL], "GPO": [HDR_VBUS_PORT]},
                       4: {"ADC": [HDR_PORT_CAL]}}
    HDR_MODES = ["ADC", "DAC", "GPO", "GPI"]
    HDR_MODES_NONE = [None, "null", "None", "none"]
    HDR_DAC_MV_MAX = 10000
    HDR_GPI_MV_MAX = 2500

    # board config (population options), stored on BOND, see bond_config_set()
    SHUNT_MOHM_MIN = 1
    SHUNT_MOHM_MAX = 1000
    SHUNT_MOHM_CHOICES = [200, 50]  # fitted R27/R50 values, the first is the default
    # power up jig check, see bond_config_jig_set()
    JIG_CHECK_OFF = 0          # no check, the default
    JIG_CHECK_CLOSED_HIGH = 1  # BUTTON1 reads 1 when the jig is closed (JIG_CLOSED_STATE 1)
    JIG_CHECK_CLOSED_LOW = 2   # BUTTON1 reads 0 when the jig is closed
    JIG_CHECK_CHOICES = [JIG_CHECK_OFF, JIG_CHECK_CLOSED_HIGH, JIG_CHECK_CLOSED_LOW]
    # BOND name, picks the BONDs of a station, see bond_config_set() and hwdrv_A4401_BOND
    NAME_MAX = 15
    NAME_DEFAULT = "EXAMPLE"  # a BOND with no name set (new, or firmware before 0.4.0)
    NAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,15}")
    NAME_ALL = "BOND_ALL"  # in script arguments: every BOND, whatever its name, never set

    # current readings, the INA226 shunt input is 81.92 mV full scale, and the firmware uses a
    # 1 A current range for every shunt
    SHUNT_UV_MAX = 81920
    CURRENT_MA_MAX = 1000
    # BOND rounds the INA226 calibration down, its highest reading is up to 1.1 mA lower
    CURRENT_MA_MARGIN = 1.5

    LDO_MV_MIN = 600
    LDO_MV_MAX = 3900

    VBAT_MV_MIN = 1500
    VBAT_MV_MAX = 5000
    VBAT_MV_STEP = 50

    # RPC read timeout, the slowest RPC is the battery emulator calibration, a few seconds.
    # read_adc() adds its sampling time.
    RPC_TIMEOUT_S = 20.0

    # For Teensy FW version checking the SAME (c code) header file that created the Teensy4
    # firmware is used to check if that firmware is now running (deployed) on Teensy4.
    # if that FW is not running, there is probably a problem!  See method init().
    _version_file = os.path.join(os.path.dirname(__file__), "server/teensy4_server/version.h")

    def __init__(self, port, loggerIn=None, header_def_filename=None, name=None):
        """
        :param port: serial port
        :param loggerIn: logger
        :param header_def_filename: header definition file, see init()
        :param name: None or NAME_ALL (any BOND), or init() fails on a BOND with another name
                     (name_mismatch is set)
        """

        if loggerIn:
            self.logger = loggerIn
        else:
            self.logger = StubLogger()

        self._header_def_filename = header_def_filename
        self._name = name
        self.name_mismatch = None  # BOND name read by init() when it is not name
        self.config = None  # board config read by init(), see bond_config_get()

        self._lock = threading.Lock()
        self.port = port
        self.rpc = None
        self._closed_reason = None  # why _call() closed the port, see _call()
        self.port_in_use = False  # the last connect() failed, the port is in use elsewhere
        self.fw_mismatch = None  # firmware version read by init() when it is not my_version
        self.init_error = None  # why init() failed, after the version and name checks passed
        self.a44BOND_max_config = None
        self._hdr_pins = {}  # {hdr: {pin: {mode: port}}}, from the header definition file
        self._jig_closed_last = None

        self.my_version = self._get_version()
        self.logger.info(f"version {self.my_version}")

    def set_port(self, port):
        self.port = port

    def init(self, skip_max11311=False, configure_headers=True):
        """ Init Teensy SimpleRPC connection

        :param skip_max11311: True/False, skips the header definition file entirely.
                              Allows access to other functions (used after FW update)
        :param configure_headers: False reads and checks the header definition file, but does
                              not send it to BOND, BOND keeps its previous configuration
        - with a name (see __init__), a BOND with another name fails before it is configured,
          name_mismatch holds its name
        - init_error holds the reason when a BOND with the right version and name fails
        :return: <True/False> whether Teensy SimpleRPC connection was created
        """
        self.init_error = None
        self.logger.info(f"installing BOND on port {self.port} using {self._header_def_filename}")
        if not skip_max11311 and self._header_def_filename is None:
            self.logger.error("MAX11311 port definition file must be specified")
            return False

        if not self.connect():
            return False

        version_response = self.version()
        if not version_response["success"]:
            self.logger.error("Unable to get version")
            return False

        if self.my_version != version_response["result"]["version"]:
            if "bist_voltage" not in self.list():  # every BOND firmware has it
                self.logger.info(f"{self.port} is not a BOND")
                return False
            if self._other_bond():
                return False
            self.fw_mismatch = version_response["result"]["version"]
            self.logger.error("version does not match, "
                              f"Python: {self.my_version} "
                              f"Arduino: {version_response['result']['version']}")
            return False

        if not self._read_config():
            return False

        if self._name not in (None, self.NAME_ALL) and not self._name_check():
            return False

        status_response = self.status()
        if not status_response["success"]:
            self.logger.error("Unable to get status")
            self.init_error = "unable to get status"
            return False
        if status_response["result"]["setup_fail_code"] != 0:
            self.logger.error(f'setup_fail_code {status_response["result"]["setup_fail_code"]}')
            self.init_error = (f'setup_fail_code {status_response["result"]["setup_fail_code"]}, '
                               "see the driver README.md")
            return False

        if not self._jig_close_check():
            self.init_error = f"jig closed GPIO {self.JIG_CLOSE_GPIO} init"
            return False

        if not skip_max11311:
            if not self._load_config(self._header_def_filename):
                self.init_error = (f"header definition file {self._header_def_filename} is "
                                   "missing or not valid, see the log")
                return False

            if configure_headers and not self._init_maxs():
                self.logger.error("Failed to init MAX11311 pins")
                self.init_error = "MAX11311 pins init, see the log"
                return False

        # check bist voltages
        for _v in self.BIST_VOLTAGES:
            status_response = self.bist_voltage(_v)
            if not status_response["success"]:
                self.logger.error(f"bist_voltage {_v} {status_response}")
                self.init_error = f"bist_voltage {_v}"
                return False

            if not status_response["result"]["pass"]:
                self.logger.error(f"bist_voltage {_v} {status_response}")
                self.init_error = f"bist_voltage {_v}"
                return False

        status_response = self.reset()
        if not status_response["success"]:
            self.logger.error(f"reset {status_response}")
            self.init_error = "reset"
            return False

        # finally, all is well
        self.logger.info("Installed A4401BOND on port {}".format(self.port))
        return True

    def connect(self):
        """ Open the simpleRPC connection only
        - no version check and no setup, any BOND firmware version is accepted
        - used on its own by the firmware update (hwdrv_A4401_BOND_update), where the
          running firmware may be a different version than this driver

        :return: <True/False> whether the connection is open, port_in_use tells a port that is
                 open in another script or program from other failures
        """
        if self.rpc is not None:
            return True

        self.port_in_use = False
        try:
            self.rpc = _open_rpc(self.port, self.RPC_TIMEOUT_S)
            self._closed_reason = None

        except PortInUseError as e:
            self.logger.error(e)
            self.port_in_use = True
            return False

        except Exception as e:
            self.logger.error(e)
            return False

        return True

    def close(self):
        """  Close connection

        :return:
        """
        if self.rpc is None:
            return True

        self.logger.info(f"closing {self.port}")
        try:
            self.rpc.close()
        except (SerialException, OSError) as e:
            self.logger.error(e)
        self.rpc = None
        return True

    # ----------------------------------------------------------------------------------------------
    # Helper Functions
    #
    # - function names should all begin with "_"
    # - functions are all private to this class

    def _call(self, method, *args, squelch=False, timeout_s=None):
        """ Call an RPC method on BOND

        :param method: RPC method name
        :param args: RPC arguments
        :param squelch: True does not log the call or a successful answer
        :param timeout_s: read timeout in seconds, None is RPC_TIMEOUT_S
        :return: {'success': <True/False>, 'method': <method>, 'result': {...}}
        """
        with self._lock:
            if not squelch:
                self.logger.info(f"{method} {args}" if args else method)

            if self.rpc is None:
                if self._closed_reason:
                    return self._error(method, f"not connected, {self._closed_reason}")
                return self._error(method, "not connected")

            timeout_s = timeout_s or self.RPC_TIMEOUT_S
            deadline = time.monotonic() + timeout_s
            sent = False
            try:
                connection = getattr(self.rpc, "_connection", None)  # the simple_rpc serial port
                if connection is not None and connection.timeout != timeout_s:
                    connection.timeout = timeout_s

                self._check_args(method, args)
                sent = True
                answer = self.rpc.call_method(method, *args)

            except SerialTimeoutException as e:
                # a late answer could be read as the answer to a later RPC, close the port.
                # No reconnect: a BOND that stopped answering would make every later call wait
                # for the timeout.  Later calls fail with "not connected, ..." until the driver
                # is opened again (Prism opens drivers when the script is loaded)
                self.logger.error(f"{method}: {e}, closing {self.port}")
                self._close_port(f"{method} timed out")
                return self._error(method, f"{e}, {self._closed_reason}")

            except (SerialException, OSError, ValueError, TypeError, OverflowError,
                    struct.error) as e:
                self.logger.error(f"{method}: {e}")
                return self._error(method, str(e))

            except BaseException:  # Prism's forced stop, or Ctrl-C
                if sent:
                    self._drop_answer(method, connection, deadline)
                raise

            return self._rpc_validate(answer, squelch)

    def _drop_answer(self, method, connection, deadline):
        """ Read the rest of the answer of a call that was stopped, a string that ends with 0
        - left in the port, every later RPC would return the answer of the one before it
        - the port stays open for the teardown.  It is closed when the answer does not come

        :param deadline: time.monotonic() at which the call times out
        """
        try:
            connection.timeout = max(deadline - time.monotonic(), 0.1)
            while connection.read(1) != b"\0":
                if time.monotonic() > deadline:
                    raise SerialTimeoutException("no end of the answer")
        except BaseException as e:
            self.logger.error(f"{method}: {e}, closing {self.port}")
            self._close_port(f"{method} was stopped")

    def _close_port(self, reason):
        """ Close the port, later calls fail with "not connected, ..." """
        self._closed_reason = (f"{self.port} closed after {reason}, "
                               "check the BOND, then load the script again")
        try:
            self.rpc.close()
        except (SerialException, OSError) as e:
            self.logger.error(e)
        self.rpc = None

    def _check_args(self, method, args):
        """ Encode the RPC arguments like simple_rpc does, without sending them
        - simple_rpc sends the method number before it encodes the arguments.  With an argument
          that can't be encoded (out of range, None, text for a number) BOND would wait for it,
          and take the first bytes of the next RPC, for example a reset(), as the argument
        - an unknown method, or the wrong number of arguments, fails in call_method() before
          anything is sent

        :raises: struct.error, ValueError, TypeError or OverflowError for a bad argument
        """
        device = self.rpc.device
        parameters = device['methods'].get(method, {}).get('parameters', [])
        for parameter, arg in zip(parameters, args):
            simple_rpc_write(io.BytesIO(), device['endianness'], device['size_t'],
                             parameter['fmt'], arg)

    def _error(self, method, error):
        return {'success': False, 'method': method, 'result': {'error': error}}

    def _load_config(self, header_def_filename):
        """ Read and check the json-like header definition file

        Sets self.a44BOND_max_config and self._hdr_pins
        :return: True/False
        """
        self.logger.info(f"Attempting to read MAX11311 config from {header_def_filename}...")
        if not os.path.exists(header_def_filename):
            self.logger.error(f"Header pin definition filename {header_def_filename} "
                              "does not exist")
            return False

        try:
            with open(header_def_filename) as f:
                config = jstyleson.loads(f.read(), object_pairs_hook=_no_duplicate_keys)

        except Exception as e:
            self.logger.error(e)
            self.logger.error(traceback.format_exc())
            return False

        hdr_pins = {}
        for k, v in config.items():
            if not k.isdigit():
                continue

            hdr = int(k)
            if hdr not in self.HDR_NUMBERS:
                self.logger.error(f"HDR {k}, invalid header number")
                return False

            for key, limit in [("gpo_mv", self.HDR_DAC_MV_MAX), ("gpi_mv", self.HDR_GPI_MV_MAX)]:
                if not isinstance(v.get(key), int) or not (0 <= v[key] <= limit):
                    self.logger.error(f"HDR {k}, {key} must be an int 0 to {limit}")
                    return False

            pins = {}
            ports_used = {}
            for pin, pin_config in v.items():
                # some items in the JSON are not pins, skip them
                if not pin.isdigit():
                    continue

                pins[int(pin)] = {}
                mode, port = pin_config.get("mode"), pin_config.get("port")
                if mode in self.HDR_MODES_NONE:
                    continue

                modes = [m.strip() for m in str(mode).split(",")]
                try:
                    ports = [int(p) for p in str(port).split(",")]
                except ValueError:
                    self.logger.error(f"HDR {k}, pin {pin}, invalid port {port}")
                    return False

                if len(ports) != len(modes):
                    self.logger.error(f"HDR {k}, pin {pin}, modes and ports must be equal lengths")
                    return False

                for m, p in zip(modes, ports):
                    if m not in self.HDR_MODES:
                        self.logger.error(f"HDR {k}, pin {pin}, invalid mode {m}")
                        return False
                    if not (self.HDR_PORT_MIN <= p <= self.HDR_PORT_MAX):
                        self.logger.error(f"HDR {k}, pin {pin}, port {p} not "
                                          f"{self.HDR_PORT_MIN}-{self.HDR_PORT_MAX}")
                        return False
                    if p in sum(self.HDR_FIXED_PORTS[hdr].values(), []):
                        self.logger.error(f"HDR {k}, pin {pin}, port {p} is reserved for BOND")
                        return False
                    if p in ports_used:
                        self.logger.error(f"HDR {k}, pin {pin}, port {p} already used by "
                                          f"pin {ports_used[p]}")
                        return False
                    if m in pins[int(pin)]:
                        self.logger.error(f"HDR {k}, pin {pin}, mode {m} used twice")
                        return False
                    ports_used[p] = pin
                    pins[int(pin)][m] = p

            hdr_pins[hdr] = pins

        self.a44BOND_max_config = config
        self._hdr_pins = hdr_pins
        return True

    def _init_maxs(self):
        """ Send the header definition to BOND, and optionally recalibrate the battery emulator

        :return: True/False
        """
        for hdr, pins in self._hdr_pins.items():
            ports = {m: list(self.HDR_FIXED_PORTS[hdr].get(m, [])) for m in self.HDR_MODES}
            for pin, modes in pins.items():
                for m, p in modes.items():
                    ports[m].append(p)
            for m in ports:
                ports[m].sort()
            self.logger.info(f"HDR {hdr} ports {ports}")

            config = self.a44BOND_max_config[str(hdr)]
            answer = self._call('bond_max_hdr_init', hdr,
                                ports["ADC"], len(ports["ADC"]),
                                ports["DAC"], len(ports["DAC"]),
                                ports["GPO"], len(ports["GPO"]),
                                ports["GPI"], len(ports["GPI"]),
                                config["gpo_mv"], config["gpi_mv"])
            if not answer['success']:
                self.logger.error(f"failed to init: {answer}")
                return False

        # BOND calibrates the battery emulator at power up, this repeats it
        if self.a44BOND_max_config.get('calibrate_battery_emulator', False):
            self.logger.info("Calibrating Battery Emulator...")
            answer = self._call('bond_batt_emu_cal')
            if not answer['success']:
                self.logger.error(f"bond_batt_emu_cal failed: {answer}")
                return False
            self.logger.info("Calibrating Battery Emulator completed")

        return True

    def _get_version(self):
        """ Get Version from version.h
        - The version of the "RPC server" running on Teensy, is expected to be the
          same version of this Python code.  If there is a difference, then
          something is out of sync.  init() will fail if the versions do not match.
        - The Teensy Arduino Code uses version.h to set its version.  This function
          reads that same file to get the expected version running on Teensy.

        Expected version.h file contents, no other pattern is accounted for,
        !!no other lines or comments are allowed!!
            #define VERSION "1.0.0"
        Extract "1.0.0"

        :return: <version>|"ERROR"
        """
        regex = r"\d+\.\d+\.\d+"

        with open(self._version_file) as f:
            s = f.read()

        m = re.findall(regex, s)
        if not m:
            self.logger.error(f"Unable to find version in {self._version_file}: {s}")
            return "ERROR"

        return m[0]

    @classmethod
    def name_valid(cls, name):
        """ True when name is a valid BOND name: 1 to NAME_MAX characters, A-Z a-z 0-9 _ - .
        """
        return isinstance(name, str) and cls.NAME_PATTERN.fullmatch(name) is not None

    @classmethod
    def name_settable(cls, name):
        """ True when name can be written to BOND: name_valid() and not NAME_ALL
        """
        return cls.name_valid(name) and name != cls.NAME_ALL

    def config_summary(self):
        """ One line summary of the board config read by init(), for logs and notices
        """
        c = self.config
        if not c:
            return "config not read"
        return (f"name {c.get('name')}, R50 {c.get('vdut_shunt_mohm')} R27 "
                f"{c.get('vbat_shunt_mohm')} mOhm (cal {c.get('vdut_shunt_cal_mohm', 0):.1f} "
                f"{c.get('vbat_shunt_cal_mohm', 0):.1f}), battemu "
                f"{'fitted' if c.get('battemu_fitted') else 'not fitted'}, "
                f"jig_check {c.get('jig_check')}")

    def _read_config(self):
        """ init(): read the board config into self.config, and log it
        """
        answer = self.bond_config_get()
        if not answer["success"]:
            self.logger.error(f"Unable to get the BOND config {answer}")
            return False
        self.config = answer["result"]
        self.logger.info(f"BOND {self.port} {self.config_summary()}")
        return True

    def _name_check(self):
        """ init(): the BOND name must be the name this driver was made with
        - checked before the BOND is configured, a BOND of another station is left as it is
        """
        bond_name = self.config.get("name")
        if bond_name != self._name:
            self.name_mismatch = bond_name
            self.logger.info(f"BOND name {bond_name}, looking for {self._name}")
            return False
        return True

    def _other_bond(self):
        """ init(): with another firmware version, True when it is a BOND with another name
        - a BOND of another jig can run the firmware version of its own driver copy, it must not
          be reported as a BOND to update.  A firmware before 0.4.0 has no name, it is reported
        """
        if self._name in (None, self.NAME_ALL):
            return False
        answer = self.bond_config_get()
        if not answer["success"] or not answer["result"].get("name"):
            return False
        self.config = answer["result"]
        return not self._name_check()

    def _jig_close_check(self):
        if self.JIG_CLOSE_GPIO is None:
            self.logger.info("Jig Closed Detector not defined (None)")
            return True

        if not (self.GPIO_NUMBER_MIN <= self.JIG_CLOSE_GPIO <= self.GPIO_NUMBER_MAX):
            self.logger.error(f"Invalid Jig Closed GPIO {self.JIG_CLOSE_GPIO}")
            return False

        answer = self.init_gpio(self.JIG_CLOSE_GPIO, self.GPIO_MODE_INPUT_PULLUP)
        if not answer['success']:
            self.logger.error(f"Jig Closed GPIO init failed {answer}")
            return False
        return True

    def _rpc_validate(self, answer, squelch=False):
        try:
            answer = json.loads(answer)
            if answer["success"]:
                if not squelch:
                    self.logger.info(answer)
            else:
                self.logger.error(answer)

        except Exception as e:
            self.logger.error(answer)
            self.logger.error(e)
            answer = {"success": False, "result": {"error": f"invalid response: {e}"}}

        return answer

    def _read_current(self, method, avg, shunt):
        """ vdut_read()/vbat_read(), an error when the current is over range
        - BOND returns the highest current it can measure for every current above it, with
          success True, so a max limit above it would never fail
        - without the calibrated shunt (init() not called, or no calibration) it is not checked

        :param method: vdut_read|vbat_read
        :param avg: samples to average
        :param shunt: config key of the calibrated shunt, vdut_shunt_cal_mohm|vbat_shunt_cal_mohm
        :return: the RPC answer, or an error response, which still has the "v" and "ima" read
        """
        answer = self._call(method, avg)
        shunt_mohm = (self.config or {}).get(shunt)
        if not answer["success"] or not shunt_mohm:
            return answer

        ima = answer["result"].get("ima")
        max_ma = min(self.SHUNT_UV_MAX / shunt_mohm, self.CURRENT_MA_MAX)
        if ima is None or abs(ima) < max_ma - self.CURRENT_MA_MARGIN:
            return answer

        err = f"current over range, {max_ma:.0f} mA max with this shunt"
        self.logger.error(f"{method}: {err}")
        response = self._error(method, err)
        response["result"] = {**answer["result"], **response["result"]}
        return response

    def _bond_check_hdr_pin(self, method, hdr, pin, mode):
        """ Find the MAX11311 port for a header pin in a mode

        :return: <port>, None | None, <error response>
        """
        if self.a44BOND_max_config is None:
            self.logger.error("Attempt to use MAX11311 before configured")
            return None, self._error(method, "MAX11311 not configured")

        try:
            hdr, pin = int(hdr), int(pin)
        except (TypeError, ValueError):
            return None, self._error(method, f'Invalid parameter hdr {hdr} pin {pin}')

        if hdr not in self._hdr_pins:
            self.logger.error(f'Invalid parameter hdr {hdr}')
            return None, self._error(method, f'Invalid parameter hdr {hdr}')

        if pin not in self._hdr_pins[hdr]:
            self.logger.error(f'Invalid parameter pin {pin}')
            return None, self._error(method, f'Invalid parameter pin {pin}')

        modes = self._hdr_pins[hdr][pin]
        if mode not in modes:
            err = f'Invalid mode hdr {hdr} pin {pin} mode {mode} not in {list(modes)}'
            self.logger.error(err)
            return None, self._error(method, err)

        return modes[mode], None

    # Helper Functions
    # ----------------------------------------------------------------------------------------------
    # ----------------------------------------------------------------------------------------------
    # API (wrapper functions)
    #
    # - functions that are Teensy module functions (on-board)
    # - all RPC functions return dict: { "success": <True/False>, "result": { key: value, ... }}
    #

    def list(self):
        """ list
        :return: list of Teensy methods
        """
        return list(self.rpc.device['methods'])

    def unique_id(self):
        """ unique id
        :return: {'success': True, 'method': 'unique_id', 'result': {'unique_id': <MAC>}}
        """
        return self._call('unique_id')

    def slot(self):
        """ slot (deprecated, slots are ordered by USB path)
        :return: {'success': True, 'method': 'slot', 'result': {'id': <int>}}
        """
        return self._call('slot')

    def version(self):
        """ Version
        :return: {'success': True, 'method': 'version', 'result': {'version': '0.2.0'}}
        """
        return self._call('version')

    def status(self):
        """ Status
        - setup_fail_code: 0 when the power up setup passed, else a bit per failed step, see
          SETUP_FAIL_* in teensy4_server.ino.  For example 64 (bit 6) the supplies (USB-PD not
          connected), 4096 (bit 12) the jig was still closed at power up, only with
          bond_config_jig_set() on

        :return: {'success': True, 'method': 'status',
                  'result': {'setup_fail_code': 0, 'stack_kb': <>, 'heap_kb': <>, 'psram_kb': <>}}
        """
        return self._call('status')

    def bond_config_get(self):
        """ Board config stored on BOND, the population options of this BOND
        - BOND reads it at boot, an empty config is set to the defaults (200 mOhm shunts,
          battery emulator fitted), which are the parts of every BOND before the config existed
        - jig_check: the power up jig check, see bond_config_jig_set(), 0 (off) by default
        - name: the BOND name, see bond_config_set(), NAME_DEFAULT when none was set
        :return: {'success': True, 'method': 'bond_config_get',
                  'result': {'vbat_shunt_mohm': 200, 'vdut_shunt_mohm': 200,
                             'battemu_fitted': True, 'jig_check': 0, 'name': 'EXAMPLE'}}
        """
        return self._call('bond_config_get')

    def bond_config_set(self, vbat_shunt_mohm: int, vdut_shunt_mohm: int, battemu_fitted: bool,
                        name: str):
        """ Write the board config to BOND, it takes effect at the next boot, see reboot()
        - a wrong config fails the BOND power up self test (VDUT/VBAT current, battery emulator)
        - the stored jig_check is kept, see bond_config_jig_set()

        :param vbat_shunt_mohm: fitted R27 (INA226 VBAT shunt), mOhm
        :param vdut_shunt_mohm: fitted R50 (INA226 VDUT shunt), mOhm
        :param battemu_fitted: True if the battery emulator (VBAT) parts are fitted
        :param name: BOND name, 1 to NAME_MAX (15) characters, A-Z a-z 0-9 _ - .  The script
                     driver arguments of hwdrv_A4401_BOND name the BONDs it uses.  NAME_ALL
                     (BOND_ALL) is refused, in driver arguments it means every BOND.  BOND shows it
                     on the bottom display line at boot
        :return: {'success': True, 'method': 'bond_config_set',
                  'result': {'vbat_shunt_mohm': 50, 'vdut_shunt_mohm': 50,
                             'battemu_fitted': True, 'jig_check': 0, 'name': 'EXAMPLE'}}
        """
        for param, mohm in (("vbat_shunt_mohm", vbat_shunt_mohm),
                            ("vdut_shunt_mohm", vdut_shunt_mohm)):
            if not isinstance(mohm, int) or isinstance(mohm, bool) or \
                    not (self.SHUNT_MOHM_MIN <= mohm <= self.SHUNT_MOHM_MAX):
                return self._error('bond_config_set', f'Invalid parameter {param} {mohm}')
        if not isinstance(battemu_fitted, bool):
            return self._error('bond_config_set',
                               f'Invalid parameter battemu_fitted {battemu_fitted}')
        if not self.name_settable(name):
            return self._error('bond_config_set', f'Invalid parameter name {name!r}, 1 to '
                                                  f'{self.NAME_MAX} characters A-Z a-z 0-9 _ - ., '
                                                  f'not {self.NAME_ALL}')
        return self._call('bond_config_set', vbat_shunt_mohm, vdut_shunt_mohm, battemu_fitted,
                          name.encode())

    def bond_config_jig_set(self, jig_check: int):
        """ Write the power up jig check to BOND, it takes effect at the next boot, see reboot()
        - the power up self test connects VDUT and VBAT.  With the check on, a jig that is closed
          at power up shows SETUP:OPEN JIG and BOND waits up to 30 s for it to open before the
          self test.  Still closed, setup fails with setup_fail_code 4096 (bit 12), open the jig
          and restart BOND
        - the jig switch is BUTTON1 (JIG_CLOSE_GPIO): use the value read_gpio(JIG_CLOSE_GPIO)
          returns with the jig closed, the same as JIG_CLOSED_STATE.  The wrong one treats an open
          jig as closed: SETUP:OPEN JIG with the jig open, and setup goes on when it is closed
        - the other board config fields are kept

        :param jig_check: JIG_CHECK_OFF (0, the default), JIG_CHECK_CLOSED_HIGH (1) BUTTON1 reads
                          1 when the jig is closed (the jig switch on BOND), JIG_CHECK_CLOSED_LOW
                          (2) BUTTON1 reads 0 when the jig is closed
        :return: {'success': True, 'method': 'bond_config_jig_set',
                  'result': {'vbat_shunt_mohm': 200, 'vdut_shunt_mohm': 200,
                             'battemu_fitted': True, 'jig_check': 1, 'name': 'EXAMPLE'}}
        """
        if not isinstance(jig_check, int) or isinstance(jig_check, bool) or \
                jig_check not in self.JIG_CHECK_CHOICES:
            return self._error('bond_config_jig_set', f'Invalid parameter jig_check {jig_check}')
        return self._call('bond_config_jig_set', jig_check)

    def reboot(self):
        """ Restart BOND, it runs its power up self test again (for example after bond_config_set)
        - USB re-enumerates, the port can change, close this connection after the call
        :return: {'success': True, 'method': 'reboot', 'result': {}}
        """
        return self._call('reboot')

    def reset(self):
        """ reset BOND to the DUT safe state (not a Teensy reset)
        - VDUT and VBAT disconnected, self test off, header DACs 0V, header GPOs idle
        - the battery emulator is enabled again if iox_vbat_en(False) turned it off
        - a latched VDUT fault is cleared, see vdut_get_fault()
        :return: {'success': True, 'method': 'reset', 'result': {}}
        """
        return self._call('reset')

    def reboot_to_bootloader(self):
        """ reboot
        :return: success = True/False, method = reset
        """
        try:
            with self._lock:
                self.logger.info("reboot_to_bootloader")
                self.rpc.call_method('reboot_to_bootloader')
                # reboot will not return, expect SerialException exception, fake the return success

        except SerialException:
            pass

        except Exception as e:
            self.logger.error(e)
            return {"success": False, "method": "reboot_to_bootloader", "result": {}}

        return {"success": True, "method": "reboot_to_bootloader", "result": {}}

    def led(self, set):
        """ Teensy module LED on/off
        :param set: True/False
        :return: {'success': True, 'method': 'set_led', 'result': {'state': 'on'|'off'}}
        """
        return self._call('set_led', set)

    def read_adc(self, pin_number, sample_num=1, sample_rate_ms=1):
        """ Read an ADC pin
        - This is a BLOCKING function
        - result is raw ADC value, client needs to scale to VREF (3.3V)
        - the analog pins are 14-27 (A0-A13) and 38-41 (A14-A17).  0-13 are read as A0-A13, for
          example 5 reads pin 19 (A5), not pin 5.  28-37 are not analog pins, they always read 0

        :param pin_number: (14 - 27, 38 - 41)
        :param sample_num: Number of samples to average over, 1-1000
        :param sample_rate_ms: Millisecond delay between samples
        :return: {'success': True, 'method': 'read_adc', 'result': {'reading': <int>}}
        """
        try:
            timeout_s = self.RPC_TIMEOUT_S + sample_num * sample_rate_ms / 1000

        except TypeError:
            timeout_s = None  # the RPC rejects the arguments

        return self._call('read_adc', pin_number, sample_num, sample_rate_ms,
                          timeout_s=timeout_s)

    def init_gpio(self, pin_number, mode):
        """ Init GPIO
        :param pin_number: (0 - 41)
        :param mode: A4401_BOND.GPIO_MODE_*
        :return: {'success': True, 'method': 'init_gpio', 'result': {'mode': <mode>}}
        """
        if mode not in self.GPIO_MODE_LIST:
            err = "Invalid mode {} not in {}".format(mode, self.GPIO_MODE_LIST)
            self.logger.error(err)
            return self._error('init_gpio', err)

        return self._call('init_gpio', pin_number, mode.encode())

    def read_gpio(self, pin_number):
        """ Get GPIO
        :param pin_number: (0 - 41)
        :return: {'success': True, 'method': 'read_gpio', 'result': {'state': 1|0}}
        """
        squelch = pin_number == self.JIG_CLOSE_GPIO  # squelch jig closed polling
        return self._call('read_gpio', pin_number, squelch=squelch)

    def write_gpio(self, pin_number, state: bool):
        """ Set GPIO
        :param pin_number: (0 - 41)
        :param state: True/False
        :return: {'success': True, 'method': 'write_gpio', 'result': {'state': True|False}}
        """
        return self._call('write_gpio', pin_number, state)

    def spi_xfer(self, tx: bytes, mode: int = 0, lsb_first: bool = False):
        """ SPI transfer on chip select 2 (SPI_CS2_HDR4), to a part on the mezzanine board,
        J14-9 MOSI, J14-11 SCLK, J14-13 MISO, J14-15 CS2, 3.3V logic, ~200 kHz SCLK.
        CS2 is low for the whole transfer.  MOSI/SCLK/MISO are shared with BOND's MAX11311s,
        so the part must release MISO while CS2 is high.

        :param tx: bytes to send, 1-64, for example bytes([0x21, 0x00])
        :param mode: SPI mode 0-3, (CPOL, CPHA), for example the AD9833 is mode 2
        :param lsb_first: False sends each byte MSB first
        :return: {'success': True, 'method': 'spi_xfer', 'result': {'rx': '<hex>'}}
                 rx is the bytes read on MISO as hex, bytes.fromhex(rx) gives the bytes
        """
        tx = bytes(tx)
        if not 1 <= len(tx) <= self.SPI_XFER_MAX_BYTES:
            return self._error('spi_xfer', f"tx must be 1-{self.SPI_XFER_MAX_BYTES} bytes")
        if mode not in (0, 1, 2, 3):
            return self._error('spi_xfer', "mode must be 0-3")
        return self._call('spi_xfer', tx.hex().encode(), mode, lsb_first)

    def bist_voltage(self, name):
        """ Read BIST voltage

        :param name: one of BIST_VOLTAGES (checked by teensy server side)
        :return: {'success': True, 'method': 'bist_voltage',
                  'result': {'name': 'V5V', 'mv': 5008, 'tol_mv': 200, 'pass': True}}
        """
        return self._call('bist_voltage', name.encode())

    def temperature(self):
        """ Read TMP1075

        :return: {'success': True, 'method': 'temperature', 'result': {'temp_degC': 30.3125}}
        """
        return self._call('temperature')

    def pd_status(self):
        """ Read the USB-PD controller (CYPD3176) status
        - vbus_mv: USB-PD supply voltage, 100 mV resolution
        - ibus_ma: USB-PD supply current, 50 mA resolution
        - pdo, rdo: the contract with the USB-PD supply, raw

        :return: {'success': True, 'method': 'pd_status',
                  'result': {'device_mode': 129, 'type_c_status': 133, 'pd_status': 1024,
                             'pdo': ..., 'rdo': ..., 'event_status': ...,
                             'vbus_mv': 20000, 'ibus_ma': 250}}
        """
        return self._call('pd_status')

    def vdut_read(self, avg: int = 1):
        """ Read INA226 for VDUT, voltage (V) and current (mA)
        - avg: the INA226 averages this many samples, 1, 4, 16, 64, 128, 256 or 512.  Each
          sample is 2.2 ms (a 1.1 ms current and a 1.1 ms voltage conversion), so the read takes
          avg * 2.2 ms, 512 is ~1.1 s.  Use it for a load that is not steady, such as a PWM
          driven LED: average over many PWM periods, for example avg=64 (~140 ms) for a 7.5 ms
          period.  Any other avg fails with "avg must be 1, 4, 16, 64, 128, 256 or 512"
        - current range: ~0.4 A with a 200 mOhm shunt (the default), 1.0 A with 50 mOhm, see
          bond_config_get().  Above it the read returns the error "current over range, ..." (a
          driver opened with connect() only, without init(), does not check it).  With avg, a
          load whose peaks are above the range reads low, and is not detected.  With 50 mOhm
          the reading above 1.0 A was not checked on a BOND, do not rely on the error there

        :return: {'success': True, 'method': 'vdut_read', 'result': {'v': 3.0, 'ima': 0.05}}
        """
        return self._read_current('vdut_read', avg, 'vdut_shunt_cal_mohm')

    def vdut_set(self, mv: int):
        """ Set VDUT Voltage in mV, 1000-20000
        - BOND has a 10ms internal settling time, and checks the measured voltage

        :return: {'success': True, 'method': 'vdut_set',
                  'result': {'mv': 3000, 'measured_mv': 3001}}
        """
        return self._call('vdut_set', mv)

    def vdut_get_fault(self):
        """ VDUT TPS55289 faults
        - VDUT is current limited to ~1.5 A (rated 1 A).  BOND checks the TPS55289 for faults:
          an over voltage, a short that is still there after the TPS55289 restarts (~80 ms),
          or an over current that lasts 50 ms, disconnects VDUT from the DUT and latches the
          fault (latched True).  A short or over current that is over by then, such as the
          DUT capacitance charging at vdut_con(True), is reported but not latched
        - the fault keys are the faults seen since the last vdut_get_fault() call, and the
          latched fault, not only the faults present now
        - while latched, vdut_con(True) returns an error.  vdut_reset(), vdut_en(False) then
          vdut_en(True), or reset() (start and end of each test) clears it

        :return: {'success': True, 'method': 'vdut_get_fault',
                  'result': {'short_protection': False, 'over_current_protection': False,
                             'over_voltage_protection': False, 'latched': False,
                             'mode': 'buck'}}
        """
        return self._call('vdut_get_fault')

    def vdut_reset(self):
        """ VDUT TPS55289 reset and re-init
        - VDUT is the TPS55289 default (5V) after this, use vdut_set() to change it
        - the DUT relay is not changed: a DUT that is still connected gets 5V.  Call
          vdut_con(False) first, then vdut_set() and vdut_con(True) after it.  A latched fault
          has already opened the relay
        - clears a latched VDUT fault, see vdut_get_fault()

        :return: {'success': True, 'method': 'vdut_reset', 'result': {}}
        """
        return self._call('vdut_reset')

    def vbat_read(self, avg: int = 1):
        """ Read INA226 for VBAT, voltage (V) and current (mA)
        - avg: the INA226 averages this many samples, 1, 4, 16, 64, 128, 256 or 512.  Each
          sample is 2.2 ms (a 1.1 ms current and a 1.1 ms voltage conversion), so the read takes
          avg * 2.2 ms, 512 is ~1.1 s.  Use it for a load that is not steady, such as a PWM
          driven LED: average over many PWM periods, for example avg=64 (~140 ms) for a 7.5 ms
          period.  Any other avg fails with "avg must be 1, 4, 16, 64, 128, 256 or 512"
        - current range: ~0.4 A with a 200 mOhm shunt (the default), 1.0 A with 50 mOhm, see
          bond_config_get().  Above it the read returns the error "current over range, ..." (a
          driver opened with connect() only, without init(), does not check it).  With avg, a
          load whose peaks are above the range reads low, and is not detected.  With 50 mOhm
          the reading above 1.0 A was not checked on a BOND, do not rely on the error there

        :return: {'success': True, 'method': 'vbat_read',
                  'result': {'v': 3.99875, 'ima': 20.50781}}
        """
        return self._read_current('vbat_read', avg, 'vbat_shunt_cal_mohm')

    def vbat_set(self, mv: int):
        """ Set VBAT (Battery emulator), 1500-5000 mV in 50 mV steps
        - BOND has a 50ms internal settling time, and checks the measured voltage
        - then use iox_vbat_con() to turn VBAT on/off at the DUT
        - fails with 'VBAT not enabled' after iox_vbat_en(False), see iox_vbat_en()

        :return: {'success': True, 'method': 'vbat_set',
                  'result': {'mv': <int>, 'measured_mv': <int>}}
        """
        return self._call('vbat_set', mv)

    def vdut_en(self, state: bool):
        """ VDUT SMPS (TPS55289) Enable/Disable, low level
        - Use vdut_con() to turn VDUT on/off at the DUT.  The TPS55289 is enabled at BOND
          power up and stays enabled, there is no need to call this.
        - Disable resets the TPS55289 registers.  Enable (when disabled) re-initializes it,
          VDUT is then the TPS55289 default (5V), use vdut_set() to change it.
        - the DUT relay is not changed: a DUT that is still connected gets 5V at Enable.  Call
          vdut_con(False) first, then vdut_set() and vdut_con(True) after it.
        - vdut_set() fails with 'VDUT not enabled' while it is disabled.

        :return: {'success': True, 'method': 'vdut_en',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('vdut_en', state)

    def vdut_con(self, state: bool):
        """ VDUT SMPS Connect to DUT (relay), this is how to turn VDUT on/off at the DUT
        - set the voltage with vdut_set() first
        - there is no delay on BOND for voltages to settle
        - vdut_con(True) returns an error while a VDUT fault is latched, see vdut_get_fault()

        :return: {'success': True, 'method': 'vdut_con',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('vdut_con', state)

    def vbus_en(self, state: bool):
        """ VBUS on the External USB-C connector, relay driven by header 3 port 9

        :return: {'success': True, 'method': 'vbus_en', 'result': {'assert': True, 'level': False}}
        """
        return self._call('vbus_en', state)

    def bond_ldo_set(self, mv: int):
        """ Header 1 LDO output voltage (header 1 pin 1), 600-3900 mV
        - set by the IOX LDO_ADJ DAC, the LDO is enabled by the header 1 pin 1 GPO,
          see bond_max_hdr_gpo(1, 1, True)
        - header 1 pin 9 is the LDO output feedback, read it with bond_max_hdr_adc(1, 9)

        :return: {'success': True, 'method': 'bond_ldo_set',
                  'result': {'mv': <int>, 'dac_raw': <int>}}
        """
        if not (self.LDO_MV_MIN <= mv <= self.LDO_MV_MAX):
            return self._error('bond_ldo_set', f'Invalid parameter mv {mv}')
        return self._call('bond_ldo_set', mv)

    def iox_led_green(self, state: bool):
        """ MAX11311 IOX, green LED (PASS)

        :return: {'success': True, 'method': 'iox_led_green',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_led_green', state)

    def iox_led_yellow(self, state: bool):
        """ MAX11311 IOX, yellow LED

        :return: {'success': True, 'method': 'iox_led_yellow',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_led_yellow', state)

    def iox_led_red(self, state: bool):
        """ MAX11311 IOX, red LED (FAIL)

        :return: {'success': True, 'method': 'iox_led_red',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_led_red', state)

    def iox_led_blue(self, state: bool):
        """ MAX11311 IOX, blue LED

        :return: {'success': True, 'method': 'iox_led_blue',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_led_blue', state)

    def iox_selftest(self, state: bool):
        """ MAX11311 IOX, connect the self test load

        :return: {'success': True, 'method': 'iox_selftest',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_selftest', state)

    def iox_vbat_en(self, state: bool):
        """ Battery emulator (LTM8052) Enable/Disable, low level
        - Use iox_vbat_con() to turn VBAT on/off at the DUT.  The battery emulator is enabled
          at BOND power up and by reset(), there is no need to call this.
        - Disabled, the battery emulator has no output, vbat_set() fails with
          'VBAT not enabled'.  Enable restores the last vbat_set() voltage.

        :return: {'success': True, 'method': 'iox_vbat_en',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_vbat_en', state)

    def iox_vbat_con(self, state: bool):
        """ Connect VBAT to DUT (relay), this is how to turn VBAT on/off at the DUT
        - set the voltage with vbat_set() first
        - there is no delay on BOND for voltages to settle

        :return: {'success': True, 'method': 'iox_vbat_con',
                  'result': {'assert': False, 'level': False}}
        """
        return self._call('iox_vbat_con', state)

    def bond_batt_emu_cal(self):
        """ Recalibrate the battery emulator (BOND calibrates it at power up)

        :return: {'success': True, 'method': 'bond_batt_emu_cal', 'result': {}}
        """
        return self._call('bond_batt_emu_cal')

    def bond_max_hdr_adc_cal(self, hdr: int):
        """ MAX11311 Header <1-4> read ADC CAL (port 11) voltage
        - expected result is always 2500 +/- error

        :return: {'success': True, 'method': 'bond_max_hdr_adc_cal', 'result': {'mV': <int>}}
        """
        return self._call('bond_max_hdr_adc_cal', hdr)

    def bond_max_hdr_adc(self, hdr: int, pin: int):
        """ MAX11311 Header <1-4> pin read ADC voltage, 0-10000 mV
        - get port from pin, and also check mode

        :return: {'success': True, 'method': 'bond_max_hdr_adc', 'result': {'mV': <int>}}
        """
        port, error = self._bond_check_hdr_pin('bond_max_hdr_adc', hdr, pin, "ADC")
        if error:
            return error
        return self._call('bond_max_hdr_adc', hdr, port)

    def bond_max_hdr_dac(self, hdr: int, pin: int, mv: int):
        """ MAX11311 Header <1-4> pin write DAC voltage <mv>, 0-10000 mV
        - get port from pin, and also check mode
        - dac raw is mv * 4096 / 10000, max 4095

        :return: {'success': True, 'method': 'bond_max_hdr_dac',
                  'result': {'mV': <int>, 'dac_raw': <int>}}
        """
        port, error = self._bond_check_hdr_pin('bond_max_hdr_dac', hdr, pin, "DAC")
        if error:
            return error

        if not (0 <= mv <= self.HDR_DAC_MV_MAX):
            return self._error('bond_max_hdr_dac', f'Invalid parameter mv {mv}')

        return self._call('bond_max_hdr_dac', hdr, port, mv)

    def bond_max_hdr_gpo(self, hdr: int, pin: int, state: bool):
        """ MAX11311 Header <1-4> pin write GPO state
        - logic high level is the header "gpo_mv"

        :return: {'success': True, 'method': 'bond_max_hdr_gpo', 'result': {'state': True|False}}
        """
        port, error = self._bond_check_hdr_pin('bond_max_hdr_gpo', hdr, pin, "GPO")
        if error:
            return error
        return self._call('bond_max_hdr_gpo', hdr, port, state)

    def bond_max_hdr_gpi(self, hdr: int, pin: int):
        """ MAX11311 Header <1-4> pin read GPI state
        - threshold is the header "gpi_mv"

        :return: {'success': True, 'method': 'bond_max_hdr_gpi', 'result': {'state': 1|0}}
        """
        port, error = self._bond_check_hdr_pin('bond_max_hdr_gpi', hdr, pin, "GPI")
        if error:
            return error
        return self._call('bond_max_hdr_gpi', hdr, port)

    # DEBUG APIs

    def bond_debug_batt_emu(self):
        """ DEBUG: Battery emulator LUT, first 10 entries
        :return: {'success': True, 'method': 'debug_batt_emu',
                  'result': {'vbat': [<mV>, ...], 'dac': [<int>, ...]}}
        """
        return self._call('debug_batt_emu')

    #
    # API (wrapper functions)
    # ---------------------------------------------------------------------------------------------
    # ---------------------------------------------------------------------------------------------
    # Prism Player Callback functions
    #

    def jig_closed_detect(self):
        """ Read Jig Closed feature on Teensy
        This is used by Prism Player logic
        True - Jig Closed (testing will start)
        False - Jig Open
        None - Not implemented, or error

        # NOTE: !! if not using jig_closed_detect the play function should be None
        #          See hwdrv_A4401_BOND.py:discover_channels()

        return: <True|False|None>
        """
        if self.JIG_CLOSE_GPIO is None:
            self.logger.error("Jig Closed JIG_CLOSE_GPIO not defined (None), returning None")
            # if not using jig_closed_detect feature see note above
            return None

        if self.rpc is None:
            self.logger.error("No rpc handler returning None")
            return None

        answer = self.read_gpio(self.JIG_CLOSE_GPIO)
        if not answer['success']:
            self.logger.error("Failed to detect Jig Close GPIO")
            return None

        closed = answer['result']['state'] == self.JIG_CLOSED_STATE
        if closed != self._jig_closed_last:  # log changes only, this is polled
            self.logger.info(f"Jig closed: {closed}")
            self._jig_closed_last = closed

        return closed

    def show_pass_fail(self, p=False, f=False, o=False):
        """ Set pass/fail indicator

        :param p: <True|False>  set the Pass LED  GREEN
        :param f: <True|False>  set the Fail LED  RED
        :param o: <True|False>  "other" is set    YELLOW
        :return: None
        """
        self.logger.info(f"pass: {p}, fail: {f}, other: {o}")
        if self.rpc is None:
            return

        self.iox_led_green(p)
        self.iox_led_red(f)
        self.iox_led_yellow(o)

    def jig_reset(self):
        """ Called by Prism at the start and end of testing
        - use this callback to set the hardware to a known good reset state
        - should also be called on hardware discovery

        :return: reset() response
        """
        return self.reset()

    #
    # Prism Player functions
    # ---------------------------------------------------------------------------------------------
