# Sistemi Prism Demo Example Scripts

## first_test
* A small board test, the start of Your First Test in the documentation
* Uses the "fake" HWDRV and pretend readings, no hardware is needed

## prod_v0
* Three examples
  * prod_0
    * all APIs in use
  * prod_1
    * how "subs" work in replacing values in a script
  * prod_2
    * how multiple tests work
* These examples use the "fake" HWDRV, which sets the number of channels
  * As an experiment, edit the driver (./public/prism/drivers/fake/hwdrv_fake.py) and change NUM_CHANNELS, up to 8

## headless_v0
* Runs an external command, reads its output and records measurements
* No operator prompts, so it can run without the GUI, see Headless Mode in the documentation
  * `python prism_run.pyc --script public/prism/scripts/example/headless_v0/headless_0.scr --sub Serial=SN0001`
* Uses the "fake" HWDRV, no hardware is needed

## rest_v0
* A program on the same computer or LAN starts the script, sends it a reading, and gets a result back
* Uses the "rest" HWDRV, see ./public/prism/drivers/rest/README.md
  * set `rest_api_token` in settings.json first
* prod_v0/githubci_0 uses the same HWDRV to test firmware from a GitHub workflow, which loads the script

## dso_v0
* example connecting to an Agilent DSO7104B using the VISA modules, on USB or Ethernet
  * one scope shared by all channels (`{"shared": true}`), or one scope per channel
  * without the DSO, the system will fail to run the script
* As an experiment, if you have a similar Agilent DSO, you should be able to modify the driver and use your scope
  * see ./public/prism/drivers/agilent_dso_usb_1

## teensy4_v0
* Various Teensy4 scripts and examples.
* Teensy4 information can be found here: https://www.pjrc.com/store/teensy41.html
* The ProgFresh and Update scripts set `"exclusive": true`, no other script may be loaded

## BOND
* Example Bed of Nails Design, a Sistemi open source Board Level Tester (BLT)
* BOND is based on the Teensy4
* The progfresh, update and config scripts set `"exclusive": true`, they reboot the BOND

## brother_v0
* Example

## nRF52833-DK
* Example how to discover and program NRF.

## barcode_count_v0
* Count items with a USB barcode scanner, each scan of P###-S##### is one result
* Uses the scanners HWDRV, which finds the scanner and restarts the script after each scan
* Make QR code sheets with `make_barcodes.py`, see sample `barcodes_P001.pdf`
