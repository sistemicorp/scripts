Your First Test
###############

Write a small board test, run it in the terminal, then run it in Prism and see the result in Lente.  The
board is a pretend one, no test hardware is needed.

Do :doc:`Try It <try_it>` first.  This page uses its Lente, its Prism, and its copy of the `scripts` repo in
`~/git/scripts`.  On a computer that runs Prism and Lente for production use a clone of its own, see
:ref:`Develop Scripts on This Computer <one-computer-development>`.

A test has two files,

* the **script**, ``.scr`` - which tests run, and their limits.  A technician can read and change it
* the **program**, ``.py`` - how each test is done, in Python


1. Set Up Python
****************

Once on your computer, install the Python that Prism uses, and its packages,

::

    sudo apt install build-essential libasound2-dev python3.12-dev python3.12-venv
    cd ~/git/scripts
    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

In a new terminal, run the ``cd`` and ``source`` lines again.


2. Copy the Example
*******************

Your products get their own folder, here `mycompany`, with a folder for each product, here `P001`,

::

    mkdir public/prism/scripts/mycompany
    cp -r public/prism/scripts/example/first_test public/prism/scripts/mycompany/P001

Open `public/prism/scripts/mycompany/P001/P001_BLT_00.scr` in an editor.  Change the `module` line to the new
folder,

::

    "module": "public.prism.scripts.mycompany.P001.P001_BLT",

`BLT` stands for Board Level Test, and `00` is the version of the script.  See
:ref:`Naming Proposal <_prodplan:Naming Proposal>` for the reasons behind these names.


3. Read the Script
******************

.. literalinclude:: ../../public/prism/scripts/example/first_test/P001_BLT_00.scr
   :language: javascript

* `info` says what is tested.  It is saved with every result, so you can search for it
* `drivers` lists the test equipment.  The `fake` driver stands in for real equipment
* `items` are the tests, in the order they run.  Each `id` is a method in the program
* `min` and `max` are the limits, here in millivolts
* `fail` is the reason shown in the Test Portal and saved in the result when the test fails: a code, and a
  hint for the repair


4. Read the Program
*******************

.. literalinclude:: ../../public/prism/scripts/example/first_test/P001_BLT.py
   :language: python

`BLT100_voltage` runs twice, once for each line in the script.  Each time it,

#. starts with ``self.item_start()``, which gives it the line of the script as ``ctx.item``
#. gets a reading.  This one is pretend, a real test asks a driver
#. saves it with ``ctx.record.measurement()``, which compares it with the limits
#. shows it in the Test Portal log with ``self.log_bullet()``
#. ends with ``self.item_end(result)``


5. Run It
*********

`prism_dev.py` runs a script in the terminal, without Prism.  First check the files for mistakes, then run,

::

    python prism_dev.py --lint --script public/prism/scripts/mycompany/P001/P001_BLT_00.scr
    python prism_dev.py --script public/prism/scripts/mycompany/P001/P001_BLT_00.scr

The first ends with `Script lint: 0 errors, 0 warnings`.  The second prints a lot, look for these,

::

    BULLET: V3V3: 3200 <= 3310 <= 3400 milliVolts :: PASS
    BULLET: V1V8: 1725 <= 1795 <= 1875 milliVolts :: PASS
    Result: PASS, Created: result_bd067b1f-....json

The `result_....json` file is what Prism sends to Lente.  Here it is only for you to look at, delete it
when you are done.


6. Add a Test
*************

Add a test of the supply current.  It has only a high limit.

In the script, after the `V1V8` lines,

::

        {"id": "BLT200_current",  "enable": true, "max": 120,
                                  "fail": [{"fid": "BLT200-1", "msg": "Current high: look for a short"}]},

In the program, before `BLT990_TEARDOWN`,

.. code-block:: python

    def BLT200_current(self):
        """ Measure the supply current, there is only a high limit

            {"id": "BLT200_current", "enable": true, "max": 120,
                "fail": [{"fid": "BLT200-1", "msg": "Current high: look for a short"}]},
        """
        ctx = self.item_start()  # always first line of test

        value = 85  # pretend reading
        _, result, bullet = ctx.record.measurement("supply", value, ResultAPI.UNIT_MILLIAMPS,
                                                   max=ctx.item.max, fail=ctx.item.fail[0])
        self.log_bullet(bullet)
        self.item_end(result)  # always last line of test

Run both commands of step 5 again.  There is a new line,

::

    BULLET: supply: 85 <= 120 milliAmps :: PASS


7. Make It Fail
***************

A test that has never failed is not proven.  Give the board a fault, change the pretend 3.3 V reading in the
program,

.. code-block:: python

    PRETEND_MV = {"V3V3": 3600, "V1V8": 1795}

Run it again,

::

    BULLET: V3V3: 3200 <= 3600 <= 3400 milliVolts :: FAIL
    Result: FAIL, Created: result_b1acf826-....json

The other tests did not run, because the script has ``"fail_fast": true``.  The teardown always runs.

Leave the fault in, to see it in Prism.


8. Run It in Prism
******************

Prism gets its scripts from Lente.  Lente sends them when the version of the scripts changes, and a git hook
changes the version at every commit.  Install the hook once, then commit your files,

::

    cp hooks/pre-commit .git/hooks/
    git add public/prism/scripts/mycompany
    git commit -m "P001 board test"

The commit stays on your computer.  With commits of your own the `git pull` button does not get Sistemi's changes
any more.  To go on with your own repo, push them to it first, then
:ref:`let Lente use it <change-scripts-repo>`.

Lente and Prism must be running, and nobody logged in to Prism, or the scripts are not sent.  In about a
minute Prism has them, and restarts.  Then,

#. log in to Prism, https://127.0.0.1:6590
#. in `Test Configuration`, select the group `mycompany` and your script
#. press `Validate`, `Start Testing`, then `START ALL`

.. image:: static/Screenshot_first_fail.png
   :alt: The Test Portal with the failed 3.3 V test

The Test Portal shows your message, `BLT100-1 V3V3 out of range: check U1`.  It is for the supervisor and for
repair.  In production the operator looks at the PASS/FAIL lights on the jig, see
:ref:`Operator Indicators <_jigs:Operator Indicators>`.


9. See It in Lente
******************

Log in to Lente, https://127.0.0.1:6595

* `Result Search` lists your run.  Select it to see each measurement with its limits.  The full name of the
  reading is `mycompany.P001.P001_BLT.BLT100_voltage.V3V3`
* `Result Analytics`, `Failure Pareto` ranks `BLT100_voltage` with the other failing test items

Now repair the board: set the reading back to ``3310``, commit, wait for Prism to restart, and test again.  It
passes, and Lente shows both runs.


If Something Is Wrong
*********************

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - You see
     - Do this
   * - `No module named ...`
     - Run ``source .venv/bin/activate`` in this terminal
   * - The linter shows an `ERROR`
     - It names the file and line, see :ref:`Script Lint <_development:Script Lint>`
   * - `no release tag found` at the commit
     - Your copy of the repo has no tags.  Get them with ``git fetch --tags``, or in your own repo,
       :ref:`make one <_development:Create a Tag>`
   * - Git asks who you are at the commit
     - Set your name and email with the two ``git config`` commands it shows
   * - The group `mycompany` is not in Prism
     - Log out of Prism, and wait a minute.  Check that Lente is running, and that `public/VERSION` changed with
       your commit


Next
****

* **Use real equipment.**  Put its driver in the script's `drivers`, and ask the driver for the reading in
  place of ``PRETEND_MV``, see :doc:`Drivers <prism_drivers>` and the example in
  :ref:`Script Design <prism_scripts:Script Design>`
* **Save the serial number** of each unit, so Lente can count units and find their results, see
  :doc:`Traceability <_traceability>`
* **Ask the operator** for a button press or a text, see the test items in
  :ref:`Everything Example <prism_programs:Everything Example>`
* **Let the user pick the lot** and other values when loading the script, see :ref:`subs <prism_scripts:subs>`
* **Make your own repo** for your tests before you write more of them, see :doc:`Development <_development>`
* **Decide what to test**, see :doc:`Production Planning <_prodplan>` and :doc:`PCBA Test Coverage <_coverage>`
* **Get help writing tests** from the :doc:`Prism Assistant <_assistant>`
