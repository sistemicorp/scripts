#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Martin Guthrie, copyright, all rights reserved, 2018

"""

import sys
import glob
import serial


def serial_ports():
    # https://stackoverflow.com/questions/12090503/listing-available-com-ports-with-python
    """ Lists serial port names

            :raises EnvironmentError:
                On unsupported or unknown platforms
            :returns:
                A list of the serial ports available on the system, without the ports
                that a Prism driver has open
        """
    if sys.platform.startswith('win'):
        ports = ['COM%s' % (i + 1) for i in range(256)]
    elif sys.platform.startswith('linux') or sys.platform.startswith('cygwin'):
        # this excludes your current terminal "/dev/tty"
        ports = glob.glob('/dev/tty[A-Za-z]*')
    elif sys.platform.startswith('darwin'):
        ports = glob.glob('/dev/tty.*')
    else:
        raise EnvironmentError('Unsupported platform')

    result = []
    for port in ports:
        try:
            # exclusive, so a port a driver has open is not disturbed
            s = serial.Serial(port, exclusive=True)
            s.close()
            result.append(port)
        except (OSError, serial.SerialException):
            pass
    return result
