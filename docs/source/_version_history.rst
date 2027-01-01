###############
Version History
###############

The versions of Prism and Lente, and how to upgrade.  A version has a Migration Guide if you must change
something in your deployment.

A version is `<major>.<minor>.<build>`, for example `0.11.12`.  All versions with the same first two numbers
are a series, for example `0.11.x`.  Every Prism and Lente of a deployment must be of the same series, the
last number can be different.  Not every version is released as a Docker image.


.. _upgrading:

*********
Upgrading
*********

**Within a series**, for example `0.11.12` to `0.11.20`, computers can be updated one at a time, in production.
See :ref:`Update From the Station Manager <image-update>`.

**To a new series**, for example `0.11` to `0.12`, every Prism and Lente of the deployment changes.  Plan it for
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

The settings of every Prism and Lente are set in the browser, see :doc:`Prism Settings <prism_settings>` and
:doc:`Lente Settings <lente_settings>`.

It comes with BOND firmware 0.5.0 and Teensy4 firmware 0.3.0.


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
the other one uses.  They show a warning when they stop a Prism or Lente that runs from another folder.

A client of the REST API can load a script, run it once and unload it, for example a GitHub workflow,
see :ref:`prism_drivers:rest`.

A trial is a real installation, made with `install.sh`, see :doc:`Try It <try_it>`.  Lente can start with Sistemi's
example scripts and use your own repo later, and it can use any branch, see
:ref:`Change the Repo or the Branch <change-scripts-repo>`.  A new admin account of Lente also has the role `Sync Users`.

`Home` of Lente shows an Admin what is left to do on a new installation, see :ref:`The Setup Panel <setup-panel>`.

``./prism.sh admin <login name>`` makes the first admin account of a Prism without Lente, and its `settings.json` if there
is none.  ``./prism.sh admin --reset <login name>`` sets a new password.  See
:doc:`Prism Without Lente <prism_without_lente>`.
