#!/bin/bash
#
# Install chore, give all users access to USB devices.
# Only need to run this once, with sudo.
#
set -e

if [[ $EUID -ne 0 ]]; then
    echo "Run this with sudo: sudo ./udev-install-usbusers.sh" >&2
    exit 1
fi

groupadd -f usbusers
# the rule gives access to all users, so go on without it
user=${SUDO_USER:-$(id -un)}
usermod -a -G usbusers "$user" || echo "$user was not added to the group usbusers"

echo 'SUBSYSTEM=="usb", MODE="0666", GROUP="usbusers"' | tee /etc/udev/rules.d/99-usbusers.rules
# Try to reload - if that does not work, reboot!
udevadm control --reload || echo "reboot to apply the rule"
udevadm trigger || echo "reboot to apply the rule"

# Print confirmation
echo "USB device configuration has been installed. Please log out and log back in or reboot"
