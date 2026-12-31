###############
Version History
###############

The versions of Prism and Lente, and how to upgrade.  A version has a Migration Guide if you must change
something in your deployment.

A version is `<major>.<minor>.<build>`, for example `0.10.12`.  All versions with the same first two numbers
are a series, for example `0.10.x`.  Every Prism and Lente of a deployment must be of the same series, the
last number can be different.  Not every version is released as a Docker image.


.. _upgrading:

*********
Upgrading
*********

**Within a series**, for example `0.10.12` to `0.10.20`, computers can be updated one at a time, in production.
See :ref:`Update From the Station Manager <image-update>`.

**To a new series**, for example `0.10` to `0.11`, every Prism and Lente of the deployment changes.  Plan it for
a time without production, and try it on a spare Lente and Prism first.

An AI assistant can help you with it, see :doc:`Prism Assistant <_assistant>` for how to install and
run it.  Use its `migrate_version` prompt.

#. Read the Migration Guide of the new series, and of every series in between.  If its steps are different
   from the ones here, follow the Migration Guide.
#. Merge the new Sistemi `scripts` into your fork, on a branch, see
   :ref:`Getting Updates From Sistemi <fork-updates>`.  Fix your scripts and drivers as the
   Migration Guide says, and check them with `prism_dev.py --lint`.
#. Update the `settings.json` of each computer, as the Migration Guide says.  `settings.json`
   is not synced by Lente.  Most settings are set in Lente, see
   :doc:`Prism Settings <prism_settings>` and :doc:`Lente Settings <lente_settings>`.
#. Let the stations send their staged results to Lente before upgrading, check that each
   station's `public/result/.../stage` folder is empty.
#. Stop Lente, and back up the results database and the Lente files, see
   :ref:`Back Up Lente <install_guide:7. Back Up Lente>`.  Copy the backup to another computer.  A new series
   can change the tables of the results database when it first starts, and there is no step that
   changes them back.  The stations keep new results until Lente is back.
#. Write down the version of each computer, you need it to go back.
#. Upgrade Lente: `update` the image, then `start` Lente, see
   :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`.  Use `--image=` with the new tag
   if the deployment is held at a version.
#. Merge your branch, and update Lente's scripts (`git pull`).
#. In the library of the root Lente add and release the new versions, see
   :ref:`Update From the Station Manager <image-update>`.
#. Upgrade each downstream Lente, then each Prism, with ``./lente.sh update`` and ``./prism.sh update``.
   Check each Prism with the :ref:`Prism Computer Checklist <prism-computer-setup>`.

For a Lente in the cloud, read :ref:`lente_cloud:Upgrade a Cloud Lente` first.


.. _going-back:

**********
Going Back
**********

**Within a series** no backup is needed, an older version can use the database of a newer one.

* Prisms and downstream Lentes: hold them at the older version, or release it again, see
  :ref:`Update From the Station Manager <image-update>`.
* The root Lente: ``./lente.sh --image=sistemicorp/lente:v<version> update``.  This holds it at that version, until
  you run ``./lente.sh --image=latest update``.

**To the series before**, go back with the backup you made before the upgrade.  Running the old Lente on a results
database that a new series has changed is not tested.

#. Stop Lente, with ``./lente.sh stop``.
#. Keep a copy of the results as they are now, then replace them with the backup,

   ::

       docker exec lente_postgres pg_dump -U postgres -Fc resultbasekeysv1 > results_new.dump
       docker exec lente_postgres dropdb -U postgres resultbasekeysv1
       docker exec lente_postgres createdb -U postgres resultbasekeysv1
       docker exec -i lente_postgres pg_restore -U postgres -d resultbasekeysv1 < results.dump

#. Put back the Lente files from the backup, and the `scripts` commit you had.
#. Start Lente with the old image, ``--image=sistemicorp/lente:v<version>``.
#. Put each Prism back to its old image and `settings.json` too.

Results that Lente received after the backup are only in `results_new.dump`, and in the `bkup` folder of the
stations that made them, see :ref:`Moving Result Files Manually <move-result-files>`.


**********
Ver 0.11.x
**********

The settings of every Prism and Lente are set in the browser, and the demo mode is gone.  Read the
Migration Guide below before you update from 0.10.

The last images of 0.10, Lente `0.10.51` and Prism `0.10.36`, already have these changes, except for
:ref:`the accounts <accounts-0-11>`.  If you did the steps of the Migration Guide for them, only that part and the
update itself are left.


New in 0.11
===========

* Results can be stored in Microsoft SQL Server, see :ref:`_database:Microsoft SQL Server`.
* Lente warns about a low yield and a test that keeps failing, see :ref:`Product Alerts <product-alerts>`.
* There are more health checks, and they need no settings, see :ref:`Health Checks <health-checks>`.
* Failed logins are limited, and Admins can need a code by email, see :ref:`login-code`.
* A login name need not be an email any more, see :doc:`Lente Accounts <lente_accounts>`.
* Lente sends changed accounts to its stations by itself, see :ref:`Sync Users <sync-users>`.
* The root Lente can pull new scripts by itself, see :ref:`auto-git-pull`.
* The Prism image has common Python packages for your scripts, see :ref:`Python Packages <python-packages>`.

Prism and Lente on one computer is supported for production, each in its own folder, see
:ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.  `prism.sh` and `lente.sh` refuse a folder that
the other one uses.  If they share one now, move Prism first, see
:ref:`If both use one folder now <split-shared-folder>`.  They show a warning when they stop a Prism or Lente that
runs from another folder.

A client of the REST API can load a script, run it once and unload it, for example a GitHub workflow.  Prism and
its scripts must both be updated for this.  An API client that you wrote for `play` needs no change, see
:ref:`prism_drivers:rest`.

A trial is a real installation, made with `install.sh`, see :doc:`Try It <try_it>`.  Lente can start with Sistemi's
example scripts and use your own repo later, and it can use any branch, see
:ref:`Change the Repo or the Branch <change-scripts-repo>`.  A new admin account of Lente also has the role `Sync Users`.

`Home` of Lente shows an Admin what is left to do on a new installation, see :ref:`The Setup Panel <setup-panel>`.
A Lente that is in use can show it once, press `Hide` if you don't need it.  It needs the `git_pull_watcher.sh` of
this version.

``./prism.sh admin <login name>`` makes the first admin account of a Prism without Lente, and its `settings.json` if there
is none.  ``./prism.sh admin --reset <login name>`` sets a new password.  It needs the Prism image of this version.  See
:doc:`Prism Without Lente <prism_without_lente>`.


Migration Guide From 0.10
=========================

The steps are in :ref:`Upgrading <upgrading>`.  This is what is different in 0.11.


Settings
--------

.. _settings-not-in-git:

`public/settings.json` is not in the scripts repo any more, and git ignores it.  `install.sh`, ``./prism.sh admin`` or
``./proxy.sh setup`` makes it.  `prism.sh` and `lente.sh` don't start without it, and say what to do.

* If you have a clone from before, git deletes the file at the next `git pull`, or stops if you changed it.  Copy it
  first, and put it back after::

      cd ~/git/scripts
      mv public/settings.json ~/settings.json.keep
      git checkout -- public/settings.json
      git pull
      mv ~/settings.json.keep public/settings.json

* When you merge this version into your own fork, take the file out of it too, with
  ``git rm --cached public/settings.json``.
* A checkout of an older commit or branch replaces the file on that computer without a question.  Copy it before.

The settings of each Prism are set in Lente, with `Prism Defaults` and `Settings` in the `Station Manager`, and a
record of who changed what.  Nobody edits a file on a Prism computer any more.  A Prism still restarts and runs tests
without Lente, only the first start of a new Prism needs it.  See :doc:`Prism Settings <prism_settings>`.

* A setting that Lente has is not used any more from the `settings.json` of a Prism with a Lente.  Set values that are
  not the default in Lente.  `site_key`, `use_https`, `net_iface`, `rest_api_token` and `opcua_server` stay in the file.
* A Prism without Lente has all its settings in `settings.json`, as before.

The settings of a Lente are set on its new `Settings` page, in the `Admin` menu, also email, product alerts and the
login code of the Admins.  See :doc:`Lente Settings <lente_settings>`.

* They are not used from `settings.json` any more, and not taken over.  Set values that are not the default on the page,
  and restart Lente.  Lente shows a notice with the names of those that are still in the file, remove them.
* Only `site_key`, `use_https`, `postgres`, `mssql`, `root_authority`, `result_server_url`, `net_iface` and
  `opcua_server` stay in the file.  The password of the mail server stays in `public/.env`.
* If the login code of the Admins was on, it is off until you turn it on again on the page.
* ``auto_sync_scripts`` of a Lente does not install scripts on its stations any more.  Each Prism has
  `Install new scripts automatically` in its settings, which is on by default.
* If no Admin can log in to change a setting, there is a :ref:`command <lente_settings:Command to Reset Settings>`.

The `disk_space` health check has default rules, `Critical` below 5% free, `Error` below 10% and `Warn` below 20%.  It
was off if `settings.json` had none.

A Prism loads up to 8 scripts at the same time, it was 1.  Set `Test scripts at the same time` to 1 for a station that
must only load one.


.. _accounts-0-11:

Accounts
--------

Update Lente and its Prisms together.  A Prism that is not updated yet gets no accounts, and `Accounts` in the
`Station Manager` says that it needs an update.  The accounts that it has still work.

Existing accounts are kept.  Their login name is the email that they have, and Lente still sends emails to it.

There is no `Sync Users` button any more.  Each updated Prism and downstream Lente gets the accounts shortly after it
starts.  So check this before you update Lente,

* Every account that is used on the stations has `Sync Users` and is `Active`, in `Account Management`.  Accounts that
  a station got from Lente before, and that are not sent any more, are disabled on the station.
* No two accounts have the same name with other upper and lower case, for example `Me@example.com` and
  `me@example.com`, on Lente and on each Prism.  They are the same login name now.  Delete one of them.


Demo Mode and Site Key
----------------------

.. _no-demo-mode:

There is no demo mode any more.  ``demo`` in `settings.json` is ignored, remove it.  The `@here.com` accounts that it
made, such as `admin@here.com`, can't log in, their passwords were public.  If nobody else is an Admin, `System Log`
shows a notice with the command that adds one.  It asks for a password of at least 12 characters,

* Lente: ``docker exec -it lente python -m web_app.common.add_admin <email>``
* Lente behind the proxy: ``./proxy.sh admin <email>``, in `public/proxy`
* Prism with a Lente: add the Admin on Lente, with the role `Sync Users`.  If Lente can't be used,
  ``./prism.sh admin <login name>`` on the Prism computer
* Prism without Lente: ``./prism.sh admin <login name>``

The `site_key` `demo-site-key-change-me` is refused.  Prism and Lente still run with it, and Prism runs tests, but
`Sync Script`, travellers and image updates from Lente don't work.  Set a real one, see
:ref:`Change the Site Key <settings_json:Change the Site Key>`.


BOND and Teensy4 Firmware
-------------------------

It comes with BOND firmware 0.5.0.  Update a BOND that has another version with `bond_update_0.scr`, see
:doc:`BOND <prism_bond>`.

BOND firmware 0.5.0 and Teensy4 firmware 0.3.0 use simpleRPC protocol 4.  Update the Prism image before the
firmware, a Prism image that only knows protocol 3 can't use or update these boards.


License
-------

Without a license the health check `license` is always `Warn`.


**********
Ver 0.10.x
**********

The first release of Prism and Lente.

It comes with BOND firmware 0.4.1.
