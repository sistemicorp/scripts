#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2026
Martin Guthrie

Stand-in for a vendor's command line tool, it prints readings of a simulated DUT.

    $ python3 dut_tool.py --serial SN0001
    {"serial": "SN0001", "firmware": "1.2.0", "vdd_mv": 3304}
"""
import argparse
import json

parser = argparse.ArgumentParser()
parser.add_argument("--serial", required=True)
args = parser.parse_args()

print(json.dumps({"serial": args.serial, "firmware": "1.2.0", "vdd_mv": 3304}))
