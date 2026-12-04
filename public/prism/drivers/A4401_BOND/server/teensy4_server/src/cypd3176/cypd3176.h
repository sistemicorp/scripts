/**  Sistemi Corporation, Martin Guthrie
 *
 * CYPD3176 (EZ-PD BCR-PLUS) USB PD sink controller, read over its Host Processor Interface (HPI).
 * Refer to the HPI spec (002-33575):
 * https://www.infineon.com/assets/row/public/documents/24/44/infineon-ez-pd-tm-bcr-plus-bcr-lite-host-processor-interface-specification-cypd3176-cypd3178-usermanual-en.pdf
 *
 * HPI framing (HPI spec section 2), the same as the a61 drvr_usbpd.c driver:
 *   - register addresses are 16-bit, sent LSB first
 *   - a read is the address write, then a REPEATED START, then the read. A STOP between the two
 *     gets the read NAKed
 *   - a read that runs past the end of a register is NAKed, so every register is read at its own
 *     size, never as a block (the map is sparse)
 *   - the chip stretches SCL
 *
 * Read only: nothing here writes a command register. A RESET command reopens the sink FET, and the
 * other commands change the contract or the protection settings.
*/
#ifndef CYPD3176_H
#define CYPD3176_H

#include <stdint.h>   // uint16_t, etc.
#include <stddef.h>

#include <Arduino.h>
#include <Wire.h>     // TwoWire

namespace CYPD3176 {

  // HPI register addresses (HPI spec section 3.8 onwards)
  const uint16_t REG_DEVICE_MODE   = 0x0000;  // 1 byte
  const uint16_t REG_SILICON_ID    = 0x0002;  // 2 bytes, 0x2011 on BCR-PLUS
  const uint16_t REG_PD_STATUS     = 0x1008;  // 4 bytes
  const uint16_t REG_TYPE_C_STATUS = 0x100C;  // 1 byte: the spec says 4, but BUS_VOLTAGE is at 0x100D
  const uint16_t REG_BUS_VOLTAGE   = 0x100D;  // 1 byte, 100 mV
  const uint16_t REG_CURRENT_PDO   = 0x1010;  // 4 bytes
  const uint16_t REG_CURRENT_RDO   = 0x1014;  // 4 bytes
  const uint16_t REG_EVENT_STATUS  = 0x1034;  // 4 bytes, sticky, W1C
  const uint16_t REG_BUS_CURRENT   = 0x1058;  // 1 byte, 50 mA

  typedef struct {
    uint8_t device_mode;    // 0x81 = application firmware
    uint8_t type_c_status;  // bit 0 attached, bit 1 CC2, bits 4..2 partner type, bits 7..6 Rp
    uint32_t pd_status;     // bit 10 explicit contract
    uint32_t pdo;           // CURRENT_PDO raw
    uint32_t rdo;           // CURRENT_RDO raw
    uint32_t event_status;  // sticky events since boot (never cleared here)
    uint32_t vbus_mv;       // BUS_VOLTAGE * 100
    uint32_t ibus_ma;       // BUS_CURRENT * 50
  } status_t;

  class CYPD3176
  {
    public:
      // i2cAddress is the default address when A0, A1 and A2 is tied low
      explicit CYPD3176(TwoWire& wire, uint8_t i2cAddress = 0x08);

      // One HPI register read of len bytes. Returns false if the chip NAKed or returned short.
      bool read(uint16_t reg, uint8_t *buf, size_t len);

      // 0 if the read failed
      uint16_t getDeviceId();

      // Reads every status register at its own size. Returns false on the first failed read,
      // and st is then zeroed.
      bool getStatus(status_t& st);

    private:
      TwoWire& wire;
      uint8_t i2cAddress;
      bool readU8(uint16_t reg, uint8_t& v);
      bool readU32(uint16_t reg, uint32_t& v);
  };
}
#endif    // CYPD3176_H
