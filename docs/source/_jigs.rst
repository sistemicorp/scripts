Test Jigs
#########

Test Jigs are used in production to test your product, which is referred to as Device Under Test (DUT).
These are custom designed fixtures that interface your product (DUT) to the Prism programs.

In general, it is your responsibility to develop your own test jigs based on your requirements.
Sistemi (in general) does not build jigs.  That being said, Sistemi has an open source jig controller,
:doc:`BOND <prism_bond>`.  You design only the board with the spring probes for your DUT.

.. image:: static/Screenshot_jigs_01.png


Definitions
===========

Interface Board
---------------

* A Printed Circuit Board (PCB) that has spring probes and some type of controller that
  the Prism can talk to, to take measurements, and otherwise control the stimulus to the DUT.
* Is custom developed depending on the DUT test measurement and stimulus requirements


Interface Controller
--------------------

* A device with USB connectivity and a processor in which Prism can control and
  otherwise interface to
* Examples that could be used, Teensy4 Arduino, and Raspberry Pi.
* An ``Interface Controller`` may be designed into the ``Interface Board`` or
  it can be a daughter card that plugs into an ``Interface Board``
* Sistemi has developed :doc:`BOND <prism_bond>`, based on the Teensy 4.1 module


Bed of Nails
------------

* An arrangement of spring mounted probes that make electrical connection to test points
  on the DUT
* Bed of Nails (probes) can wear out over time, you may want to consider a design that
  allows the Bed Of Nails to be replaced independently of the Interface Board electronics.


Nest
----

* A landing site for the DUT
* designed to make alignment between the Bed of Nails and the DUT test points
* Usually has two "dowels" that will align with holes on the DUT for precise positioning



Operator Indicators
===================

The operator watches the jig, not the Prism screen.  The :doc:`Test Portal <test_portal_guide>` is for the
supervisor.  So a production jig needs,

* **PASS, FAIL and testing lights**, or a simple display, on each jig, where the operator can see them with
  the jig closed.  The driver's `show_pass_fail` function sets the lights, and `show_msg` gets the test item, its
  result and the progress for a display
* **a switch that detects that the jig is closed**, so the test starts without touching the computer.  The
  driver's `play` function reads it

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Prism
     - `show_pass_fail` argument that is true
   * - A test is running
     - `o`, other
   * - The unit passed
     - `p`, pass
   * - The unit failed, timed out, or had an `INTERNAL_ERROR`
     - `f`, fail
   * - An item failed and the script goes on, or the script crashed (`INTERNAL_FAIL`)
     - none, the lights are off

The :doc:`BOND <prism_bond>` and Teensy4 drivers set the lights and read the switch, they don't use a display.
On the Teensy4 the switch is off until you set `JIG_CLOSE_GPIO` in `Teensy4.py`.  See
:ref:`Discover Channels <prism_drivers:Discover Channels>` for the driver functions.

Avoid test items that ask the operator to press a button or type on the screen, they take the operator's eyes
off the jig.


Teensy4 Interface Controller
============================

This is for a jig with your own electronics around a Teensy4 module.  To use a finished board, see
:doc:`BOND <prism_bond>`.

Teensy4 is a reference design that you may or may not be able to use, depending on your DUT testing
requirements.  The intent here is to reuse this design to bootstrap your test jig design.

Prism ``scripts`` repo includes Teensy4 code to support your Interface board requirements.  Note that
the support code is compatible with Teensy 4.0 and 4.1 modules.

Teensy4 information is here https://www.pjrc.com/store/teensy41.html

