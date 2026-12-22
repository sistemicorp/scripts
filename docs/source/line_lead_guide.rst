Line Lead Guide
###############

This page is for the person who runs a production line with Prism stations.  It covers the operator
accounts, the travellers, what to do with failed units, and watching the yield in Lente.

The stations and Lente must already be installed, see the :doc:`Installation Guide <install_guide>`.
Give each operator the :doc:`Operator Guide <operator_guide>`.


1. Operator Accounts
********************

Make the accounts in Lente, and send them to the stations,

#. In `Admin`, `Account Management`, press `New Account`
#. Set `Active`, `OPERATOR` and `SERVERSYNC`.  The password needs at least 12 characters
#. In `Station Manager`, select the stations and press `Sync Users`.  Nobody can be logged in on the
   station, and no script can be loaded

This needs the `ADMIN` role.  When an operator leaves, turn `Active` off and sync again.  Give each
operator their own account, don't share one.  See :doc:`Lente Accounts <lente_accounts>` for the other roles.


2. Travellers
*************

A traveller is a printed page with a bar code that tells Prism which test to run, and with which
settings, for example the lot.

#. In Lente, open `Create Traveller`
#. Pick the `Group` and the `Script`, and fill in the fields the script asks for
#. Press `Create Traveller`, and print the PDF
#. Send the page to the station with the units

Make a new traveller for each lot, so results can be counted by lot.  This works when the script has the
lot as a field.  The script can also put your own instructions and sign-off lines on the page, see
:doc:`Travellers <prism_travellers>`.


3. Decide the Failure Bins
**************************

Decide what happens to failed units before production starts, and write it on the last part of the
:ref:`Operator Guide <operator_guide:Rules for This Line>`.  This is your decision, Prism does not
enforce it.  The usual choices are,

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Bins
     - When it fits
   * - One bin for all failures
     - Few failures, or a new product where the common failures are not known yet
   * - One bin for each failing test item
     - Units in a bin likely have the same defect, so they can be repaired faster
   * - A bin for each common failure, and one for the rest
     - Most products.  The design often has one or two test items that fail most, and the
       other failures are random

For example, when two test items cause most of the failures, use three bins: the first test item, the
second test item, and the rest.

To find the common failures, open `Result Analytics` in Lente, select the product, and open the
`Failure Pareto` tab.  It ranks the failing test items.  Start with one bin, look again after the first
lots, and change the bins when the ranking changes.

.. image:: static/Screenshot_lente_pareto.png
   :alt: The Failure Pareto in Lente

The operator chooses the bin from the end of the log on the screen.  It shows the failure code and message
from the test script, or the name of the test item when the script has none.  Ask your test
developer to add codes that match your bins, see :ref:`prism_programs:Binning Failures`.  The Pareto counts
test items, not codes.


4. Keep Repair Off the Line
***************************

Don't debug or repair failed units at the station during a production run.

* The test time in Lente comes from the results of the station.  It is only useful when the station does
  nothing but test
* Every run is saved as a result.  Trying a failed unit again and again lowers the yield, and puts the same
  defect in the Pareto many times
* The line waits while someone looks for a fault

Repair the bins later, as a separate process.  To see what failed on a unit, find its
result in `Result Search`, by serial number when the script saves one.  The result has every
measurement with its limits, and the log the operator saw.

After the repair, test the unit again from the start.  Lente then has two results for it, and the count selector
in the next step sets how they are counted.


5. Watch the Line
*****************

`Home` in Lente shows the throughput and yield, and a table of the stations with their health and
the time of the last ping.

`Result Analytics` has the details.  Set the filters first, for example `Product` and `Lot`,

* `Throughput & Yield` - how many units passed and failed, by shift, day or lot
* `Failure Pareto` - which test items fail most
* `Test Runtime` - which test items take the most time.  Set `Script Result` to `Passed`, since a test
  that fails can end early

The selector on `Throughput & Yield` sets what is counted,

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Count
     - Use it for
   * - `Unique units, first result`
     - First pass yield: how well the units are built
   * - `Unique units, last result`
     - Final yield, a repaired unit that passed counts as a pass
   * - `All results`
     - How much testing was done, a unit tested twice counts twice

The unique counts need the script to save the serial number, see :ref:`_database:record`.

An aborted test is a failure in these numbers, and so is a test that ended with an `INTERNAL_ERROR`.

To show the results on a screen on the production floor, make an account with the `DASHBOARD` role.  It can only
look at results, and is not logged out when idle.


What to Look For
****************

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - You see
     - Likely cause
   * - One test item suddenly fails on many units, on one station
     - The jig or a cable.  Test a unit that is known to be good
   * - The same test item fails on all stations
     - The units: a part, a lot of parts, or an assembly step.  Or a new version of the test script
   * - `INTERNAL_ERROR` results
     - The test equipment or the test script, not the units.  Tell the test developer
   * - A station is missing from the table on `Home`
     - It is off, or has no network.  Prism keeps testing without Lente and sends the results later
