/*  Sistemi Corporation, copyright, all rights reserved, 2026
 *  Martin Guthrie
 *
 *  BOND board config, see bond_config.h
 */
#include <EEPROM.h>
#include "bond_config.h"
#include "rpc_helpers.h"

#define BOND_CONFIG_EEPROM_ADDR  0
#define BOND_CONFIG_MAGIC        0x424F4E44  // "BOND"
#define BOND_CONFIG_LAYOUT       1

static bond_config_t _config;
static float _vbat_ratio = 0.0f;  // INA226 shunt calibration by the self test, 0: not done
static float _vdut_ratio = 0.0f;

static uint16_t _checksum(const bond_config_t *c) {
  const uint8_t *p = (const uint8_t *)c;
  uint16_t sum = 0;
  for (size_t i = 0; i < offsetof(bond_config_t, checksum); i++) sum += p[i];
  return sum;
}

static bool _shunt_ok(int mohm) {
  return mohm >= BOND_CONFIG_SHUNT_MOHM_MIN && mohm <= BOND_CONFIG_SHUNT_MOHM_MAX;
}

static bool _jig_check_ok(int jig_check) {
  return jig_check >= BOND_CONFIG_JIG_OFF && jig_check <= BOND_CONFIG_JIG_CLOSED_LOW;
}

static bool _valid(const bond_config_t *c) {
  return c->magic == BOND_CONFIG_MAGIC && c->layout == BOND_CONFIG_LAYOUT &&
         c->checksum == _checksum(c) &&
         _shunt_ok(c->vbat_shunt_mohm) && _shunt_ok(c->vdut_shunt_mohm) &&
         c->battemu_fitted <= 1 && _jig_check_ok(c->jig_check);
}

static void _write(uint16_t vbat_shunt_mohm, uint16_t vdut_shunt_mohm, bool battemu_fitted,
                   uint8_t jig_check) {
  bond_config_t c;
  memset(&c, 0, sizeof(c));
  c.magic = BOND_CONFIG_MAGIC;
  c.layout = BOND_CONFIG_LAYOUT;
  c.vbat_shunt_mohm = vbat_shunt_mohm;
  c.vdut_shunt_mohm = vdut_shunt_mohm;
  c.battemu_fitted = battemu_fitted ? 1 : 0;
  c.jig_check = jig_check;
  c.checksum = _checksum(&c);
  EEPROM.put(BOND_CONFIG_EEPROM_ADDR, c);
}

bool bond_config_load(void) {
  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, _config);
  if (_valid(&_config)) return true;

  _write(BOND_CONFIG_DEFAULT_SHUNT_MOHM, BOND_CONFIG_DEFAULT_SHUNT_MOHM, BOND_CONFIG_DEFAULT_BATTEMU,
         BOND_CONFIG_JIG_OFF);
  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, _config);
  return false;
}

const bond_config_t *bond_config(void) {
  return &_config;
}

bool bond_battemu_fitted(void) {
  return _config.battemu_fitted != 0;
}

uint8_t bond_jig_check(void) {
  return _config.jig_check;
}

void bond_config_shunt_cal(float vbat_ratio, float vdut_ratio) {
  _vbat_ratio = vbat_ratio;
  _vdut_ratio = vdut_ratio;
}

static void _config_result(JsonDocument &doc, const bond_config_t *c) {
  doc["result"]["vbat_shunt_mohm"] = c->vbat_shunt_mohm;
  doc["result"]["vdut_shunt_mohm"] = c->vdut_shunt_mohm;
  doc["result"]["battemu_fitted"] = c->battemu_fitted != 0;
  doc["result"]["jig_check"] = c->jig_check;
}

/* bond_config_get
 *  - the board config stored in EEPROM, the one in use is read at boot
 *  - jig_check: the power up jig closed check, see bond_config_jig_set()
 *  - *_shunt_cal_mohm: the shunt in use after the self test calibration, 0 when not done
 *    (self test failed, or no battery emulator)
 */
String bond_config_get(void) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  bond_config_t c;
  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, c);
  if (!_valid(&c)) return rpc_error(doc, "no config stored");
  _config_result(doc, &c);
  doc["result"]["vbat_shunt_cal_mohm"] =
      (_vbat_ratio > 0 && _config.battemu_fitted) ? _config.vbat_shunt_mohm / _vbat_ratio : 0;
  doc["result"]["vdut_shunt_cal_mohm"] = _vdut_ratio > 0 ? _config.vdut_shunt_mohm / _vdut_ratio : 0;
  return rpc_response(doc);  // always the last line of RPC API
}

/* bond_config_set
 *  - write the board config to EEPROM, it takes effect at the next boot (see reboot)
 *  - vbat_shunt_mohm, vdut_shunt_mohm: fitted R27, R50 in mOhm
 *  - battemu_fitted: the battery emulator (VBAT) parts are fitted
 *  - the stored jig_check is kept, see bond_config_jig_set()
 */
String bond_config_set(int vbat_shunt_mohm, int vdut_shunt_mohm, bool battemu_fitted) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

  if (!_shunt_ok(vbat_shunt_mohm) || !_shunt_ok(vdut_shunt_mohm)) {
    return rpc_error(doc, "shunt mOhm out of range");
  }

  bond_config_t c;
  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, c);
  uint8_t jig_check = _valid(&c) ? c.jig_check : BOND_CONFIG_JIG_OFF;
  _write(vbat_shunt_mohm, vdut_shunt_mohm, battemu_fitted, jig_check);

  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, c);
  if (!_valid(&c)) return rpc_error(doc, "EEPROM verify failed");
  _config_result(doc, &c);
  return rpc_response(doc);  // always the last line of RPC API
}

/* bond_config_jig_set
 *  - write jig_check to EEPROM, it takes effect at the next boot (see reboot), the other
 *    fields are kept
 *  - jig_check: BOND_CONFIG_JIG_OFF (0) no check, the default
 *               BOND_CONFIG_JIG_CLOSED_HIGH (1) BUTTON1 reads HIGH when the jig is closed
 *               BOND_CONFIG_JIG_CLOSED_LOW (2) BUTTON1 reads LOW when the jig is closed
 *  - when on, setup() waits for the jig to open before the self test connects VDUT and VBAT,
 *    see _wait_jig_open() in teensy4_server.ino
 */
String bond_config_jig_set(int jig_check) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

  if (!_jig_check_ok(jig_check)) return rpc_error(doc, "jig_check out of range");

  bond_config_t c;
  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, c);
  if (!_valid(&c)) return rpc_error(doc, "no config stored, use bond_config_set");
  _write(c.vbat_shunt_mohm, c.vdut_shunt_mohm, c.battemu_fitted != 0, jig_check);

  EEPROM.get(BOND_CONFIG_EEPROM_ADDR, c);
  if (!_valid(&c)) return rpc_error(doc, "EEPROM verify failed");
  _config_result(doc, &c);
  return rpc_response(doc);  // always the last line of RPC API
}
