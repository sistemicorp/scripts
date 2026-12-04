/**  Sistemi Corporation, Martin Guthrie
 *
 * CYPD3176 USB PD status over HPI. See cypd3176.h.
*/
#include <string.h>

#include "cypd3176.h"

namespace CYPD3176 {
  CYPD3176::CYPD3176(TwoWire& _wire, const uint8_t _i2cAddress): wire(_wire), i2cAddress(_i2cAddress) {}

  bool CYPD3176::read(const uint16_t reg, uint8_t *buf, const size_t len) {
    // HPI spec 2.1: 16-bit address, LSB first
    this->wire.beginTransmission(this->i2cAddress);
    this->wire.write((uint8_t)(reg & 0xFF));
    this->wire.write((uint8_t)(reg >> 8));
    // false = no STOP, so the read starts with a REPEATED START (HPI spec 2.2)
    if (this->wire.endTransmission(false) != 0) return false;

    size_t got = this->wire.requestFrom(this->i2cAddress, (size_t)len, true);
    if (got != len) {
      while (this->wire.available()) this->wire.read();
      return false;
    }
    for (size_t i = 0; i < len; i++) buf[i] = (uint8_t)this->wire.read();
    return true;
  }

  bool CYPD3176::readU8(const uint16_t reg, uint8_t& v) {
    return this->read(reg, &v, 1);
  }

  bool CYPD3176::readU32(const uint16_t reg, uint32_t& v) {
    uint8_t b[4];
    if (!this->read(reg, b, sizeof(b))) return false;
    v = (uint32_t)b[0] | ((uint32_t)b[1] << 8) | ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24);
    return true;
  }

  uint16_t CYPD3176::getDeviceId() {
    uint8_t b[2];
    if (!this->read(REG_SILICON_ID, b, sizeof(b))) return 0;
    return (uint16_t)(b[0] | (b[1] << 8));
  }

  bool CYPD3176::getStatus(status_t& st) {
    uint8_t vbus = 0;
    uint8_t ibus = 0;

    memset(&st, 0, sizeof(st));
    bool ok = this->readU8(REG_DEVICE_MODE, st.device_mode) &&
              this->readU8(REG_TYPE_C_STATUS, st.type_c_status) &&
              this->readU32(REG_PD_STATUS, st.pd_status) &&
              this->readU32(REG_CURRENT_PDO, st.pdo) &&
              this->readU32(REG_CURRENT_RDO, st.rdo) &&
              this->readU32(REG_EVENT_STATUS, st.event_status) &&
              this->readU8(REG_BUS_VOLTAGE, vbus) &&
              this->readU8(REG_BUS_CURRENT, ibus);
    if (!ok) {
      memset(&st, 0, sizeof(st));
      return false;
    }
    st.vbus_mv = (uint32_t)vbus * 100u;
    st.ibus_ma = (uint32_t)ibus * 50u;
    return true;
  }

}   // namespace CYPD3176
