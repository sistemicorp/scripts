Headless Mode
#############

Headless mode runs a finished script in the Prism Docker image from the command line, with no web
page or login.  Use it when a GUI is not needed or wanted, for example,

* in CI, to test each firmware build on real hardware
* when other software starts the tests, such as a line controller or an MES
* for a long unattended test, such as a burn in

If Prism runs on the computer, use its REST API instead, see :ref:`prism_drivers:rest`.  A client can load a
script and run it, and nobody has to log in.  `public/prism/drivers/rest/README_github_prism_ci.md` has an
example for GitHub Actions.

Use the Prism GUI when an operator runs the tests, or answers prompts.
Use `prism_dev.py` to develop a script, see :ref:`_development:Command Line Development`.

Run a Script
************

From the folder that has your `public` folder,

::

    docker run --rm \
        --hostname=$(hostname) \
        -v $(pwd)/public:/app/public \
        sistemicorp/prismng \
        python prism_run.pyc \
        --script public/prism/scripts/example/headless_v0/headless_0.scr \
        --sub Serial=SN0001

* ``--script`` is the path inside `public`, starting with ``public/``
* ``--sub Key=Value`` sets a script sub, repeat it for each sub
* ``--operator <name>`` is the operator in the result record, `headless` if not given
* ``--hostname`` keeps the computer's name in the results, otherwise it is a random container id

The script runs the same way as in the GUI: the same drivers, timeouts, `fail_fast` and teardown.
Every channel runs once, and closing a jig does not start a test.

The channel logs and the result file names are printed.  Each result is stored in
`public/result/prism/stage`, and is not sent to Lente until you `Upload the Results`_.

Do not run headless mode while another Prism is running on the same computer, they would share the
hardware and the result files.


Subs
====

The rules are the same as on the Test Configuration page, see :ref:`prism_scripts:subs`,

* a `select` sub must be given, with one of its `choices`
* a `textinput` sub that is not given uses its `default`, if it has one
* a value must match the sub's `regex`, and be a number if its `type` is `num`

A missing, invalid or unknown sub is an error, and the script does not run.


Operator Prompts
================

Nobody is there to answer ``self.input_button()`` or ``self.input_textbox()``.
A test item that calls one ends at once as `INTERNAL_ERROR`, the teardown item runs, and the result
is a fail.

Pass the values the test needs, such as a serial number, with ``--sub``.


Item Timeout
============

Each test item has 10 seconds to finish.  Set ``"timeout"`` on the items that run longer, see
:ref:`prism_scripts:tests`,

::

    {"id": "TST100_burn_in", "enable": true, "timeout": 3600 },

Prism cannot interrupt an external command.  Give the command its own timeout, shorter than the
item's.


Stopping a Run
==============

Ctrl-C or ``docker stop`` aborts the test.  The teardown item has 5 seconds to run, and the result
is a fail.  ``docker stop`` only waits 10 seconds by default, use ``docker stop -t 20``.


.. _headless-enrol:

Enrol the Station
*****************

Lente only accepts results from a station that is enrolled.  Set up the station with the Prism GUI
first, on the same computer and with the same `public` folder,

#. Enrol and start Prism, see :ref:`Station Enrolment <station-enrolment>`.
#. Log in as `ADMIN` and check that `Admin`, `Lente` shows `Enrolled`.
#. Stop Prism with ``./prism.sh stop``, then use headless mode.

* The station is enrolled by its name.  Always use the same ``--hostname`` as the Prism GUI, without
  it every container has another name and is not enrolled.
* The credential is kept in `public/.env`.  In CI, a job that starts from a clean checkout must put
  this file back, store it like any other secret of your CI and don't commit it.
* If Lente refuses the station, start the Prism GUI and enrol it again.
* Headless mode uses the settings that the Prism GUI saved from Lente, in `public/station_settings.json`.  It does not
  get new ones itself, start the Prism GUI once for that.  See :doc:`Prism Settings <prism_settings>`.


Upload the Results
******************

Send all the stored results to Lente, without running a script,

::

    docker run --rm \
        --hostname=$(hostname) \
        -e LENTEIP=192.168.0.10 \
        -v $(pwd)/public:/app/public \
        sistemicorp/prismng \
        python prism_run.pyc --upload

It prints how many results were sent and how many are left.  Results that are left stay stored,
run the command again to retry.

If the station is not enrolled, or Lente refuses it, the upload says so and the results stay stored,
see `Enrol the Station`_.


Exit Codes
**********

.. list-table::
   :header-rows: 1
   :widths: 10 45 45

   * - Code
     - ``--script``
     - ``--upload``
   * - 0
     - All channels passed
     - Everything uploaded
   * - 1
     - A channel failed
     - 1 to 250 is the number of files left, 250 also means more
   * - 2
     - Could not run: bad script, sub or driver, or the result could not be stored
     - (2 files left)
   * - 254
     - Wrong command line arguments
     - Wrong command line arguments
   * - 255
     -
     - Lente could not be reached, or the station is not enrolled

Docker uses 125, 126 and 127 when it can't start the container.  Check your CI's log for
``sent <n>, left <n>`` if an upload exits with one of these.


Use in CI
*********

For example, a CI job on the computer with the hardware,

::

    PRISM="docker run --rm --hostname=$(hostname) -v $(pwd)/public:/app/public"

    $PRISM --device=/dev/ttyACM0 sistemicorp/prismng \
        python prism_run.pyc --script public/prism/scripts/P1/P1_CI.scr --sub Build=1234
    RESULT=$?

    $PRISM -e LENTEIP=192.168.0.10 sistemicorp/prismng python prism_run.pyc --upload \
        || echo "results not uploaded, will retry on the next run"

    exit $RESULT

Upload after a failed test too, so Lente has every result.  A Lente that is down does not fail the
test.

The container needs a `public` folder with the scripts package, `settings.json` and, if you have
one, the license.  A checkout of your scripts repo has the scripts, and the license if you
:ref:`committed it <commit-license>`.  `settings.json` is not in git, and `actions/checkout` of GitHub deletes it if it
is in the checkout from an earlier job.  So copy it into `public` in each job, from a folder on the computer or from a
secret of your CI service.  For `settings.json` use the
:ref:`starter file <settings_json:Starter Files>` for a Prism, with the `site_key` of your Lente.  The other settings
have good defaults for CI.  To change one, add it to that file.

A new Prism station without scripts must be enrolled, and started once in the normal way to get them from
Lente.


Devices
*******

`prism.sh` gives Prism all the devices of the computer.  In CI, give the container only the devices
the script uses,

::

    --device=/dev/ttyACM0               # a serial port
    --device=/dev/bus/usb/001/004       # one USB device, see lsusb
    --device=/dev/snd --group-add audio # sound

The number of a USB device changes when it is plugged in again.  Some drivers also find their
hardware through `udev`, or the hardware restarts and gets a new device during the test, such as
when programming a Teensy4.  If a driver does not find its hardware this way, use the options that
`prism.sh` uses: ``--privileged -v /dev:/dev``.


Add Your Own Tools
******************

To add a Python package, see :ref:`Python Packages <python-packages>`.

If your test runs a command that is not in the Prism image, build an image on top of it,

::

    FROM sistemicorp/prismng
    RUN apt-get update \
        && apt-get install -y --no-install-recommends openocd \
        && rm -rf /var/lib/apt/lists/*

and use your image name in the ``docker run`` commands,

::

    docker build -t my-prism .

Use a version tag in ``FROM`` to hold the version of Prism, see
:ref:`Docker Images <_deployment:Prism/Lente Docker Images>`.  Rebuild your image when you update
Prism.


Example
*******

`public/prism/scripts/example/headless_v0` runs an external command, reads its output and records
measurements.  The command, `dut_tool.py`, stands in for a vendor's tool.  It uses the `fake`
driver, so no hardware is needed.

It also runs in the GUI, where `Serial` is entered on the Test Configuration page.
