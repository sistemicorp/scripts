/*  Sistemi Corporation, copyright, all rights reserved, 2021-2026
 *  Martin Guthrie
 *
 *  RPC response helpers, see rpc_helpers.h
 */
#include "rpc_helpers.h"
#include "src/oled/bond_oled.h"
#include "bond_config.h"

static JsonDocument doc;
static bool show_on_display = true;
static bool show_name_pending = false;

/* rpc_show_name_on_first_call
 * - setup() calls it when setup passed, the first RPC then shows the BOND name on the top
 *   display line, in place of SETUP:COMPLETE (a setup failure stays on the top line)
 */
void rpc_show_name_on_first_call(void) {
  show_name_pending = true;
}

/* rpc_begin
 * - sets up (initializes) the response document for an RPC function
 * - the RPC is assumed to succeed, rpc_error() marks it failed
 */
JsonDocument &rpc_begin(const char *method, bool show) {
  show_on_display = show;
  doc.clear();
  doc["success"] = true;
  doc["method"] = method;
  doc["result"].to<JsonObject>();
  return doc;
}

/* rpc_response
 * - serializes the response document into the String returned to the caller
 * - shows the method on the display, inverted on error
 * - the first RPC after a good setup shows the BOND name on the top line
 */
String rpc_response(JsonDocument &doc) {
  bool success = doc["success"].as<bool>();
  if (show_name_pending) {
    show_name_pending = false;
    oled_print(OLED_LINE_STATUS, bond_name(), false);
  }
  if (show_on_display || !success) {
    oled_print(OLED_LINE_RPC, doc["method"].as<const char *>(), !success);
  }

  if (measureJson(doc) > RPC_RESPONSE_MAX) {
    const char *method = doc["method"].as<const char *>();
    String m = method ? method : "";
    doc.clear();
    doc["success"] = false;
    doc["method"] = m;
    doc["result"]["error"] = "RPC response too long";
  }

  String s;
  serializeJson(doc, s);
  return s;
}

/* rpc_error
 * - marks the RPC failed with an error string, and returns the response
 */
String rpc_error(JsonDocument &doc, const char *error) {
  doc["success"] = false;
  doc["result"]["error"] = error;
  return rpc_response(doc);
}
