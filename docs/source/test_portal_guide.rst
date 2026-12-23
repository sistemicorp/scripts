Test Portal Guide
#################

This page is for the production test supervisor, or line lead, who watches a Prism station for
production problems while they happen.  The `Test Portal` is the Prism page that shows the running
tests, their measurements and the reason for each failure.

**The person testing units does not read the Test Portal.**  They load units in the jig and look at the
PASS/FAIL lights or display on the jig, see the :doc:`Operator Guide <operator_guide>`.  The Portal has
more detail than they need, and reading it slows the line.


Where to Look
*************

.. list-table::
   :header-rows: 1
   :widths: 28 32 40

   * - Look at
     - Who
     - To see
   * - The jig's lights or display
     - Operator
     - Pass or fail of the unit in the jig
   * - `Test Portal` on Prism
     - Supervisor, test developer
     - One station, now: what each jig is doing, and why the last unit failed
   * - `Home` and `Result Analytics` on Lente
     - Supervisor, production manager
     - All stations, and earlier results: yield, common failures and test time

Start in Lente to find the station with the problem, then look at that station's Test Portal.


Open the Test Portal
********************

The Portal opens in its own browser tab when a traveller is scanned, and stays open during production.
Look at it on the station's own screen.  If the tab is hidden, click the script's name under
`Script Runners` in the left menu of Prism.

Don't log in to the station from another computer to watch it.  Only one person at a time can be logged in,
and taking over stops the running tests.  To watch from your desk use Lente.


What It Shows
*************

.. image:: static/Screenshot_test_01.png
   :alt: Test Portal with four jigs, all passed

Each jig has its own numbered box, called a channel, with

* the state, in the colored bar
* the progress, with the test item that is running
* the log: every test item, and its measurements with their limits.  The newest line is at the bottom

The chart on the left shows the passed and failed units, and the yield, of this script.  The `System Log`
below it has messages from Prism, for example that Lente accepted the results.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - State
     - Meaning
   * - `READY`
     - Waiting for the first unit
   * - `RUNNING`
     - Testing
   * - `FAILING`
     - A test item has failed, and the script goes on with the other items
   * - `PASS`
     - The last unit passed
   * - `FAIL`
     - The last unit did not pass.  Read the end of the log, it can also be a timeout or an
       `INTERNAL_ERROR`
   * - `INTERNAL_FAIL`
     - The test script crashed.  This says nothing about the unit

The name of the browser tab shows the state of the whole station, for example `RUNNING`, or
`Waiting for operator` when a test asks a question.


Read a Failure
**************

.. image:: static/Screenshot_operator_fail.png
   :alt: A failed test, the reason is at the end of the log

Read the end of the log first.  The large line is the result and the test time.  Below it is the reason: the
failure code and message from the script, here `TST020-2 Component banana R1`, or the name of the test item
when the script has no message for it.

Then look higher in the log for the measurement in red.  Here `bananas` measured 7.423 dB, and the limit
is 6 dB.  A value just past the limit and a value that is far off often have different causes.

The log is cleared when the next unit starts.  To read it later, find the result in `Result Search` in Lente.


Spot a Problem
**************

One failed unit is normal.  Look for a pattern.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Do this
   * - The same test item fails on several units in a row, on one jig
     - Suspect the jig: the probes, a cable, or how the unit sits.  Test a unit that is known to be good
   * - The same test item fails on all the jigs
     - Suspect the units, or a new version of the script.  Check the other stations in Lente
   * - `INTERNAL_ERROR` at the end of the log, or `INTERNAL_FAIL`
     - Suspect the test equipment or the script.  The unit may be good, see `Failures That Are Not the Unit`_
   * - `TIMEOUT` at the end of the log
     - A test item took too long.  If it was waiting for an answer, nobody answered in time.  If not,
       tell the test developer
   * - A measurement passes, but gets closer to its limit unit after unit
     - Something is drifting.  Look for the cause before units start to fail
   * - `RUNNING` for much longer than usual
     - The test may be stuck, or waiting for an answer
   * - Lente is not connected, or `Staged` keeps going up
     - Testing can go on.  Results are kept on the station and sent later.  Have the network checked
   * - `Health Check Critical -- Testing Disabled`
     - Stop using the station until the problem in the `System Log` is fixed

When the jig is the problem, take it out of use.  Don't look for the fault in a failed unit at the station, see
:ref:`Keep Repair Off the Line <line_lead_guide:4. Keep Repair Off the Line>`.


Failures That Are Not the Unit
******************************

The lights on the jig can't show why a unit failed.  A unit with an `INTERNAL_ERROR` result gets the same FAIL
light as a bad unit, so the operator puts it with the failures.

When you see `INTERNAL_ERROR` in the Portal or in Lente, take those units out of the failure bin.  Test
them again after the equipment or the script is fixed.


The Buttons
***********

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Button
     - What it does
   * - `START ALL`
     - Starts all the jigs.  Not needed when the jigs start by themselves on closing
   * - The jig's number
     - Starts only that jig
   * - `Abort All`
     - Stops the tests on **all** the jigs of this script.  The aborted units are saved as failures
   * - `Exit Script Runner`
     - Ends testing with this script, for example at the end of a lot.  Scan a traveller to load the next one

Check with the operator before you press any of these, they may have their hands in a jig.  Don't close the
browser while a test is running, this stops the test.
