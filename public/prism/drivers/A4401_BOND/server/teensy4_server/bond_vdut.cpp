/*  Sistemi Corporation, copyright, all rights reserved, 2023-2026
 *  Martin Guthrie
 *
 *  VDUT supply, see bond_vdut.h
 *
 *  TPS55289 Settings
 *    REG_VOUT_FS
 *       FB set to Internal (Default Value)
 *       INTFB (internal feedback ratio) 0.0564 (0x11) (Default Value)
 *    REG_IOUT_LIMIT
 *       VDUT_ILIMIT_MA on the R69 10 mOhm sense resistor (power on default is 5A)
 *
 *  Faults: with internal feedback FB/INT is the fault output (VDUTSMPS_INT, low on a fault),
 *  vdut_fault_poll() reads STATUS every VDUT_FAULT_INT_MS while it is low or an OCP is being
 *  timed, otherwise every VDUT_FAULT_POLL_MS. An over voltage (OVP), a short (SCP) that is
 *  still there after the TPS55289 hiccup restart, or an over current (OCP) on every read for
 *  VDUT_OCP_TRIP_MS, disconnects VDUT from the DUT and latches the fault, see _fault_check()
 *  and vdut_get_fault().
 *  The latch blocks vdut_con(True) until vdut_reset(), vdut_en(False) then vdut_en(True), or
 *  reset (bond_reset()).
 */
#include <Wire.h>
#include "bond_vdut.h"
#include "bond_board.h"
#include "bond_pins.h"
#include "rpc_helpers.h"
#include "src/oled/bond_oled.h"

#define I2C_ADDR                  0x75
#define RESET_HOLD_MS             5

#define REG_VREF                  0x0
#define REG_IOUT_LIMIT            0x2
#define REG_VOUT_SR               0x3  // slew rate
#define REG_VOUT_FS               0x4  // feedback selection
#define REG_CDC                   0x5  // cable compensation
#define REG_MODE                  0x6
#define REG_STATUS                0x7

#define REG_STATUS_DEFAULT        0x1
#define REG_MODE_DEFAULT          0x32 // output disabled, freq unchanged, hiccup
                                       // discharge, FPWM
#define REG_MODE_OE               0x80

#define REG_STATUS_SCP            0x80  // short circuit protection
#define REG_STATUS_OCP            0x40  // over current protection
#define REG_STATUS_OVP            0x20  // over voltage protection
#define REG_STATUS_MODE_MASK      0x03
#define REG_STATUS_BOOST          0x00  // operating boost
#define REG_STATUS_BUCK           0x01  // operating buck
#define REG_STATUS_BUCKBOOST      0x02  // operating buckbost
#define REG_STATUS_FAULTS         (REG_STATUS_SCP | REG_STATUS_OCP | REG_STATUS_OVP)

// IOUT_LIMIT: bit 7 enables the limit, bits 6-0 are the ISP-ISN limit in 0.5 mV steps.
// VDUT is rated 1A (the Pogo board header sheets, see prism_bond.rst Schematic), the limit is
// set above that for the limit tolerance and DUT inrush.  The INA226 VDUT current reading
// saturates at ~1.6A on a 50 mOhm R50 (~0.4A on 200 mOhm).
#define REG_IOUT_LIMIT_EN         0x80
#define REG_IOUT_LIMIT_STEP_UV    500
#define VDUT_SENSE_MOHM           10    // R69
#define VDUT_ILIMIT_MA            1500
#define REG_IOUT_LIMIT_VALUE      (REG_IOUT_LIMIT_EN | \
                                   (VDUT_ILIMIT_MA * VDUT_SENSE_MOHM / REG_IOUT_LIMIT_STEP_UV))

#define VDUT_FAULT_POLL_MS        100  // STATUS read period when FB/INT is not low
#define VDUT_FAULT_INT_MS         1    // STATUS read period while FB/INT is low or OCP is timed
#define VDUT_OCP_TRIP_MS          50   // OCP this long disconnects, shorter is DUT cap inrush
#define VDUT_OCP_TRIP_READS       10   // and on at least this many STATUS reads in a row
// a STATUS bit stays set until it is read, so the first read after a gap (an RPC blocked loop())
// can show an OCP that is already over, after a gap longer than this STATUS is read again for
// OCP, see _status_read()
#define VDUT_OCP_GAP_MS           (5 * VDUT_FAULT_INT_MS)
// SCP: the TPS55289 stops for 76 ms (hiccup) and soft starts again for 3.6 ms, a short that is
// still there sets SCP again.  SCP read again VDUT_SCP_TRIP_MS or more after it was first read
// is a short, one SCP is the DUT inrush at a low VDUT.  No SCP read for VDUT_SCP_FORGET_MS, the
// next SCP starts again.
#define VDUT_SCP_TRIP_MS          100
#define VDUT_SCP_FORGET_MS        250

#define VDUT_TOL_MV               25
#define VDUT_SETTLE_MS            10
// REG_VOUT_SR 0 is 1.25 mV/us, a full step (VDUT_MIN_MV to VDUT_MAX_MV) ramps in ~15 ms
#define VDUT_SETTLE_MAX_MS        (VDUT_SETTLE_MS + (VDUT_MAX_MV - VDUT_MIN_MV) / 1250 + 10)

static char buf[LINE_MAX_LENGTH];
static bool _enabled = false;  // TPS55289 enabled and initialized by vdut_init()
static uint8_t _fault_seen = 0;     // STATUS fault bits read since the last vdut_get_fault()
static uint8_t _fault_latched = 0;  // fault bits that disconnected VDUT
static bool _connected = false;     // VDUT_CONNECT_PIN asserted
static bool _ocp_active = false;    // every STATUS read since _ocp_start_ms had OCP
static uint32_t _ocp_start_ms = 0;
static uint16_t _ocp_reads = 0;     // STATUS reads with OCP since _ocp_start_ms
static uint32_t _status_last_ms = 0;  // last STATUS read, see _status_read()
static bool _scp_active = false;    // SCP read at _scp_start_ms, and last at _scp_last_ms
static uint32_t _scp_start_ms = 0;
static uint32_t _scp_last_ms = 0;
static uint32_t _fault_poll_ms = 0;

static int _i2c_write(const uint8_t *data, uint8_t len) {
  Wire.beginTransmission(I2C_ADDR);
  Wire.write(data, len);
  return Wire.endTransmission();
}

static int _read_reg(uint8_t reg, uint8_t *value) {
  int rc = _i2c_write(&reg, 1);
  if (rc) return rc;
  if (Wire.requestFrom(I2C_ADDR, 1) != 1 || !Wire.available()) return -1;
  *value = Wire.read();
  return 0;
}

static int _write_reg(uint8_t reg, uint8_t value) {
  uint8_t data[] = {reg, value};
  return _i2c_write(data, sizeof(data));
}

static int _vdut_oe(bool en) {
  return _write_reg(REG_MODE, REG_MODE_DEFAULT | (en ? REG_MODE_OE : 0));
}

static void _vdut_hw_reset(void) {
  // toggle EN pin to reset
  digitalWrite(VDUT_SMPS_EN_PIN, LOW);
  delay(RESET_HOLD_MS);
  digitalWrite(VDUT_SMPS_EN_PIN, HIGH);
  delay(RESET_HOLD_MS);
}

/* vdut_set_mv
 * - TPS55289 is a buck-boost from VBUS (USB-PD), VDUT below VBUS is buck, near VBUS is
 *   buck-boost, above VBUS is boost.  VBUS is 15V on BOND rev2, 20V on rev3
 *   (rev3 measured: buck to 18V, buck-boost at 20V, 19.975V on 19.9V VBUS)
 * - From TPS55289 DS
 *     VOUT = VREF / INTERNAL_FEEDBACK, INTERNAL_FEEDBACK = 0.0564
 *     VREF_SETTING = ((VOUT * INTFB) - VREF_MIN) / VREF_STEP_SIZE = (VOUT * 0.0564 - 0.045) / 0.000564
 *     in mV, rounded: (mV - 798 + 5) / 10
 * - mv must already be in range VDUT_MIN_MV..VDUT_MAX_MV
 */
int vdut_set_mv(uint16_t mv) {
  uint16_t vref = (mv - 798 + 5) / 10;
  uint8_t data[] = {REG_VREF, (uint8_t)(vref & 0xFF), (uint8_t)((vref >> 8) & 0x7)};
  int rc = _i2c_write(data, sizeof(data));
  if (rc) {
    snprintf(buf, LINE_MAX_LENGTH, "vdut i2c %d", rc);
    oled_print(OLED_LINE_DEBUG, buf, true);
    return -1;
  }
  return 0;
}

static void _fault_timers_clear(void) {
  _ocp_active = false;
  _scp_active = false;
}

void vdut_connect(bool assert) {
  digitalWrite(VDUT_CONNECT_PIN, assert ? HIGH : LOW);
  // a fault after a connect is a new one, the DUT inrush, not one that was being timed
  if (assert && !_connected) _fault_timers_clear();
  _connected = assert;
}

void vdut_fault_clear(void) {
  _fault_seen = 0;
  _fault_latched = 0;
  _fault_timers_clear();
}

/* _status_read
 * - read STATUS for _fault_check()
 * - a STATUS bit stays set until it is read.  After a gap of more than VDUT_OCP_GAP_MS since the
 *   last read (an RPC blocked loop()), an OCP bit can be from an over current that is already
 *   over, for example the DUT cap inrush.  STATUS is then read again, and OCP is taken from the
 *   second read, the TPS55289 sets it again while it is still current limiting.  SCP and OVP are
 *   taken from both reads, each is a fault that happened.  The first read's faults are also
 *   kept for vdut_get_fault()
 * - without the second read, back to back RPCs longer than VDUT_OCP_GAP_MS restarted the OCP
 *   timing on every read, and an over current that lasted never disconnected VDUT
 * - returns 0 on success
 */
static int _status_read(uint8_t *status) {
  bool gap = millis() - _status_last_ms > VDUT_OCP_GAP_MS;
  if (_read_reg(REG_STATUS, status)) return -1;
  if (gap && (*status & REG_STATUS_OCP)) {
    uint8_t again = 0;
    _fault_seen |= *status & REG_STATUS_FAULTS;
    if (_read_reg(REG_STATUS, &again)) return -1;
    *status = again | (*status & (REG_STATUS_SCP | REG_STATUS_OVP));
  }
  _status_last_ms = millis();
  return 0;
}

/* _fault_check
 * - every STATUS read comes here, the fault bits are kept in _fault_seen for vdut_get_fault()
 * - a fault sets its STATUS bit, the read clears it, and the bit is set again while the fault
 *   is still there.  So one read can show a fault that is already over (DUT cap inrush), and a
 *   fault is judged over several reads, never by one:
 *   - OVP disconnects VDUT at once
 *   - SCP when it is read again VDUT_SCP_TRIP_MS or more after it was first read, that is after
 *     the TPS55289 hiccup restart, with no gap of VDUT_SCP_FORGET_MS without it
 *   - OCP when it is on every read for VDUT_OCP_TRIP_MS and at least VDUT_OCP_TRIP_READS reads,
 *     a read without it starts again.  While OCP is timed STATUS is read every
 *     VDUT_FAULT_INT_MS, so the end of an inrush or a load peak is seen.  An RPC that blocks
 *     loop() delays the reads, and so the trip, the TPS55289 current limit protects meanwhile.
 *     After such a gap the OCP bit can be left from before it, _status_read() reads STATUS
 *     again, so the timing goes on across RPCs only while the OCP is still there
 * - status: from _status_read()
 */
static void _fault_check(uint8_t status) {
  uint8_t faults = status & REG_STATUS_FAULTS;
  uint32_t now = millis();
  _fault_seen |= faults;

  bool trip = faults & REG_STATUS_OVP;

  if (faults & REG_STATUS_SCP) {
    if (!_scp_active || now - _scp_last_ms >= VDUT_SCP_FORGET_MS) {
      _scp_active = true;
      _scp_start_ms = now;
    } else if (now - _scp_start_ms >= VDUT_SCP_TRIP_MS) {
      trip = true;
    }
    _scp_last_ms = now;
  }

  if (!(faults & REG_STATUS_OCP)) {
    _ocp_active = false;
  } else if (!_ocp_active) {
    _ocp_active = true;
    _ocp_start_ms = now;
    _ocp_reads = 1;
  } else {
    if (_ocp_reads < 0xFFFF) _ocp_reads++;
    if (now - _ocp_start_ms >= VDUT_OCP_TRIP_MS && _ocp_reads >= VDUT_OCP_TRIP_READS) trip = true;
  }
  if (!trip) return;

  vdut_connect(false);
  _fault_timers_clear();
  if (!_fault_latched) {
    snprintf(buf, LINE_MAX_LENGTH, "vdut fault %02x off", faults);
    oled_print(OLED_LINE_ERROR, buf, true);
  }
  _fault_latched |= faults;
}

/* _int_asserted
 * - FB/INT is on D40 on rev 2 and on D12 on rev 3, both have a pull-up, the pin that is not
 *   connected reads high, see bond_pins.h
 */
static bool _int_asserted(void) {
  return digitalRead(VDUTSMPS_INT_REV2) == LOW || digitalRead(VDUTSMPS_INT_REV3) == LOW;
}

/* vdut_fault_poll
 * - called from loop(), reads STATUS every VDUT_FAULT_INT_MS while FB/INT (VDUTSMPS_INT) is
 *   low or an OCP is being timed, otherwise every VDUT_FAULT_POLL_MS, see _fault_check()
 * - an RPC that takes long (vdut_read with a large avg) delays the poll, the TPS55289 current
 *   limit and hiccup mode still protect in the meantime
 */
void vdut_fault_poll(void) {
  if (!_enabled) return;
  uint32_t now = millis();
  uint32_t period = (_ocp_active || _int_asserted()) ? VDUT_FAULT_INT_MS : VDUT_FAULT_POLL_MS;
  if (now - _fault_poll_ms < period) return;
  _fault_poll_ms = now;

  uint8_t status = 0;
  if (_status_read(&status)) return;
  _fault_check(status);
}

/* vdut_init
 * - reset the TPS55289, confirm it answers, lowest slew rate, current limit, enable the output
 * - VDUT is the TPS55289 default (5V) after this, vdut_set() to change it
 * - clears a latched fault, see vdut_fault_poll()
 */
int vdut_init(void) {
  uint8_t status = 0;
  uint8_t ilimit = 0;
  _enabled = false;
  vdut_fault_clear();
  _vdut_hw_reset();

  if (_read_reg(REG_STATUS, &status)) {
    oled_print(OLED_LINE_DEBUG, "vdut status read", true);
    return -1;
  }
  if (status != REG_STATUS_DEFAULT) {
    snprintf(buf, LINE_MAX_LENGTH, "vdut status %x", status);
    oled_print(OLED_LINE_DEBUG, buf, true);
    return -1;
  }
  // lowest slew rate, there is a large cap to charge and we don't want excessive current
  if (_write_reg(REG_VOUT_SR, 0) || _write_reg(REG_IOUT_LIMIT, REG_IOUT_LIMIT_VALUE) ||
      _read_reg(REG_IOUT_LIMIT, &ilimit) || ilimit != REG_IOUT_LIMIT_VALUE ||
      _write_reg(REG_MODE, REG_MODE_DEFAULT) || _vdut_oe(true)) {
    oled_print(OLED_LINE_DEBUG, "vdut init write", true);
    return -1;
  }
  _enabled = true;
  return 0;
}

String vdut_set(uint16_t mv) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

  if (mv > VDUT_MAX_MV) return rpc_error(doc, "invalid arg exceeds maximum");
  if (mv < VDUT_MIN_MV) return rpc_error(doc, "invalid arg below minimum");
  if (!_enabled) return rpc_error(doc, "VDUT not enabled, vdut_en(True) or vdut_reset()");
  if (vdut_set_mv(mv)) return rpc_error(doc, "TPS55289 i2c write");

  // the output ramps at the slew rate, wait until it is in tolerance, or the max settle time
  uint32_t start = millis();
  delay(VDUT_SETTLE_MS);
  uint16_t measured_mv = ina226_read_mv(ina226_vdut);
  while ((measured_mv > mv + VDUT_TOL_MV || measured_mv < mv - VDUT_TOL_MV) &&
         millis() - start < VDUT_SETTLE_MAX_MS) {
    delay(1);
    measured_mv = ina226_read_mv(ina226_vdut);
  }
  doc["result"]["mv"] = mv;
  doc["result"]["measured_mv"] = measured_mv;

  snprintf(buf, LINE_MAX_LENGTH, "vdut %u %u mV", mv, measured_mv);
  if (measured_mv > mv + VDUT_TOL_MV || measured_mv < mv - VDUT_TOL_MV) {
    oled_print(OLED_LINE_DEBUG, buf, true);
    return rpc_error(doc, "set vdut beyond tolerance limit");
  }
  oled_print(OLED_LINE_DEBUG, buf, false);
  return rpc_response(doc);  // always the last line of RPC API
}

/* vdut_read
 *  - VDUT INA226 bus voltage (V) and current (mA), averaged over avg samples
 *  - avg: 1, 4, 16, 64, 128, 256 or 512, the read takes avg * 2.2 ms, see ina226_read_avg()
 */
String vdut_read(uint16_t avg) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

  float v, ima;
  if (ina226_read_avg(ina226_vdut, avg, &v, &ima)) return rpc_error(doc, INA226_AVG_ERROR);
  doc["result"]["v"] = v;
  doc["result"]["ima"] = ima;
  return rpc_response(doc);  // always the last line of RPC API
}

/* vdut_con
 *  - set VDUT_EN pin, active (asserted) HIGH, connects VDUT to the DUT
 *  - connect is refused while a fault is latched, see vdut_fault_poll()
 */
String vdut_con(bool assert) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  if (assert && _fault_latched) {
    return rpc_error(doc, "VDUT fault latched, see vdut_get_fault, clear with vdut_reset or reset");
  }
  vdut_connect(assert);
  doc["result"]["assert"] = assert;
  doc["result"]["level"] = assert;
  return rpc_response(doc);  // always the last line of RPC API
}

/* vdut_en
 *  - VDUTSMPS_EN pin, active (asserted) HIGH, enables TPS55289
 *  - low level, the TPS55289 stays enabled from boot, use vdut_con() to turn VDUT on/off at the DUT
 *  - disable resets the TPS55289 registers, so enable (when disabled) re-runs vdut_init(),
 *    VDUT is then the TPS55289 default (5V), vdut_set() to change it
 */
String vdut_en(bool assert) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  if (!assert) {
    digitalWrite(VDUT_SMPS_EN_PIN, LOW);
    _enabled = false;
  } else if (!_enabled) {
    if (vdut_init()) return rpc_error(doc, "vdut_init failed");
  }
  doc["result"]["assert"] = assert;
  doc["result"]["level"] = assert;
  return rpc_response(doc);  // always the last line of RPC API
}

/* vdut_get_fault
 *  - TPS55289 status register faults since the last vdut_get_fault (also those read by
 *    vdut_fault_poll()), a latched fault, and the operating mode
 *  - latched: a fault disconnected VDUT, its bits stay set until vdut_reset() or reset
 */
String vdut_get_fault(void) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API

  uint8_t status = 0;
  if (_status_read(&status)) {
    if (!digitalRead(VDUT_SMPS_EN_PIN)) return rpc_error(doc, "VDUT not enabled, vdut_en(True) or vdut_reset()");
    return rpc_error(doc, "TPS55289 i2c read");
  }
  _fault_check(status);
  uint8_t faults = _fault_seen | _fault_latched;
  _fault_seen = 0;

  doc["result"]["short_protection"] = (faults & REG_STATUS_SCP) != 0;
  doc["result"]["over_current_protection"] = (faults & REG_STATUS_OCP) != 0;
  doc["result"]["over_voltage_protection"] = (faults & REG_STATUS_OVP) != 0;
  doc["result"]["latched"] = _fault_latched != 0;
  switch (status & REG_STATUS_MODE_MASK) {
    case REG_STATUS_BOOST:     doc["result"]["mode"] = "boost"; break;
    case REG_STATUS_BUCK:      doc["result"]["mode"] = "buck"; break;
    case REG_STATUS_BUCKBOOST: doc["result"]["mode"] = "buck_boost"; break;
    default:                   doc["result"]["mode"] = "unknown"; break;
  }
  return rpc_response(doc);  // always the last line of RPC API
}

/* vdut_reset
 *  - reset the TPS55289 and re-init, VDUT is then the TPS55289 default (5V)
 */
String vdut_reset(void) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  if (vdut_init()) return rpc_error(doc, "vdut_init failed");
  return rpc_response(doc);  // always the last line of RPC API
}
