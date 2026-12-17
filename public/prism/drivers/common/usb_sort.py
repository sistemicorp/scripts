#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026

Channel order of USB devices.

Drivers that find more than one device number the channels by the USB path of each device,
so a jig keeps its channel number while it stays on the same USB port.  A plain string sort
of the path puts port 10 before port 2 ('1-10' < '1-2', '1-3.10' < '1-3.2').  Many host
controllers number their root ports up to 10 or more, so a stock PC can show this without a
large hub.  usb_path_sort_key() compares the numbers in the USB part of the path as numbers.

The part of the path before the USB bus (the PCI address of the host controller) is hex, and
compares as text, as a plain string sort does, so devices on different host controllers keep
their order.
"""
import re

_NUMBERS = re.compile(r"(\d+)")
# the USB bus component of a sysfs path, '/usb1/' or '/usb10' at the end, the group is the
# bus number
_USB_BUS = re.compile(r"/usb(\d+)(/|$)")


def usb_path_sort_key(path):
    """ Sort key for a USB device path, numbers in the USB part of the path compare as numbers

    The path is usually pyudev device.device_path (the sysfs path), for example
      /devices/pci0000:00/0000:00:14.0/usb1/1-3/1-3.2/1-3.2:1.0/tty/ttyACM0
    The text up to and including '/usb' compares as text, the rest compares numbers as
    numbers, so '1-2' sorts before '1-10'.

    Usage,
        devices = sorted(devices, key=lambda d: usb_path_sort_key(d['usb_path']))

    :param path: <str> USB device path, None or '' sorts first
    :return: key, (text up to the USB bus number, list of alternating text and number parts)
    """
    path = path or ""
    m = _USB_BUS.search(path)
    if not m:
        return path, []
    # the text part ends with '/usb', so two paths on different host controllers compare
    # like a plain string sort.  re.split with a capture group alternates text, number,
    # text, ..., text, so the keys of two paths compare text with text and number with number
    split = m.start(1)
    parts = _NUMBERS.split(path[split:])
    return path[:split], [int(p) if i % 2 else p for i, p in enumerate(parts)]
