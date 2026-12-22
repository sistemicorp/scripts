Operator Guide
##############

This page is for the person who tests units at a Prism station.  It covers one shift: log in, scan the
traveller, test units, sort the failures and log out.

Your line lead gives you,

* an account: an email and a password
* a traveller: a printed page with a large bar code
* the rule for failed units: which bin they go in


1. Log In
*********

#. Open Prism in the browser and press `Login`
#. Enter your email and password

One person at a time can be logged in to a station.  If someone else is still logged in, Prism offers
`Log them out and continue`.  This stops any test they are running, so check with them first.

Prism logs you out after 10 minutes without activity.  Time spent running a test does not count.


2. Scan the Traveller
*********************

.. image:: static/Screenshot_operator_scan.png
   :alt: The Scan Traveller box

#. Check that the product and lot printed on the traveller match the units you are about to test
#. Scan the large bar code

You don't need to click anything first.  The Test Portal opens in a new browser tab when the test is loaded.


3. Test a Unit
**************

#. Put the unit in the test jig
#. Press `START ALL`.  When the station has more than one jig, each has its own numbered box on the
   screen, and pressing the number starts only that jig
#. Do what the screen asks.  Some tests ask you to press a button or type something

   .. image:: static/Screenshot_operator_prompt.png
      :alt: A test waiting for the operator to press a button

#. Wait for the result

   * **PASS** - put the unit with the good units
   * **FAIL** - put the unit in the failure bin, see the next step
   * **INTERNAL_FAIL** - the test itself had a problem, see `If Something Is Wrong`_

#. Take the unit out, put in the next one and press start again

Answer questions when they appear.  A test can fail because nobody answered in time.

The name of the browser tab also shows the state, for example `RUNNING` or `Waiting for operator`.

Don't press `Abort All` to skip a unit or to save time.  An aborted test is saved as a failure.


4. When a Unit Fails
********************

.. image:: static/Screenshot_operator_fail.png
   :alt: A failed test, the reason is at the end of the log

#. Read the end of the log, below `FAIL Duration`.  It shows a code and a short message, here
   `TST020-2 Component banana R1`, or the name of the test item that failed
#. Put the unit in the bin for that failure.  If your line uses one bin for all failures, put it there
#. Go on with the next unit

**Don't try to find the fault or repair the unit at the station.**  Repair is a separate job, done at
another time.  The station's results are used to measure the test time and the yield, and they are
only right when the station does nothing but test.

Tell your line lead when several units in a row fail the same way.  The cause may be the jig or a cable, and
not the units.

Prism saves every result by itself, you don't need to write it down.


5. Finish
*********

#. Wait for running tests to end
#. Press `Exit Script Runner`, then close that browser tab
#. Scan the next traveller, or log out

Don't close the browser while a test is running, this stops the test.


If Something Is Wrong
*********************

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Do this
   * - `Error decoding traveller`
     - Scan again.  If it repeats, the print may be damaged, or the traveller was made for another
       site.  Ask for a new one
   * - `Error loading script`
     - Tell your line lead.  The reason is in the System Log on the left
   * - The traveller is for another jig
     - Prism shows the name of the jig it needs.  Take the traveller to the station with that jig
   * - `The most scripts allowed are loaded`
     - Go to the open Test Portal and press `Exit Script Runner`, then scan again
   * - `Health Check Critical -- Testing Disabled`
     - Stop, and tell your line lead
   * - `INTERNAL_FAIL`, or `INTERNAL_ERROR` in the log
     - The test had a problem, the unit may be good.  Don't put it in a failure bin.  Keep it apart and
       tell your line lead
   * - Lente is not connected
     - Keep testing.  Results are kept on the station and sent later
   * - You need to stop a test now
     - Press `Abort All`.  Keep that unit apart and tell your line lead, it was not fully tested


Rules for This Line
*******************

Line lead: print this page and fill in the table, see :ref:`line_lead_guide:3. Decide the Failure Bins`.

.. list-table::
   :header-rows: 1
   :widths: 15 55 30

   * - Bin
     - Code or test item at the end of the log
     - Where it is
   * - 1
     - \
     - \
   * - 2
     - \
     - \
   * - The rest
     - All other failures
     - \

* Units kept apart (`INTERNAL_FAIL` or aborted) go to: ____________________
* Call the line lead after ______ failures in a row
* Line lead: ____________________
