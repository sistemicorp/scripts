/*  Sistemi Corporation, copyright, all rights reserved, 2021-2026
 *  Martin Guthrie
 *
 *  SPI to the DUT on chip select 2, see bond_spi.h
 */
#include "bond_spi.h"
#include "bond_pins.h"
#include "rpc_helpers.h"

#define SPI_HALF_CLK_US  2  // half an SCLK period, ~200 kHz like the MAX11311 bit-bang

/* spi_cs2_xfer
 * - one transfer of len bytes on CS2, rx gets the bytes read on MISO
 * - mode 0-3: CPOL (bit 1) is the SCLK idle level, CPHA (bit 0) 0 samples on the leading
 *   edge, 1 on the trailing edge.  MISO is read just before the sampling edge
 * - SCLK is at the idle level before CS2 goes low (the AD9833, mode 2, needs this)
 * - SCLK and MOSI are left low after CS2 goes high, the MAX11311s use mode 0
 */
void spi_cs2_xfer(const uint8_t *tx, uint8_t *rx, unsigned int len, uint8_t mode, bool lsb_first) {
  const bool cpol = mode & 0x2;
  const bool cpha = mode & 0x1;

  digitalWrite(SPI_SCLK_Pin, cpol);
  delayMicroseconds(SPI_HALF_CLK_US);
  digitalWrite(SPI_CS2_HDR4_Pin, LOW);
  delayMicroseconds(SPI_HALF_CLK_US);

  for (unsigned int n = 0; n < len; n++) {
    uint8_t in = 0;
    for (uint8_t i = 0; i < 8; i++) {
      const uint8_t mask = lsb_first ? (0x01 << i) : (0x80 >> i);
      const bool out = tx[n] & mask;
      if (!cpha) {
        digitalWrite(SPI_MOSI_Pin, out);
        delayMicroseconds(SPI_HALF_CLK_US);
        if (digitalRead(SPI_MISO_Pin)) in |= mask;
        digitalWrite(SPI_SCLK_Pin, !cpol);  // leading edge, sample
        delayMicroseconds(SPI_HALF_CLK_US);
        digitalWrite(SPI_SCLK_Pin, cpol);   // trailing edge
      } else {
        digitalWrite(SPI_SCLK_Pin, !cpol);  // leading edge, shift out
        digitalWrite(SPI_MOSI_Pin, out);
        delayMicroseconds(SPI_HALF_CLK_US);
        if (digitalRead(SPI_MISO_Pin)) in |= mask;
        digitalWrite(SPI_SCLK_Pin, cpol);   // trailing edge, sample
        delayMicroseconds(SPI_HALF_CLK_US);
      }
    }
    rx[n] = in;
  }

  delayMicroseconds(SPI_HALF_CLK_US);
  digitalWrite(SPI_CS2_HDR4_Pin, HIGH);
  delayMicroseconds(SPI_HALF_CLK_US);
  digitalWrite(SPI_SCLK_Pin, LOW);
  digitalWrite(SPI_MOSI_Pin, LOW);
}

static int _hex_nibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

/* spi_xfer
 * - SPI transfer on CS2 (SPI_CS2_HDR4), see spi_cs2_xfer()
 * - tx_hex: bytes to send as hex, "2100" is 0x21 0x00, 1-64 bytes
 * - mode: SPI mode 0-3, lsb_first: bit order
 * - result rx: the bytes read on MISO as hex, same length as tx_hex
 */
String spi_xfer(String tx_hex, int mode, bool lsb_first) {
  JsonDocument &doc = rpc_begin(__func__);  // always first line of RPC API
  if (mode < 0 || mode > 3) return rpc_error(doc, "mode must be 0-3");

  const unsigned int hex_len = tx_hex.length();
  if (hex_len == 0 || (hex_len % 2)) return rpc_error(doc, "tx_hex must be 2 hex digits per byte");
  const unsigned int len = hex_len / 2;
  if (len > SPI_XFER_MAX_BYTES) return rpc_error(doc, "tx_hex is limited to 64 bytes");

  uint8_t tx[SPI_XFER_MAX_BYTES];
  uint8_t rx[SPI_XFER_MAX_BYTES];
  for (unsigned int n = 0; n < len; n++) {
    int hi = _hex_nibble(tx_hex[2 * n]);
    int lo = _hex_nibble(tx_hex[2 * n + 1]);
    if (hi < 0 || lo < 0) return rpc_error(doc, "tx_hex is not hex");
    tx[n] = (uint8_t)((hi << 4) | lo);
  }

  spi_cs2_xfer(tx, rx, len, (uint8_t)mode, lsb_first);

  static const char digits[] = "0123456789abcdef";
  char rx_hex[2 * SPI_XFER_MAX_BYTES + 1];
  for (unsigned int n = 0; n < len; n++) {
    rx_hex[2 * n] = digits[rx[n] >> 4];
    rx_hex[2 * n + 1] = digits[rx[n] & 0xf];
  }
  rx_hex[2 * len] = '\0';
  doc["result"]["rx"] = rx_hex;  // copied into the document
  return rpc_response(doc);  // always the last line of RPC API
}
