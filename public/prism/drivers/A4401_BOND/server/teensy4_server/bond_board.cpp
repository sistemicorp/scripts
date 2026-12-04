/*  Sistemi Corporation, copyright, all rights reserved, 2021-2026
 *  Martin Guthrie
 *
 *  BOND on-board I2C devices, see bond_board.h
 */
#include <Wire.h>
#include "bond_board.h"
#include "rpc_helpers.h"

INA226_WE ina226_vbat = INA226_WE(INA226_VBAT_I2C_ADDRESS);
INA226_WE ina226_vdut = INA226_WE(INA226_VDUT_I2C_ADDRESS);
TMP1075::TMP1075 tmp1075 = TMP1075::TMP1075(Wire);
CYPD3176::CYPD3176 cypd3176 = CYPD3176::CYPD3176(Wire);

/* ina226_read_mv
 * - triggered single measurement of the bus voltage, in mV
 */
uint16_t ina226_read_mv(INA226_WE &ina) {
  ina.startSingleMeasurement();
  float v = ina.getBusVoltage_V();
  return (uint16_t)(v * 1000.0f);
}

/* pd_status
 *  - CYPD3176 USB-PD status registers, read only
 *  - vbus_mv: USB-PD VBUS, 100 mV resolution
 *  - ibus_ma: USB-PD VBUS current, 50 mA resolution
 *  - pdo, rdo: the current contract, raw PDO/RDO
 */
String pd_status(void) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  CYPD3176::status_t st;
  if (!cypd3176.getStatus(st)) return rpc_error(doc, "CYPD3176 read failed");
  doc["result"]["device_mode"] = st.device_mode;
  doc["result"]["type_c_status"] = st.type_c_status;
  doc["result"]["pd_status"] = st.pd_status;
  doc["result"]["pdo"] = st.pdo;
  doc["result"]["rdo"] = st.rdo;
  doc["result"]["event_status"] = st.event_status;
  doc["result"]["vbus_mv"] = st.vbus_mv;
  doc["result"]["ibus_ma"] = st.ibus_ma;
  return rpc_response(doc);  // always the last line of RPC API
}
