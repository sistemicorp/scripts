/*  Sistemi Corporation, copyright, all rights reserved, 2021-2026
 *  Martin Guthrie
 *
 *  SPI to the DUT (mezzanine) on chip select 2, SPI_CS2_HDR4, see schematic Hdr4 sheet:
 *  J14-9 MOSI, J14-11 SCLK, J14-13 MISO, J14-15 CS2, 3.3V logic.
 *
 *  MOSI, SCLK and MISO are shared with all the MAX11311s (mode 0), so a DUT part on CS2
 *  must release (tri-state) MISO while CS2 is high.  Bit-banged, like the MAX11311 library.
 */
#pragma once

#include <Arduino.h>

#define SPI_XFER_MAX_BYTES  64  // most bytes in one spi_xfer() call

// internal API
void spi_cs2_xfer(const uint8_t *tx, uint8_t *rx, unsigned int len, uint8_t mode, bool lsb_first);

// RPC API
String spi_xfer(String tx_hex, int mode, bool lsb_first);
