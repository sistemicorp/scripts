#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2021-2023
Owen Li, Martin Guthrie

This CLI provides a linux CLI interface to Teensy4 SimpleRPC.

Example:  (run from public/prism/drivers/teensy4)

$ python3 Teensy4_cli.py --port /dev/ttyACM0 read_gpio --pin-number 2
          Teensy4.py   INFO   78 version 0.1.0
          Teensy4.py   INFO   87 attempting to install Teensy on port /dev/ttyACM0
          Teensy4.py   INFO  176 Jig Closed Detector not defined (None)
          Teensy4.py   INFO  113 Installed Teensy on port /dev/ttyACM0
      Teensy4_cli.py   INFO  161 read_gpio: Namespace(port='/dev/ttyACM0', verbose=0,
                                    _cmd='read_gpio', _pin_number=2)
      Teensy4_cli.py   INFO  165 {'success': True, 'method': 'read_gpio', 'result': {'state': 1}}
      Teensy4_cli.py   INFO  202 Success
          Teensy4.py   INFO  124 closing /dev/ttyACM0


"""
import logging
import argparse

from Teensy4 import Teensy4

# global teensy object
teensy = None


def parse_args():
    epilog = """
    Usage examples:
       python3 teensy4_cli.py --port /dev/ttyACM0 led --on

    Port: Teensy4 when plugged into USB on Linux will show up as a ttyACM# device in /dev.
          Use 'ls -al /dev/ttyACM*' to find the port.

    Getting Help for a command:
    $ python3 Teensy4_cli.py --port /dev/ttyACM0 write_gpio --help
    usage: Teensy4_cli.py write_gpio [-h] --pin-number _PIN_NUMBER --state {1,0}

    options:
    -h, --help            show this help message and exit
    --pin-number _PIN_NUMBER
                        GPIO number (0-41)
    --state {1,0}         1 (high) or 0 (low)

    Example:
    $ python3 Teensy4_cli.py --port /dev/ttyACM0 write_gpio --pin-number 2 --state 0
          Teensy4.py   INFO   78 version 0.1.0
          Teensy4.py   INFO   87 attempting to install Teensy on port /dev/ttyACM0
          Teensy4.py   INFO  176 Jig Closed Detector not defined (None)
          Teensy4.py   INFO  113 Installed Teensy on port /dev/ttyACM0
      Teensy4_cli.py   INFO  116 write_gpio: Namespace(port='/dev/ttyACM0', verbose=0,
                                    _cmd='write_gpio', _pin_number=2, _state='0')
      Teensy4_cli.py   INFO  123 {'success': True, 'method': 'write_gpio',
                                    'result': {'state': False}}
      Teensy4_cli.py   INFO  157 Success
          Teensy4.py   INFO  124 closing /dev/ttyACM0
    """
    parser = argparse.ArgumentParser(description='teensy4_cli',
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=epilog)

    parser.add_argument("-p", '--port', dest='port', default=None, type=str, required=True,
                        action='store', help='Active serial port')

    parser.add_argument("-v", '--verbose', dest='verbose', default=0,
                        action='count', help='Increase verbosity')

    subp = parser.add_subparsers(dest="_cmd", help='commands', required=True)

    led_toggle_parser = subp.add_parser('led')
    led_toggle_parser.add_argument('--on', dest="_on", action='store_true',
                                   help='led on', default=False, required=False)
    led_toggle_parser.add_argument('--off', dest="_off", action='store_true',
                                   help='led off', default=False, required=False)

    subp.add_parser('uid')

    subp.add_parser('version')

    write_gpio = subp.add_parser('write_gpio')
    write_gpio.add_argument('--pin-number',
                            dest="_pin_number",
                            action='store',
                            type=int,
                            help='GPIO number (0-41)',
                            default=None, required=True)
    write_gpio.add_argument('--state', dest="_state", choices=('1', '0'),
                            help='1 (high) or 0 (low)', required=True)

    read_gpio = subp.add_parser('read_gpio')
    read_gpio.add_argument('--pin-number',
                           dest="_pin_number",
                           action='store',
                           type=int,
                           help='GPIO number (0-41)',
                           default=None, required=True)

    read_gpio = subp.add_parser('read_adc')
    read_gpio.add_argument('--pin-number',
                           dest="_pin_number",
                           action='store',
                           type=int,
                           help='analog pin, 14-27 or 38-41 (0-13 are read as A0-A13)',
                           default=None, required=True)
    read_gpio.add_argument('--sample-number',
                           dest="_sample_number",
                           action='store',
                           type=int,
                           help='Number of samples to take, 1-#',
                           default=None, required=True)
    read_gpio.add_argument('--sample-rate',
                           dest="_sample_rate",
                           action='store',
                           type=int,
                           help='Sample rate in milli-seconds, 0-#',
                           default=None, required=True)

    # add new commands here...

    args = parser.parse_args()
    return args


def led(args):
    logging.info("led: {}".format(args))

    if args._on:
        logging.info("ON: turn on LED")
        response = teensy.led(True)

    else:
        logging.info("OFF: turn off LED")
        response = teensy.led(False)

    logging.info("{}".format(response))
    return response["success"]


def uid(args):
    logging.info("uid: {}".format(args))

    response = teensy.unique_id()
    logging.info("{}".format(response))
    return response["success"]


def version(args):
    logging.info("version: {}".format(args))

    response = teensy.version()
    logging.info("{}".format(response))
    return response["success"]


def write_gpio(args):
    logging.info("write_gpio: {}".format(args))

    _state = True
    if args._state == '0':
        _state = False

    response = teensy.write_gpio(args._pin_number, _state)
    logging.info("{}".format(response))
    return response["success"]


def read_gpio(args):
    logging.info("read_gpio: {}".format(args))

    response = teensy.read_gpio(args._pin_number)
    logging.info("{}".format(response))
    return response["success"]


def read_adc(args):
    logging.info("read_adc: {}".format(args))

    response = teensy.read_adc(args._pin_number, args._sample_number, args._sample_rate)
    logging.info("{}".format(response))
    return response["success"]


if __name__ == '__main__':
    args = parse_args()
    exit_code = 0

    if args.verbose == 0:
        logging.basicConfig(level=logging.INFO,
                            format='%(filename)20s %(levelname)6s %(lineno)4s %(message)s')
    else:
        logging.basicConfig(level=logging.DEBUG,
                            format='%(filename)20s %(levelname)6s %(lineno)4s %(message)s')

    teensy = Teensy4(args.port, loggerIn=logging)
    success = teensy.init()
    if not success:
        logging.error("Failed to create teensy instance")
        teensy.close()
        exit(1)

    commands = {
        'led': led,
        'uid': uid,
        'version': version,
        'write_gpio': write_gpio,
        'read_gpio': read_gpio,
        'read_adc': read_adc,
    }
    if args._cmd in commands:
        success = commands[args._cmd](args)

    if success:
        logging.info("Success")

    else:
        logging.error("Failed")
        exit_code = 1

    teensy.close()
    exit(exit_code)
