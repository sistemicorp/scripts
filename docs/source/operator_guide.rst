Operator Guide
##############

This page is for the person who tests units with a test jig.  It covers one shift: set up the station, test
units, sort the failures and finish.

**While you test, look at the jig, not at the computer.**  The PASS/FAIL lights or the display on the jig
tell you what to do with each unit.  The computer screen shows details for your line lead, you don't need to
read it.

Your line lead gives you,

* an account: a login name and a password
* a traveller: a printed page with a large bar code
* what the lights or the display on your jig mean, see `Rules for This Line`_
* the rule for failed units: where they go

Your line lead may do steps 1, 2 and 5 for you.


1. Log In
*********

#. Open Prism in the browser and press `Login`
#. Enter your login name and password

One person at a time can be logged in to a station.  If someone else is still logged in, Prism offers
`Log them out and continue`.  This stops any test they are running, so check with them first.

Prism logs you out after 10 minutes without activity.  Time spent running a test does not count.


2. Scan the Traveller
*********************

.. image:: static/Screenshot_operator_scan.png
   :alt: The Scan Traveller box

#. Check that the product and lot printed on the traveller match the units you are about to test
#. Scan the large bar code

You don't need to click anything first.  A new page, the Test Portal, opens when the test is loaded.  Leave it
open, and go to the jig.


3. Test a Unit
**************

#. Put the unit in the test jig
#. Close the jig, the test starts by itself.  If it doesn't, open the jig and close it again
#. Wait for the result on the jig.  These are the usual lights, yours may be different,

   * **Yellow** - testing, don't open the jig
   * **Green**, PASS - put the unit with the good units
   * **Red**, FAIL - put the unit with the failures, see the next step
   * **All lights stay off** - the test had a problem.  Keep the unit apart and tell your line lead

#. Take the unit out, and put in the next one

Each jig works on its own.  When the station has more than one, you can load one while another is testing.

Some lines also use the computer during a test.  Your line lead tells you if yours does,

* the jig has no switch to start the test: press the number of the jig on the screen
* the test asks you something: answer on the screen when it appears.  The test can fail when nobody
  answers in time


4. When a Unit Fails
********************

#. Put the unit in the failure bin.  If your line has more than one, the table in `Rules for This Line`_
   says which one
#. Go on with the next unit

**Don't try to find the fault or repair the unit at the station, and don't test it again and again.**  Repair
is a separate job, done at another time.  The station's results are used to measure the test time and the
yield, and they are only right when the station does nothing but test.

Tell your line lead when several units in a row fail.  The cause may be the jig or a cable, and not the
units.  Your line lead can see the reason for each failure.

Prism saves every result by itself, you don't need to write it down.


5. Finish
*********

#. Wait for running tests to end
#. On the computer, press `Exit Script Runner`, then close that browser tab
#. Scan the next traveller, or log out

Don't close the browser while a test is running, this stops the test.


If Something Is Wrong
*********************

At the jig,

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Do this
   * - The test does not start
     - Open the jig, check that the unit sits flat, and close it again.  If it still does not start, tell your
       line lead
   * - All the lights stay off after a test, or the test never ends
     - Keep the unit apart and tell your line lead, the unit may be good
   * - Several units in a row fail
     - Stop, and tell your line lead
   * - You need to stop a test now
     - On the computer, press `Abort All`.  It stops all the jigs.  Keep those units apart and tell your line
       lead, they were not fully tested

On the computer, when you log in or scan a traveller,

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


Rules for This Line
*******************

Line lead: print this page and fill in the tables, see :ref:`line_lead_guide:3. Decide the Failure Bins`.

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - The jig shows
     - Put the unit
   * - PASS: ______________
     - \
   * - FAIL: ______________
     - \
   * - Anything else
     - \

Only when the jig has a display that shows the failure, and the line has more than one failure bin,

.. list-table::
   :header-rows: 1
   :widths: 15 55 30

   * - Bin
     - The display shows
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

* The test starts: when the jig closes / by pressing ____________________
* Units kept apart (lights stay off, or aborted) go to: ____________________
* Call the line lead after ______ failures in a row
* Line lead: ____________________
