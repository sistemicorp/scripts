/*  Sistemi Corporation, copyright, all rights reserved, 2021-2026
 *  Martin Guthrie
 *
 *  BOND on-board I2C devices shared by several modules, defined in bond_board.cpp
 */
#pragma once

#include <INA226_WE.h>
#include "src/tmp1075/TMP1075.h"
#include "src/cypd3176/cypd3176.h"

#define INA226_VBAT_I2C_ADDRESS 0x40
#define INA226_VDUT_I2C_ADDRESS 0x41
// INA226 shunt resistors are in the board config, see bond_config.h
#define INA226_CURRENT_RANGE_A  1.0f

extern INA226_WE ina226_vbat;
extern INA226_WE ina226_vdut;
extern TMP1075::TMP1075 tmp1075;
extern CYPD3176::CYPD3176 cypd3176;

uint16_t ina226_read_mv(INA226_WE &ina);
int ina226_read_avg(INA226_WE &ina, uint16_t avg, float *v, float *ima);
#define INA226_AVG_ERROR "avg must be 1, 4, 16, 64, 128, 256 or 512"

// RPC API
String pd_status(void);
