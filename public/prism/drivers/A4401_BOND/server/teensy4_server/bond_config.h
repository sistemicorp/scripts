/*  Sistemi Corporation, copyright, all rights reserved, 2026
 *  Martin Guthrie
 *
 *  BOND board config: the population options of this BOND, stored in the Teensy EEPROM
 *  - BONDs can be built with different parts fitted, for example the INA226 shunt resistors
 *    (R27 VBAT, R50 VDUT) or no battery emulator
 *  - set when a BOND is first programmed (bond_progfresh_0.scr asks the operator), and changed
 *    with bond_config_0.scr or A4401_BOND_cli.py bond_config_set
 *  - kept across firmware updates, read by setup(), a change takes effect at the next boot
 *  - an empty EEPROM (new Teensy, or a BOND programmed before the config existed) gets the
 *    defaults written, which are the parts every BOND had before, so those BONDs run as before
 *  - to add a field: add it before checksum in bond_config_t, bump BOND_CONFIG_LAYOUT, give it
 *    a default (the old behaviour), add it to bond_config_get/bond_config_set, and keep the old
 *    layout in bond_config.cpp so bond_config_load() can move its fields to the new one
 *  - jig_check took the old reserved byte without a layout bump: every config written before
 *    has 0 there, which is BOND_CONFIG_JIG_OFF (the old behaviour)
 *  - name (layout 2): picks the BONDs of one station, hwdrv_A4401_BOND only uses the BONDs
 *    with the name in its script arguments, shown on the bottom display line at boot.  A
 *    layout 1 config keeps its fields and gets BOND_CONFIG_DEFAULT_NAME
 */
#pragma once

#include <Arduino.h>

#define BOND_CONFIG_SHUNT_MOHM_MIN      1
#define BOND_CONFIG_SHUNT_MOHM_MAX      1000
#define BOND_CONFIG_DEFAULT_SHUNT_MOHM  200
#define BOND_CONFIG_DEFAULT_BATTEMU     true

// name: 1 to BOND_CONFIG_NAME_MAX characters, A-Z a-z 0-9 _ - .
#define BOND_CONFIG_NAME_MAX            15
#define BOND_CONFIG_DEFAULT_NAME        "EXAMPLE"
#define BOND_CONFIG_NAME_ALL            "BOND_ALL"  // scripts: every BOND, never a BOND's name

// jig_check: wait for the jig to open before the power up self test, see _wait_jig_open()
#define BOND_CONFIG_JIG_OFF             0  // no check (default)
#define BOND_CONFIG_JIG_CLOSED_HIGH     1  // BUTTON1 reads HIGH when the jig is closed
#define BOND_CONFIG_JIG_CLOSED_LOW      2  // BUTTON1 reads LOW when the jig is closed

typedef struct {
  uint32_t magic;            // BOND_CONFIG_MAGIC when a config was written
  uint16_t layout;           // BOND_CONFIG_LAYOUT of this struct
  uint16_t vbat_shunt_mohm;  // R27, INA226 VBAT shunt
  uint16_t vdut_shunt_mohm;  // R50, INA226 VDUT shunt
  uint8_t battemu_fitted;    // 1: battery emulator (VBAT) parts are fitted
  uint8_t jig_check;         // BOND_CONFIG_JIG_*, was reserved (always written 0)
  char name[BOND_CONFIG_NAME_MAX + 1];  // zero terminated, the rest zero filled (layout 2)
  uint16_t checksum;         // sum of the bytes before this field
} bond_config_t;

// internal API, use these from other modules, never the RPC functions
bool bond_config_load(void);               // false: EEPROM was empty, the defaults were written
const bond_config_t *bond_config(void);    // the loaded config, after bond_config_load()
bool bond_battemu_fitted(void);
uint8_t bond_jig_check(void);              // BOND_CONFIG_JIG_*
const char *bond_name(void);
void bond_config_shunt_cal(float vbat_ratio, float vdut_ratio);  // from the self test

// RPC API
String bond_config_get(void);
String bond_config_set(int vbat_shunt_mohm, int vdut_shunt_mohm, bool battemu_fitted, String name);
String bond_config_jig_set(int jig_check);
