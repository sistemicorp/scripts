Development
###########

This page describes how to set up your own development: a repo for your scripts, the Python environment,
and the tools.  To write a first test before that, see :doc:`Your First Test <first_test>`.

An AI assistant can help you write, lint and review tests, see :doc:`Prism Assistant <_assistant>` for how
to install and run it.

Your Own Git Repo
*****************

You will want to begin with setting up your own Git repo.  If you are unfamiliar with Git,
then you should read up on it, and/or do some tutorials.  It is beyond the scope
of this documentation to teach Git.

There are some 3rd party Git GUI tools that you could use to help, especially if you don't like
the command line interface of Git.  Consider these,

    https://www.gitkraken.com/git-client (not free, works everywhere)

    https://www.sourcetreeapp.com (free, Windows/Mac only)

    https://git-scm.com/download/gui/linux  (list of others)

Command Line (Mirroring)
========================

Use this method to create a private copy of a public repository that includes all branches and tags.
(There are other approaches if you are familiar with git.)

1. Create a bare clone of the public repository
-----------------------------------------------

This pulls down the underlying git data without creating a working directory.

.. code-block:: bash

   git clone --bare https://github.com/sistemicorp/scripts

2. Create a new private repository on GitHub
--------------------------------------------

Go to GitHub and `create a new repository <https://github.com>`_.

.. important::
   * Do **not** initialize it with a README, .gitignore, or License.
   * Set the visibility to **Private**.

3. Mirror-push to your new private repository
---------------------------------------------

Move into the bare clone directory and push everything to your new private URL.

.. code-block:: bash

   cd scripts.git
   git push --mirror https://github.com/yourname/private-repo.git

4. Clean up and clone locally
-----------------------------

Remove the temporary bare clone folder and clone your new private repo to begin working.

.. code-block:: bash

   cd ..
   rm -rf scripts.git
   git clone --filter=blob:none https://github.com/yourname/private-repo.git

.. _partial-clone:

**Clone Your Repo.**  ``--filter=blob:none`` makes a partial clone, which is a much smaller download.  It has all
the commits, so `git pull` and :ref:`updates from Sistemi <fork-updates>` work as usual.  Git downloads the contents of
old files when it needs them, for example for ``git blame`` or to check out an old version, and then needs a
connection to GitHub.

* Leave ``--filter=blob:none`` out if the computer must work with old versions offline, and for the bare clone in step 1.
* Do not use ``--depth``.  Without the history git can't merge the updates from Sistemi.

.. _commit-license:

5. Add your license
-------------------

Save the license file from Sistemi as `public/sistemi.lic` in your private repo, and commit it.  `.gitignore` has this
file, because Sistemi's repo is public, so the first time it needs ``-f``,

.. code-block:: bash

   git add -f public/sistemi.lic
   git commit -m "Add the license"
   git push

Lente gets the license with its next git pull, start Lente again to use it.  Lente sends it to the stations.  For a
new license replace the file and commit it, without ``-f``.


.. _fork-updates:

Getting Updates From Sistemi
============================

Sistemi updates the public `scripts` repo with documentation, drivers, examples, `prism_dev.py`
and the helper scripts.  To get these updates, add the public repo as a second remote of your
private repo, and merge it into your branch,

.. code-block:: bash

   cd ~/git/private-repo
   git remote add --no-tags scripts https://github.com/sistemicorp/scripts.git   # once
   git checkout master      # your main branch
   git pull
   git fetch scripts
   git checkout -b scripts-sync
   git merge scripts/master

* If you last did this before 2027-01-01, see :ref:`Link the New History <rewritten-history>` first.
* Start from an up to date main branch, as above.  A sync branch made from an old one repeats merges that
  were already done, and misses the newer work in your fork.
* Merge on a branch, and check it before you merge the branch into your main branch,

  #. run the tests of the repo, see `Run the Tests`_.  A merge without conflicts can still be
     broken, for example in a Sistemi driver that you changed, and lint does not find that
  #. lint your scripts with ``prism_dev.py --lint``, and run them with ``prism_dev.py`` on the jig

* Keep Sistemi's drivers and examples, even those you don't use.  The tests of the repo import them, and
  one missing driver stops the whole test run.  They also come back as `modify/delete` conflicts when
  Sistemi changes them.  If you did delete some, keep the deletion with ``git rm <file>``, see
  `Run the Tests`_ for the tests.
* Keep all of `docs`, or delete the whole folder with ``git rm -r docs`` and read the documentation
  online.  With only some pages deleted, each update has conflicts and the documentation can't be built.
  The :doc:`Prism Assistant <_assistant>` reads `docs`, so keep it if you use the assistant.
* If you changed a Sistemi driver, merge carefully, or copy the driver into a folder of your own
  so later updates don't conflict.
* Don't commit `public/settings.json`, it has the secrets of one computer.  `.gitignore` leaves it out.  If your
  fork has the file, take it out with ``git rm --cached public/settings.json``.
* An update to a new Prism/Lente major or minor version (for example `0.11` to `0.12`) can need
  changes to your deployment, read the :doc:`Migration Guide <_version_history>` first.
* Your scripts version comes from your own tags, see `Create a Tag` below.  ``--no-tags``
  keeps Sistemi's tags out of your repo, so they don't change your version.  If you added the
  remote without it, turn tags off, and list the tags that came from Sistemi,

  .. code-block:: bash

     git config remote.scripts.tagopt --no-tags
     git ls-remote --tags --refs scripts

  Delete each of these from your repo, unless you made a tag with the same name yourself, and then
  make your own, see `Create a Tag`_.


.. _rewritten-history:

Once: Link the New History
--------------------------

On 2027-01-01 Sistemi removed old binary files from the history of the public `scripts` repo, which made it about
ten times smaller.  All commits have a new ID since then, and the tags before `0.11` are gone.  If your repo was made,
or last merged from Sistemi, before that date, link the new history with your next update.  Without this step the
merge has many conflicts.  Do it once per repo, later updates are merged as usual.

In your repo, with your main branch up to date, and in the same terminal for all steps,

.. code-block:: bash

   git fetch scripts
   git checkout -b scripts-sync

   # NEW is the commit of Sistemi that you merged last, in the new history.  OLD is the same commit in yours
   key='%at %ct %ae %s'
   read NEW OLD <<< "$(awk 'NR==FNR {id=$1; sub(/^[^ ]+ /, ""); mine[$0]=id; next}
       {id=$1; sub(/^[^ ]+ /, ""); if ($0 in mine) {print id, mine[$0]; exit}}' \
       <(git log --format="%H $key" HEAD) <(git log --topo-order --format="%H $key" scripts/master))"
   git log --no-walk --format='%h %cs %s' $NEW $OLD

The last command must show two lines with the same date and text, and different IDs.  With one line your repo already
has the new history, merge as usual.  If it is something else, stop and ask Sistemi.  Then merge,

.. code-block:: bash

   git replace --graft $NEW $OLD
   git merge scripts/master
   # if there are conflicts, solve them and commit, before the next command
   git replace -d $NEW

Your own history does not change, and your repo does not become smaller.

A clone of Sistemi's repo itself, without commits of your own, is changed with these commands.  Files that you changed
are kept, or it stops,

.. code-block:: bash

   git fetch --prune --tags --force origin
   git reset --keep origin/master


Run the Tests
=============

The `tests` folder has the tests of the drivers, the examples and the tools.  They need no hardware.  In the
Python environment of `Installing Python`_,

.. code-block:: bash

   pip install pytest
   pip install -r assistant/requirements.txt    # without it the Prism Assistant tests are skipped
   python -m pytest tests

Run them before and after a merge, all of them should pass.

If you deleted a driver or example, the tests that import it stop the run with `ERROR` before any test
starts.  Get it back from Sistemi, for example,

.. code-block:: bash

   git checkout scripts/master -- public/prism/drivers/nrfprog

or leave out the test files that are named in the errors, with ``--ignore=tests/<file>`` for each.  This also
leaves out their tests of the other drivers.  An example script that uses a deleted driver fails too, delete the
example with it.


Install Git Hooks
=================

The `hooks` folder of the `scripts` repo has a git hook.  Copy it to the `.git/hooks` folder of your
repository.  Each developer does this in every new clone that they commit from, git does not copy hooks.
For example,

::

    cd ~/git/scripts
    cp hooks/pre-commit .git/hooks/

This githook will update `public/VERSION` file that Prism uses to display the version of the scripts.
A change to `public/VERSION` is also what makes Lente rebuild the scripts package for stations.
By using this githook, or some other mechanism, the script version is tracked by Prism.  The version
number is derived from a tag.

Lente also stores the version in each result.  Without the hook the version stays the same when the scripts
change: the stations don't get the new scripts, and a result does not show which scripts made it.  The hook does
not run for commits made on GitHub, see :ref:`Change the Repo or the Branch <change-scripts-repo>`.


Create a Tag
============

The Sistemi system reports the version of things to help keep you organized, including the version of your scripts.

On whatever branch you decide to "release" your scripts, for example, the "main" branch, create a
tag on that branch.  The tag **MUST** be of this format,

::

        V.v

        where:
            V - is major revision, manually increased by YOU, be making a new Tag
            v - is minor revision, manually increased by YOU, be making a new Tag

Example commands to create (and push) a tag,

::

        git checkout master
        git tag 1.0
        git push origin --tags

The version uses the most recent tag (`git describe --tags`).  For example, version `1.0.12` is
the 12th commit after tag `1.0`.  Without a tag the `pre-commit` hook stops the commit and says
so.  `scripts` already has tags (for example
`0.9`), you can remove them from your fork,

::

        git tag --delete 0.9
        git push origin --delete 0.9


Change README.md
================

Change this file to suit your needs.  For example, document your script/program naming strategy.


Installing Python
=================

Prism uses Python version 3.12 inside its Docker container, and therefore that specific version should
be used for development.  Ubuntu 24.04 includes Python 3.12.

Install dependencies from `requirements.txt` into a virtual environment,

::

        sudo apt install build-essential libasound2-dev python3.12-dev python3.12-venv
        cd ~/git/scripts
        python3.12 -m venv .venv
        source .venv/bin/activate
        pip install -r requirements.txt


.. _python-packages:

Python Packages
===============

Scripts run inside the Prism Docker image, so they can only import the packages that are in the image, or
that you add to `public/prism/packages`.  A package that you only install with `pip` on your computer works
with `prism_dev.py`, and then fails in Prism with ``No module named``.


Included Packages
-----------------

These are in the Prism image, besides the Python standard library.  `requirements.txt` of the `scripts` repo
has the same versions.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Use
     - Package (``import`` name, if it is different)
   * - Serial and USB
     - `pyserial` (``serial``), `pyusb` (``usb``), `pyftdi`, `hidapi` (``hid``), `pyudev`, `xmodem`
   * - Test instruments
     - `pyvisa`, `PyVISA-py`
   * - Buses and PLCs
     - `smbus2` (I2C), `spidev` (SPI), `python-can` (``can``), `pymodbus`, `pylogix`
   * - Network and wireless
     - `requests`, `paramiko` (SSH), `paho-mqtt` (``paho.mqtt.client``), `bleak` (Bluetooth LE)
   * - Microcontroller boards
     - `arduino-simple-rpc` (``simple_rpc``), `adafruit-ampy` (``ampy``), `rshell`, `esptool`
   * - Firmware files and data
     - `intelhex`, `pyelftools` (``elftools``), `crcmod`, `crc32c`, `cobs`, `cbor2`,
       `pycryptodome` (``Crypto``), `filehash`
   * - Files and text
     - `PyYAML` (``yaml``), `jstyleson`, `python-rapidjson` (``rapidjson``)
   * - Images, labels and sound
     - `Pillow` (``PIL``), `qrcode`, `brother_ql`, `fpdf2` (``fpdf``), `simpleaudio`
   * - Other
     - `numpy`, `scipy`, `pexpect` (control a command line program), `psutil`

The image has more packages, which Prism itself uses.  Don't use those in scripts, they can change or go away
with any version of Prism.


Add a Package
-------------

Install the package into `public/prism/packages`.  Prism and `prism_dev.py` import from this folder, and Lente
syncs it to the stations with your scripts.

Only the computer where you install the package needs internet access.  The stations get it from their Lente,
also at other locations with a downstream Lente.  Nothing is installed on a station by hand.

For example, to add `bitstring`, in the Python environment of `Installing Python`_,

.. code-block:: bash

   cd ~/git/scripts
   pip install --no-compile --target public/prism/packages -c requirements.txt bitstring

#. Use Python 3.12 on a 64 bit Intel/AMD Linux computer, as in the image.  Packages with compiled code only
   work with the version and the type of computer they were installed for.
#. Keep ``-c requirements.txt``.  It makes `pip` choose versions that work with the packages in the image.
#. Check that Prism can import it, with the image that your stations use.  This needs no test hardware,

   .. code-block:: bash

      docker run --rm -v $(pwd)/public:/app/public -e PYTHONPATH=/app/public/prism/packages \
          sistemicorp/prismng python -c "import bitstring"

#. Commit the folder to your repo, and update the stations as for any change of your scripts, with `git pull`
   and `Sync Script` on Lente.  The sync restarts Prism, which loads the new packages.  If you change the folder
   without a sync, restart Prism yourself.

Good to know,

* To update or remove a package, delete `public/prism/packages` and install all your packages again, in one
  command.  Keep that command in the `README.md` of your repo.
* `pip` also copies packages that are already in the image.  Prism uses the one in the image, so a package here
  can't replace a version in the image.
* A program that your script starts does not have the folder in its path.  Give it the path, for example,

  .. code-block:: python

     env = dict(os.environ, PYTHONPATH=os.path.abspath("public/prism/packages"))
     subprocess.run([sys.executable, "-m", "my_package"], env=env)

* Lente does not sync more than 100 MB by default, see
  :ref:`_security:Script Sync Exclusions`.  Large packages, such as `pandas`, `matplotlib` and
  `opencv-python-headless`, can need a higher limit, `Largest scripts package` in the
  :doc:`Lente Settings <lente_settings>`.
* The packages are sent to every station again with each change of your scripts.  Keep the folder small if a
  location has a slow connection.
* The files are part of the :ref:`Manifest <_security:Manifest Checking>`, like your scripts.


Packages That Need More Than Python
-----------------------------------

Some packages also need a library or program of the operating system, for example `pyzbar` needs `libzbar0`.
These can't be added in `public`.

Email info@sistemi.ca first, to ask for it in the Prism image.  Lente then brings it to all stations, see
:ref:`Update From the Station Manager <image-update>`.

Your own image is for a few computers only.  Lente does not send it to the stations, so you must load it on each
one by hand, and again for every update of Prism.  Build it on a computer with internet access,

::

    FROM sistemicorp/prismng
    RUN apt-get update \
        && apt-get install -y --no-install-recommends libzbar0 \
        && rm -rf /var/lib/apt/lists/*

and take it to a station without internet access as a file,

.. code-block:: bash

   docker build -t my-prism .
   docker save my-prism | gzip > my-prism.tar.gz

   # on the station, in the public folder
   docker load -i my-prism.tar.gz
   ./prism.sh --image=my-prism start

The Python part still goes in `public/prism/packages`.


Command Line Development
************************

Initial development will be done in "headless" mode, whereupon coding is done outside of the GUI used in production.

A command line version of the core engine of the system is at the top of the `scripts` folder, called `prism_dev.py`.
The command line help,

::

        (.venv) $ python prism_dev.py --help
        usage: prism_dev.py [-h] --script SCRIPT [--lint] [--sub KEY=VALUE] [--result-scan]

        prism_dev

        options:
          -h, --help       show this help message and exit
          --script SCRIPT  Path to script file to run
          --lint           Only lint the script and its test code, exit 1 on errors
          --sub KEY=VALUE  Value of a script sub, instead of its default, can be repeated
          --result-scan    Scan result file for correctness

        Usage examples:
            python prism_dev.py --script ./public/prism/scripts/example/prod_v0/prod_0.scr
            python prism_dev.py --script ./public/prism/scripts/example/first_test/P001_BLT_00.scr
            python prism_dev.py --lint --script ./public/prism/scripts/example/prod_v0/prod_1.scr
            python prism_dev.py --script ./public/prism/scripts/example/BOND_v0/bond_update_0.scr \
                --sub BondName=EXAMPLE

        Exit code 0 if the result is PASS (and --result-scan finds no errors), else 1.


Notes about the command line development environment,

* parallel, multi-threaded, multiple test jigs are not supported

  * script is run as a single thread - cannot test parallelism
  * only channel 0 runs, the first device by USB path.  The drivers find every attached device,
    the others are not tested, and a warning is logged.  For example, to update several BONDs
    with `bond_update_0.scr`, run it once per BOND name
  * however your code will run multiple jigs in parallel within the Prism GUI

* Results are NOT sent to the Lente Server, however a local Result file with the results
  will be created for inspection purposes.
* script substitutions are filled in without asking, each sub uses its `default`, or else its first
  `choices` entry, or else a placeholder (`prismdev`, or `0` for a `num` sub).  The values used
  are logged.  To give a value, use `--sub KEY=VALUE` (repeat it for more subs), the value must
  match the sub's `regex`, for example
  `python prism_dev.py --script .../bond_update_0.scr --sub BondName=EXAMPLE`.  Or change the
  defaults while developing, or use the helper script `prism_subs.py`, which needs to be modified
  per script it is used on.

* the script is linted before it runs, see :ref:`_development:Script Lint`
* `prism_dev.py` exits with 0 only when the result is PASS (and `--result-scan` finds no
  duplicate keys), otherwise 1, so it can be used in CI.  `prism_result_scan.py` also exits with
  1 when it finds duplicate keys.
* the module teardown (last item) runs, the result file is written, and each driver's
  `jig_reset` and `close` are called, also when test code raises an exception or the run is
  stopped with Ctrl-C.  A run stopped by an exception is FAIL.
* an item that returns without `item_end()`, or calls `item_end([])`, is recorded as
  INTERNAL_ERROR.  With `fail_fast`, the enabled items that did not run are recorded as INC
  (incomplete), and a SKIP item does not end the run.

After your script is running in the command line mode, you can try it in the Prism GUI.

`prism_dev.py` is for developing scripts.  To run a finished script without the GUI with the real
Prism, and store or upload its results, see :doc:`Headless Mode <prism_headless>`.


Script Lint
===========

The script linter, ``public/prism/script_lint.py``, checks a script and the Python test items it
runs, without running them.  It finds mistakes that would otherwise only show up on the production
floor, such as a test item that returns without calling ``self.item_end()``.

The test modules are read as source code and are not imported, so no driver or hardware code runs.
Only the methods named by the script's items are checked.

The linter runs,

* with ``python prism_dev.py --lint --script <script>``, which only lints and exits with 1 if there
  are errors.  The script may have a ``subs`` section, and its subs are checked too.
  This is a good step to add to your CI.
* before every ``prism_dev.py`` run.  An error stops the run.
* when you `Validate` a script in Prism, after substitutions.  An error rejects the script, and
  warnings are shown in the notices.

``prism_dev.py`` also shows a ``WARN`` when the ``pre-commit`` hook is not installed in your clone, see
`Install Git Hooks`_.  It is not an error, and is not checked in CI (when the environment variable ``CI`` is set)
or in Prism.

Findings are ``ERROR`` or ``WARN``, and each one names where it is.
A script problem names the script section, and a code problem names the file, line and item,

::

        ERROR info.lot: longer than 16 characters
        ERROR tests[0].items[3] TST003: no method TST003 in public.prism.scripts.my_v0.tst00xx
        ERROR public/prism/scripts/my_v0/tst00xx.py:212 TST020_meas_fail: return before item_end()
        WARN public/prism/scripts/my_v0/tst00xx.py:240 TST070_rsrc_lock: time.sleep() cannot be stopped by a timeout, use self.sleep()


Test item checks
----------------

Every path through a test item method is followed, including early returns in ``if``, ``try``,
``with``, ``match`` and loops.

Errors,

* the first statement, after the doc string, must be ``ctx = self.item_start()``
* ``self.item_start()`` must be called only once
* every path must end with ``self.item_end()``, and every ``return`` must come right after it
  (or be ``return self.item_end(...)``).  Raising an exception is allowed; Prism ends the item
  as ``INTERNAL_ERROR``.  So is a failed ``self.expect()``, see
  :ref:`prism_programs:Test Equipment Errors`.
* ``self.item_end()`` must not be called twice on one path.  This usually means a missing
  ``return`` after an early ``self.item_end()``.
* a result passed as a string must be a ``ResultAPI.RECORD_RESULT_*`` value
* ``self.item_end(_next="<id>")`` must name an item that comes later in the script
* ``ctx.item.args.<name>``, ``ctx.item.args["<name>"]``, ``ctx.item.<field>``,
  ``ctx.options.<name>`` and ``ctx.config.<name>`` must exist in the script.
  Use ``ctx.item.args.get("<name>", <default>)`` for an optional value.
* the module file must exist, with a class of the same name as the file, and a method for every
  item ``id``
* each ``public.`` module that the test module imports must exist, for example a library or driver
  that was removed from your fork.  An import in a ``try`` with an ``except`` is not checked, nor are
  other packages, or the imports of the imported modules.

Warnings, for code that a timeout cannot stop (see :ref:`prism_programs:Timeouts and Aborts`),

* ``time.sleep()``, use ``self.sleep()``
* a ``while`` loop that never calls ``self.sleep()``, ``self.check_abort()`` or an input method
* a bare ``except:`` or ``except BaseException:`` that does not re-raise, use ``except Exception:``

The linter is strict: it does not follow calls into your own helper methods.
A helper that calls ``self.item_end()`` does not count as ending the item, so call
``self.item_end()`` in the test item method itself.


Script checks
-------------

Errors,

* ``info`` must have ``product``, ``bom``, ``lot`` and ``location`` (``config`` is optional), as
  strings no longer than the Lente database fields (see :ref:`prism_scripts:info`).
  Empty strings are allowed.  Other fields are errors, as Lente cannot store them.
* ``config.drivers`` must be a non-empty list of driver module names, or ``[module, args]``
  pairs, and each driver module must exist
* ``fail_fast`` must be ``true`` or ``false``
* ``config.jigs``, if present, must be a non-empty list of jig names.  A jig that is not in
  `public/prism/jigs.json` is a warning
* ``tests``, each ``module`` and each ``items`` list must be present and non-empty
* an item ``enable`` must be ``true`` or ``false``, or the strings ``"true"`` / ``"false"`` from a
  `str` sub
* a ``timeout`` must be a positive number
* ``args`` and ``options`` must be objects
* ``fail`` must be a list of ``{"fid": ..., "msg": ...}``, each ``msg`` a string of at most 64
  characters
* after substitution, no ``"%%<key>"`` may be left in the script

Checks of the ``subs`` section, when linting a script before substitution (see
:ref:`prism_scripts:subs`),

* each ``"%%<key>"`` in the script must be defined in ``subs``, or as an inner sub (error)
* each sub must have a ``type`` of `str` or `num`, and a ``widget`` of `textinput` or `select`;
  a `select` must have ``choices`` (error)
* a ``regex`` must compile, and the ``default`` must match it (error)
* inner subs must have an entry for every choice, given as ``{"val": ..., "type": ...}``, and
  must not reuse a top level key (error)
* a sub that is never used is a warning

Warnings,

* an ``items`` list with only one item.  Use a SETUP and a TEARDOWN item; the Prism script status
  shows progress by counting items, and only works with more than one item.
* a disabled last item, the last item is the teardown
* an item field that looks like a typo of ``enable``, ``timeout``, ``args`` or ``fail``, for
  example ``"timout"``.  Items may carry other fields for your code, read as ``ctx.item.<field>``.
* the last item of a test is disabled.  The last item is the teardown and should always run.

