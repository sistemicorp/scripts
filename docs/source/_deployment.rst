Deployment
##########

Prism/Lente allows for various deployment strategies, and some diagrams
are shown :ref:`here <system_arch>`.

Lente deployment depends on your dashboarding and Prism station management strategy.
A Lente station can manage Prism stations directly below it, in the connection
hierarchy.

A deployment plan should be discussed with a Sistemi support engineer.

For the steps of a new installation, in order, see the :doc:`Installation Guide <install_guide>`.  This
page has the details.


.. index:: Settings


System Requirements
*******************

* Computer Minimum

  * x86, 8GB RAM, 2+ Cores
  * 256GB Storage
  * USB ports
  * Display 1900x1280
  * Laptop is recommended because it has battery backup, otherwise a UPS is recommended.

* Host OS

  * Ubuntu 24.04

* Browser

  * Google Chrome 121 or later, check with `chrome://version`.  This is also for other computers that open
    the pages of Prism or Lente.
  * Microsoft Edge 121 and Safari 17.2 or later should work, but are not tested.

* Docker

  * Use a current Docker Engine, check with ``docker version``.  Lente does not start on Docker 19.03, its log
    shows `can't start new thread`, and works on 28.1.1.  Versions in between are not tested.  Docker added
    support for containers based on recent Ubuntu versions in
    `20.10.10 <https://docs.docker.com/engine/release-notes/20.10/>`__, so don't use one before that.


.. _deployment-ubuntu-filesystem:

Ubuntu File System and Users
****************************

* Install Ubuntu onto the computers
* Give each computer a name that fits your naming design, see
  :ref:`Prism Computer Names <prism-computer-names>`
* OPTIONAL: enable file system encryption

  * Note that enabling encryption will require a password to be entered for
    the computer to boot up.  Consider this for remote sites.

    * Alternatively the home directory of the Prism/Lente account could be encrypted,
      which is where the Prism/Lente files will be hosted.  The benefit of this
      approach is a password is not required to boot the computer.  And the Prism/Lente
      files are still protected.

* Set up at least two user accounts

  * Operator account,

    * should have very limited access
    * able to run Chrome


  * Prism/Lente Admin account

    * hosts the Prism/Lente files


Installing Prism/Lente Stations
*******************************

Set up Lente first, then add the Prism stations.  A Prism station does not need a copy of
your scripts repo, it gets the scripts, drivers and license from its Lente.

`install.sh` does all of this, see the :doc:`Installation Guide <install_guide>`.  These are the steps by hand.

.. _deployment-new-prism:

* Prism

  * Install Ubuntu and Docker per :ref:`Prism Without Lente <prism-full-install>` (Requirements
    section only).  Git and a clone of the scripts repo are not needed.
  * Make a folder for the Prism files, this becomes Prism's `public` folder::

        mkdir -p ~/prism/public
        cd ~/prism/public

  * Get the Prism helper script `prism.sh` from Lente.  This works on networks without internet
    access, replace `192.168.0.10` with the IP address of your Lente::

        curl -O http://192.168.0.10:6595/prism.sh
        chmod +x prism.sh

  * Make the `settings.json` of this station, from the :ref:`starter file <settings_json:Starter Files>` for a
    Prism.  `prism.sh` does not start Prism without it.

    * `site_key` must be the same as on Lente.
    * The other settings of a Prism are set in Lente, see :doc:`Prism Settings <prism_settings>`.

  * Enrol the station with its Lente.  This first gets the Prism image from Lente, no internet access
    is needed, see :ref:`Prism/Lente Docker Images <prism-image-from-lente>`.  Then it shows the name of the station and asks for a code,
    see :ref:`Station Enrolment <station-enrolment>`.  The script must be run from the `public`
    folder, because that folder is mounted into the Prism container.  The ``--server`` flag is the
    IP address of the Lente this Prism reports to::

        ./prism.sh --server=192.168.0.10 enroll

  * Start Prism, also from the `public` folder.  Use ``--restart=always`` so Prism starts every time
    the computer is turned on::

        ./prism.sh --restart=always start

    ``--server`` was saved by `enroll`, see :ref:`Saved Options <saved-options>`.

  * On its first start Prism downloads the scripts package from Lente, installs it into
    `public/prism`, gets its settings, and then starts as usual.  After that Lente keeps the scripts up to date,
    if `Install new scripts automatically` is on in its settings.  Prism does not need Lente to start again or to run
    tests.

    * If the download fails, Prism logs the reason in `public/log/prism.log`, also shown by
      `docker logs prism`, and exits.  Usual causes are Lente not reachable, a station
      that is not enrolled or is refused by Lente, or a `site_key` that does not match Lente
      (decrypt failed).  Fix it and start Prism again.

  * For a Prism without a Lente, git clone your scripts repo.  In its `public` folder make an account
    with ``./prism.sh admin <login name>``, and start Prism with `--server=none`, see
    :ref:`Prism Without Lente <prism-full-install>`.

* Lente

  * install the root Lente with `install.sh` and your own scripts repo, see the
    :doc:`Installation Guide <install_guide>`.
  * Use Lente Station management to push your repo to downstream Prism (and/or
    Lente) computers.
  * Lente serves `install.sh`, `prism.sh` and `cert.pem` from its `public` folder, for example at
    `http://<lente>:6595/prism.sh`, for setting up new stations.  A Lente behind the proxy does not.
  * use the helper script `public/lente.sh`, run from the `public` folder, with option
    `--restart=always` so that Lente will automatically start on every computer boot up::

        cd ~/git/scripts/public
        ./lente.sh --restart=always start

  * the Postgres container must also be set to restart, have its own password, and only be reachable
    from the Lente computer, see :ref:`install_guide:Install Lente by Hand`.
  * Optional: to let an admin update the Lente scripts from GitHub with the Station Manager
    `git pull` button, run `public/git_pull_watcher.sh` on the Lente host, see
    :ref:`Lente Git Pull <lente-git-pull>`.


.. _station-enrolment:

Station Enrolment
*****************

Lente only accepts stations that an admin has enrolled.  Each Prism, browser station and downstream
Lente is enrolled once, and then keeps its own credential.

* Make a code

  * In the Lente `Station Manager`, under `Station Credentials`, click `New Code`.
  * Pick the type: Prism, Browser or Lente.
  * Pick the station, or type a new name.  For a Prism or Lente it is the name of the computer, for
    example `station1`, including capitals.  Lente adds the type, and shows the full name `station1 Prism`.
  * A browser station needs exactly the name that it reports, including capitals.
  * Copy the code.  It is shown once, works once and lasts 1 hour.
  * For a Prism or Lente that is not installed yet, it also shows the command that installs it.

* Enter the code on the station

  * A new downstream Lente is enrolled by `install.sh`.  One that is running has `Upstream Lente` in its
    own `Station Manager`, when `result_server_url` is set.  It shows the name to use for the code.
  * On a Prism run `prism.sh` with `enroll`, from its `public` folder.  ``--server`` and
    ``--hostname`` are only needed if they are not saved yet, see
    :ref:`Saved Options <saved-options>`.  It shows the name to use for the code, and asks for the
    code::

        ./prism.sh --server=192.168.0.10 enroll

    A new Prism is enrolled this way before its first start, it has no users that can log in until
    Lente has sent them.  A Prism that is running does not need a restart.
  * On a Prism that is running, an `ADMIN` can also use `Admin`, `Lente`.  The page shows the name
    to use for the code, and if the station is enrolled.
  * A headless Prism is enrolled with the Prism GUI first, see
    :ref:`Headless Mode <headless-enrol>`.
  * A browser station asks for the code when it is not enrolled.

* `Station Credentials` lists each station as Pending, Active or Revoked.

  * To replace the credential of a station make a new code for it.  The station keeps working
    until the new code is used.
  * `Revoke` refuses one station, the others are not affected.  `Delete` also removes it from
    the list.  Either way it needs a new code to come back.
  * To change the type of a station, revoke it first.

* Choose the names of the computers before you enrol them, see
  :ref:`Prism Computer Names <prism-computer-names>`.
* A computer that is renamed must be enrolled again with its new name.  Start Prism again with
  `prism.sh` so that it uses the new name, and check if `public/prism/jigs.json` has the old name, see
  :ref:`Jigs.JSON File <jigs-file>`.
* A station that is not enrolled keeps its results, and sends them after it is enrolled.  Prism says
  so at the top of each page and in the `System Log`.
* A Prism keeps its credential in `public/.env`.  Treat this file as private, and don't copy it to
  another computer.
* A Prism without a Lente, started with ``--server=none``, is not enrolled.
* Stations that report to a downstream Lente are enrolled on that Lente only.
* Back up `public/stations.sqlite` and `public/.env` of each Lente, see
  :ref:`install_guide:7. Back Up Lente`.  Without `stations.sqlite`
  every station must enrol again.  Treat both files as private.


.. _prism-lente-one-computer:

Prism and Lente on One Computer
*******************************

One computer can run both Prism and Lente, also for production.  Sistemi recommends a computer for each, but
one is enough for a site with one test station.  When more stations report to this Lente, give Lente its own
computer, so that work on one station does not stop Lente for the others, see
:ref:`Move Lente to Its Own Computer <move-lente>`.

**Each needs its own** `public` **folder.**

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Lente
     - Prism
   * - Folder
     - `~/git/scripts/public`, your scripts repo.  With another Lente above it, `~/lente/public`
     - `~/prism/public`
   * - Web page
     - port 6595
     - port 6590
   * - Name on Lente
     - `<computer name> Lente`
     - `<computer name> Prism`

In one folder they would share `settings.json`, the user accounts and the scripts.  A `Sync Script` replaces
all of Prism's `public/prism`, which would then be the scripts of Lente.  `prism.sh` and `lente.sh` don't start in a
folder that the other one uses.

**To install both**

#. Install Lente, and make your accounts, steps 3 and 4 of the :doc:`Installation Guide <install_guide>`.  For
   a Lente with another one above it, instead of step 3 see
   :ref:`install_guide:Install a Lente Below Another Lente`.
#. In the `Station Manager` of this Lente press `New Code`, select the type `Prism`, and enter the name that the
   computer has now.  Don't choose another name, `install.sh` does not rename a computer that has Lente.
#. Install Prism from the same admin account, with the same `install.sh`.  Use `https://127.0.0.1` if Lente
   uses HTTPS.  Don't use the command that the `Station Manager` shows, it has the network address of this
   computer, and Prism would lose Lente when that address changes::

       bash install.sh 127.0.0.1

#. Enter the `site_key` and the code when it asks for them.  Lente then sends its accounts by itself.

Continue with :ref:`Check the Station <install_guide:6. Check the Station>`.

**What to know**

* There are two `settings.json` files.  `site_key` and `use_https` must be the same in both.  Only the one of
  Lente has the database settings, and the other settings of Prism are set in Lente, see
  :doc:`Prism Settings <prism_settings>`.
* Don't write or change scripts in the folder of Lente or Prism, see
  :ref:`Develop Scripts on This Computer <one-computer-development>`.
* Update Lente first, then Prism, each with its own helper script in its own folder.
* They share one disk.  When it is full Lente refuses results and Prism does not test, see
  :ref:`Health Checks <health-checks>`.
* Lente is usually locked in a room, here it is on the production floor.  Anyone who can use the admin account,
  or take the computer, has the results, the accounts and the `site_key`.  Give the operator an Ubuntu account
  of their own, and encrypt the disk, see :ref:`Ubuntu File System and Users <deployment-ubuntu-filesystem>`.
* If this computer fails you lose the station and the results together, so keep the
  :ref:`backup of Lente <install_guide:7. Back Up Lente>` on another computer.  To replace the computer, restore
  Lente first, then install Prism as above with a new code.  Results that Prism had not sent are lost.

.. _one-computer-development:

**Develop Scripts on This Computer**

Sistemi recommends a separate computer with its own Prism for development.  If you do it on this one, use a
second clone of your scripts repo,

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * - Folder
     - Used for
     - Changed by
   * - `~/git/scripts`
     - Lente, always on the :ref:`branch that it uses <change-scripts-repo>`
     - only `git pull`
   * - `~/prism/public`
     - the production Prism
     - only `Sync Script`
   * - `~/git/scripts-dev`
     - development, on a branch
     - you

Lente sends the files that are on its disk, also when they are not committed.  So a change in its clone, or
another branch, can reach the production Prism before it is ready.

Once, make the clone, with an account that can push to your repo::

    git clone --filter=blob:none git@github.com:my-company/scripts.git ~/git/scripts-dev

and set up Python in it, see :ref:`_development:Installing Python`.  Then for each change,

#. Log out of the production Prism when no test is running, and stop it, only one program can use the test jig::

       cd ~/prism/public
       ./prism.sh stop

#. Write the script on a branch in `~/git/scripts-dev`, and run it with `prism_dev.py`, see
   :ref:`_development:Command Line Development`.
#. To try it in the Prism pages, start Prism from the clone.  It has no Lente, so it uses the files of the clone,
   and its results stay there::

       cd ~/git/scripts-dev/public
       ./prism.sh admin me@example.com
       ./prism.sh --server=none start

   `admin` is only needed once.  It makes your account in this Prism, as the accounts of Lente are not sent to
   it, and the `settings.json` of the clone.  See :ref:`Make the First Admin <first-admin>`.
#. **Start the production Prism again.**  Until you do, there is none, also after a restart of the computer::

       cd ~/prism/public
       ./prism.sh start

#. Merge your branch into the branch that Lente uses, push it, and press `git pull` in the `Station Manager` of
   the root Lente.  Prism gets the scripts with the next `Sync Script`.

`prism.sh` shows a warning when it stops the Prism of another folder.

.. _move-lente:

**Move Lente to Its Own Computer**

Prism keeps this computer and its name.  These steps are for a root Lente,

#. Give the new computer its own name and a fixed IP address.
#. Wait until Prism has sent its results, its `public/result/prism/stage` folder is empty.  Then stop Prism and
   Lente::

       cd ~/prism/public
       ./prism.sh stop
       cd ~/git/scripts/public
       ./lente.sh stop

#. Make both :ref:`backups <install_guide:7. Back Up Lente>`, and restore them on the new computer as described
   there, but with its own name and address.  The stations stay enrolled.
#. Start Prism with the address of the new computer::

       cd ~/prism/public
       ./prism.sh --server=192.168.0.10 start

   Do the same on each other Prism of this Lente.  For a Lente below it, change `result_server_url` in its
   `settings.json`, and start it again.
#. Check that new results arrive in the new Lente.  Then remove the old database, which starts with the
   computer, with ``docker rm -f lente_postgres``.  Its files stay in `~/lente_postgres_data`.
#. Stop the old git pull service, with ``sudo systemctl disable --now lente-git-pull-watcher``.

For a Lente with another one above it, install a new one and enrol it with its new name, see
:ref:`install_guide:Install a Lente Below Another Lente`.  Ask info@sistemi.ca how to take over its data.

.. _split-shared-folder:

**If both use one folder now**, Lente keeps the folder and Prism moves,

#. Check that Prism has sent its results, its `public/result/prism/stage` folder is empty.
#. In the shared folder, stop Prism and remove its saved options::

       cd ~/git/scripts/public
       ./prism.sh stop
       rm -f .prism_options

#. Check your scripts repo with `git status`, a `Sync Script` can have changed or removed files.
#. Start Lente with ``./lente.sh start``.
#. Install Prism as above, with a new code.  It gets the folder `~/prism/public`.


.. _prism-computer-setup:

Prism Computer Checklist
************************

A checklist for each Prism computer on the production floor.  The steps are covered in more
detail above and in the linked sections.

* Computer and network

  * meets the :ref:`System Requirements <_deployment:System Requirements>`, on a UPS if it is
    not a laptop
  * Ubuntu 24.04, with an operator account and an admin account, see
    :ref:`Ubuntu File System and Users <deployment-ubuntu-filesystem>`
  * a name (hostname) that fits your naming design, set before Prism is enrolled, see
    :ref:`Prism Computer Names <prism-computer-names>`
  * wired LAN to Lente, and a label on the computer with its IP address.  A fixed IP address is
    not required but helps support, see :ref:`IP Addressing <_prodplan:IP Addressing>`

* Software

  * Docker, with the admin user in the `docker` group, see
    :ref:`Prism Without Lente <prism-full-install>`
  * Google Chrome, with a bookmark to `http://127.0.0.1:6590` for the operator
  * no git or Python is needed, unless scripts are developed on this computer

* Prism

  * a `public` folder, for example `~/prism/public`, with `prism.sh` from Lente and a `settings.json` with the
    `site_key` of Lente
  * enrolled with Lente, see :ref:`Station Enrolment <station-enrolment>`
  * vendor programming tools, if your drivers need them, in the `tools` folder of the
    `public` folder (for example `~/prism/public/tools`), see :ref:`prism_drivers:Included Drivers`
  * started with `./prism.sh --server=<Lente IP> --restart=always start`, and pinned to an image
    tag with `--image=` if you hold your deployment at a version,
    see :ref:`Docker Images <_deployment:Prism/Lente Docker Images>`

* Test jigs

  * the computer's name matches its jigs in `public/prism/jigs.json`, if your scripts use `jigs`, see
    :ref:`Jigs.JSON File <jigs-file>`
  * a fixed USB layout, for example one USB hub per jig, always cabled the same way, so the
    drivers find each jig's devices in the same order, see :doc:`Drivers <prism_drivers>`
  * barcode scanners set to keyboard emulation, for :doc:`Travellers <prism_travellers>`
  * Prism runs in a privileged container with the host `/dev`, so no udev rules are needed for
    Prism.  To run driver CLIs or `prism_dev.py` on the host, give users access to USB devices
    with `sudo ./udev-install-usbusers.sh` from the scripts repo.

* Check

  * `docker ps` shows the `prism` container running, and it is still running after a reboot
  * the station is listed in the Lente `Station Manager`, with its `Site Key` and `Health` OK
  * the `Settings` column shows no mark, and `Settings` has the values that you want, see
    :doc:`Prism Settings <prism_settings>`
  * the scripts version on the Prism matches Lente
  * Prism starts and runs a test with the network cable unplugged
  * the Prism Home page shows the right `Jigs`, if your scripts use them
  * an operator can log in, scan a Traveller, and test a known good unit and a known bad unit


.. _move-result-files:

Moving Result Files Manually
****************************

If you doubt that a station's results reached Lente, for example the computer failed or was taken
out of service, copy its result files to another station of the same deployment.

* The files are in the `public/result/prism` folder of the station

  * `stage` has the results that are not sent yet
  * `bkup` has the results that were sent

* Copy the `.json` files to one of these folders

  * `public/result/prism/stage` of another Prism that is enrolled with Lente, which sends them
  * `public/result/lente/stage` of the Lente

* The files are picked up automatically, no restart is needed.  They leave the `stage` folder once
  they are processed.
* It is safe to copy files that Lente already has, duplicates are dropped.  If you are not sure,
  copy them all.
* Copy the files, don't move them, and keep the originals until the results are found in Lente
  `Result Search`.
* The results keep the id of the computer that ran the test (`meta_uuid_getnode`), not of the one
  that sent them.


Typical Deployment
******************

This is a typical deployment of one product with two test stages, on one production line.

* Repos

  * a private fork of `scripts`, with Sistemi's `scripts` as a second remote for updates, see
    :ref:`Getting Updates From Sistemi <fork-updates>`
  * the product's scripts in a folder per stage, each with its script, test code and assets,

    ::

        public/prism/scripts/<project>/BLT/<project>_BLT_01.scr
        public/prism/scripts/<project>/BLT/<project>_BLT_01.py
        public/prism/scripts/<project>/BLT/assets/         <---- BOND header file, firmware images
        public/prism/scripts/<project>/FAT/<project>_FAT_01.scr
        public/prism/scripts/<project>/FAT/<project>_FAT_01.py
        public/prism/scripts/<project>/<lib>/              <---- code shared by both stages

  * the examples and drivers of Sistemi are kept, even if not used, as the tests of the repo need
    them, see :ref:`Getting Updates From Sistemi <fork-updates>`
  * no settings, passwords or `site_key`.  Each computer has its own `settings.json`, which is made when the
    computer is installed

* Computers

  * one root Lente (`"root_authority": true`) on the production LAN, running from a clone of the
    private fork, with `git_pull_watcher.sh` so an admin can update the scripts from the
    `Station Manager`
  * one Prism per jig type, BLT on a :doc:`BOND <prism_bond>` Bed of Nails jig with a
    programmer, FAT with a label printer, each set up with the
    :ref:`Prism Computer Checklist <prism-computer-setup>`
  * the `Prism Defaults` and the `Settings` of Lente as they are, scripts are installed automatically, so a new
    scripts version reaches the stations without visiting them

* Releasing a script change

  #. develop and check the change with `prism_dev.py` and `--lint`
  #. commit, tag a release if wanted, and push to the private fork
  #. press `git pull` on the Lente `Station Manager`, or use
     :ref:`auto_git_pull <auto-git-pull>`.  Lente syncs each station as soon as no
     user is logged in to it.


.. _deploy-settings-file:


Settings.JSON File
******************

* Each Lente/Prism computer will have its own (local) settings file.

  * It is made when the computer is installed, by `install.sh`, ``./prism.sh admin`` or ``./proxy.sh setup``.
  * It is not in your scripts repo, and `.gitignore` leaves it out.  Do not commit it.
  * It only has what the computer needs to start, such as the `site_key`, and what belongs to that computer.

* All other settings are set in Lente, by an Admin in the browser.  See :doc:`Lente Settings <lente_settings>` and
  :doc:`Prism Settings <prism_settings>`

* This file is NOT propagated within the deployment by Lente.
* This file contains passwords in plain text so it should be handled appropriately.
* `site_key` must be set, and must be the same on every computer in the deployment.  It encrypts
  the scripts package, the manifest, travellers and results.  It must be at least 16
  characters.


See :doc:`settings.json <settings_json>` for what is in the file, and starter files for Prism and Lente.


.. _jigs-file:

Jigs.JSON File
**************

A Prism computer can only run the scripts for the test jig it is connected to.  The file
`public/prism/jigs.json` lists the computers of each jig, so that Prism lists only those scripts.

::

    {
      // jig: the Prism computers it is connected to
      "JIG1": ["line1-*", "eol-01"],
      "JIG2": ["eol-02", "rework-pc"]
    }

A script names its jigs in its `config` section, see :ref:`prism_scripts:config`::

    "config": {
      "jigs": ["JIG1"],
      "drivers": ["public.prism.drivers.fake.hwdrv_fake"]
    },

* Lente syncs the file to every station with the scripts, unlike `settings.json`.  Edit it in your
  scripts repo.
* A computer is named by its hostname, which is shown on the Prism Home page.  With ``--hostname``
  in `prism.sh`, it is that name.
* `*` and `?` are wildcards, and case is ignored.  With names such as `line1-01` and `line1-02`, a new
  station needs no change to the file, see :ref:`Prism Computer Names <prism-computer-names>`.
* A computer can be listed for more than one jig.
* A computer that is not in the file lists all scripts, for example an office computer that makes
  travellers.  The Home page shows the jigs of the computer, or that it is not in the file.
* A script without `jigs` is listed on every computer.
* A traveller for another jig is refused, and Prism shows which jig it needs.  Headless mode refuses
  the script too, so give it the same ``--hostname`` as the Prism GUI.
* Prism reads the file when it lists or loads a script, no restart is needed.

This helps the user pick the right script, it is not a security feature.


Prism/Lente Docker Images
*************************

On computers that are deployed, you will want the Docker images to run (and restart)
every time the computer boots up.

The helper scripts to start Prism/Lente (see :ref:`Helpers <system-helper-docker>`),
have a `restart=always` option that should be used.  Once that is done, Prism/Lente will forever
startup.

.. _prism-image-from-lente:

A Prism gets its image from its Lente, so only the root Lente needs internet access.  At its first
start the root Lente downloads the Prism and the Lente image from Docker Hub, about 650 MB, and keeps
them in `public/images`.

A downstream Lente gets it from its upstream Lente, once it is enrolled there, and keeps it for its
own stations.  An interrupted download continues where it stopped.

The root Lente has a library of versions.  One of them is released, a Prism gets it unless you ask for
another one.  A new version on Docker Hub changes nothing, an administrator adds and releases it, see
:ref:`Update From the Station Manager <image-update>`.

`update` gets the image, and starts Prism/Lente again with the same options if it was running.  If the
image can't be downloaded nothing is changed.

`prism.sh` checks that the image is the one that Lente offers, with the `site_key`.  It needs
`settings.json`, and the Python 3 of Ubuntu.

* While Lente downloads the image itself, `prism.sh` waits.
* ``--hub`` downloads from Docker Hub instead, for example ``./prism.sh --hub update``.  Without a tag
  it is still the version that Lente offers.  This is not saved.
* A Prism without a Lente, `--server=none`, gets the `latest` image from Docker Hub.
* If Lente has no image, load one from a file with `docker load`, or get it with
  ``docker pull sistemicorp/prismng``.  `start` uses the image that is on the computer.

`lente.sh update` of the root Lente gets the `latest` image from Docker Hub.  For a downstream Lente it gets
the version that the Lente above it has released, and needs no internet access.

* The downstream Lente must be running for it.  If it is not, `start` it with the image that it has.
* ``--hub`` gets it from Docker Hub instead, for example ``./lente.sh --hub update``.  This is not saved.

All Prisms and Lentes with the same first two numbers in their version work together, for example all
0.11.x.  So you can try a new version on one Prism first, and keep a Prism on an older one.

To hold a computer at a version, pass the image with its tag using `--image=` (or `-i`) once.  It is
saved, and every later `update` and `start` uses it::

    ./lente.sh --image=sistemicorp/lente:v0.11.12 update

    ./prism.sh --image=sistemicorp/prismng:<tag> update

`prism.sh`, and `lente.sh` of a downstream Lente, get that version from Lente too, and need no internet
access.  If it is not in the library of the root Lente nothing is changed, and it shows which versions are.
``--hub`` gets it from Docker Hub.

To go back to the version that Lente offers::

    ./prism.sh --image=latest update

For the root Lente this is the latest version on Docker Hub.

Prism, and a Lente that is not the root (`"root_authority": false`), can also replace their own container
with another version, when an administrator asks for it on the
:ref:`Image Update page <image-update>`.  They need access to Docker for it, which `start`
gives them.  If the new version does not work, the old one is started again.

* While this is in progress `start`, `update` and `enroll` stop with a message.  It takes a few minutes,
  also after a power cut.
* `stop` cancels it.  `start` then starts the version from before, or the new one if it was already
  found to work.
* The new container has the options of the old one.  The Migration Guide says when a new version needs
  another `start`.
* After it, only the new image and the one before it are kept on the computer.
* `log/image_update.log` in `public` shows what was done.
* The root Lente is updated with ``./lente.sh update``, and a Lente behind the proxy with
  ``./proxy.sh update`` and ``./proxy.sh start``.

All tags are listed on Docker Hub.  To start Lente with verbose logging, add `-v` to
its `start`.

One Prism per computer is supported.  Nothing prevents you from running more than one, but the helper
scripts don't do it, and Sistemi does not support it.  A Prism and a Lente on one computer is supported, see
:ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.

Run `./lente.sh --help` or `./prism.sh --help` for the full list.


.. _image-update:

Update From the Station Manager
===============================

An administrator updates Prisms and downstream Lentes from the root Lente, with the `Image Update` button of
the `Station Manager`.  Only the root Lente (`"root_authority": true`) has it, for ADMIN users.

You decide which computer runs which version, and when.  A new version on Docker Hub, or in the library,
changes no computer.

The library has the images for Prisms and downstream Lentes.  The root Lente does not use them itself, it is
updated from Docker Hub.  That does not change the library, so the released Lente can be older than the root
Lente.

The page has a hint when it is.  A downstream Lente that you install then gets the older version, until you
press `Add latest Lente`, select that version and press `Release`.

**To update**

#. Press `Add latest Prism`.  The new version is downloaded to the library.
#. Select one Prism, choose the new version, and press `Hold at this version`.  Run its scripts.  All the
   others stay as they are.
#. If they work, do the same with more Prisms.
#. Select the version in the library and press `Release`.  Lente then offers to let the Prisms of your trial
   follow the released version again.  Accept it, else they are left out the next time.
#. Lente then offers to update all Prisms that are not held.  Accept it, or do it later with `Update all Prism`,
   or select some of them and press `Update to the released version`.  A release alone updates nothing.

A downstream Lente is updated in the same way.  If both have an update, do the Lentes first, the page reminds
you.  The root Lente is updated by hand, with ``./lente.sh update``, or behind the proxy as in
:doc:`Lente in the Cloud <lente_cloud>`.

**To go back**

* Some computers: select them, choose the older version and press `Hold at this version`.  They stay there
  until you change it, `Update all` leaves them out.
* All: `Release` the older version again, and press `Update all`.

Both work without internet access, the older version is still in the library.

**What happens on the computers**

* It is best to update when all computers are online, the page says so if some are not.
* A computer that is offline gets its update when it is back.  A computer that just went offline is still shown
  as online for up to 2 minutes, see `Last Ping`.
* The image is downloaded while Prism is used.  Prism is then replaced when its user has logged out and no
  script is loaded.  Until then it is `Busy`.
* Nobody can log in to Prism while it is replaced, the login says so.  It takes a few minutes.
* A Lente does not wait for its users.  The page names those that are logged in before you confirm.
  The stations below it keep their results until it is back.
* If the new version does not start, the old one is started again and the update is `Failed`, with the reason.
  It is not tried again until you do.
* `Cancel Update` works while an update waits, not when it is downloading or installing.
* A version that you set with ``--image=`` of `prism.sh` or `lente.sh` is shown as `Held at` too.

**Computers that need a manual update**

The last column shows why a computer can't be updated from here.  Update it with ``./prism.sh update`` or
``./lente.sh update``.  For example,

* it has no access to Docker.  Run `start` once with `prism.sh` or `lente.sh`, it gives the access
* a Lente that was started with `proxy.sh`

**The library**

* A version can be removed when it is not released, was not the released one before it, and no computer uses it.
  Otherwise `Remove` shows what to do first.
* A computer that is gone still counts.  Remove it from the `Offline Stations` of the `Station Manager`.
* A version of another series, for example 0.12 on a Lente 0.11, has a warning.  Prism and Lente of different
  series may not work together, see :ref:`Upgrading <upgrading>`.

**A root Lente without internet access**

#. On a root Lente with internet access select one version of Prism, of Lente or of both, and press
   `Export`.  Then press `Download`.  The file has up to 650 MB, and is kept on Lente for one hour.
#. Take the file to the other root Lente, and load it there with `Load a file with images`.  Lente deletes its
   copy after it.

Scripts are not part of this.  They are synced as before, whatever version a Prism has, see
:ref:`Automatic Git Pull <auto-git-pull>`.


.. _saved-options:

Saved Options
=============

`prism.sh` and `lente.sh` remember the options you give them, so `start`, `update` and `enroll` need
them only once.  An option that you give again replaces the saved one.

.. list-table::
   :header-rows: 1
   :widths: 20 30 50

   * - Script
     - File in `public`
     - Options
   * - `prism.sh`
     - `.prism_options`
     - ``--server``, ``--hostname``, ``--restart``, ``--image``
   * - `lente.sh`
     - `.lente_options`
     - ``--restart``, ``--image``

* `start` shows the options it uses, and for each one if it was given, saved or is the default.
* The options are saved when the command succeeds.  A wrong image, for example, is not saved.
* `stop` keeps the saved options.
* When Prism or Lente replaces itself with another version, it changes the saved ``--image``.
* The file has one `name=value` on each line.  If it is damaged, the scripts say which line and change
  nothing.  Correct it, or delete the file and give all the options again.
* The file belongs to this computer.  It is not in Git, and Lente does not sync it.


Prism on macOS
==============

Prism can run on a Mac for demos and for writing scripts.  It is not for production, a container on
macOS has no direct access to USB, Bluetooth or sound.  This is not tested on a Mac yet.

* Docker Desktop 4.34 or later is needed, with `Enable host networking` turned on in its settings.
* The images are for Intel/AMD processors.  Docker Desktop runs them on Apple silicon with
  emulation, which is slower.
* `start`, `stop`, `update` and `enroll` of `prism.sh` are the same as on Ubuntu, but the image is
  downloaded from Docker Hub, as with ``--hub``.  Python 3 is needed.


.. _lente-git-pull:

Lente Git Pull
**************

The root Lente (`"root_authority": true`) can update its scripts from GitHub with the `git pull`
button on the `Station Manager` page.  The button is shown to ADMIN users only.  Lente then syncs
the new scripts to each station that has `Install new scripts automatically` on, see
:doc:`Prism Settings <prism_settings>`.

Lente runs in a Docker container that has no git access, so the pull is done on the host computer
by the helper script `public/git_pull_watcher.sh`.  The button creates the file
`public/.git_trigger`, the watcher sees it and runs `git pull` in your scripts repo.  The
`public` folder is shared with the container by `lente.sh`, so no extra Docker setup is needed.

* The watcher checks GitHub for new commits every 20 seconds.  `Version 0.11.31 is available` is
  shown next to the button when there is a new version.  Nothing changes in your scripts
  until you press `git pull`, unless :ref:`auto_git_pull <auto-git-pull>` is on.
* `New commits are available, with the same version` is shown when `public/VERSION` did not change, and a
  warning is in the system log after the pull.  The stations get the scripts.  Check that the
  :ref:`pre-commit hook <_development:Install Git Hooks>` is installed in each clone that is used to commit.
  It also happens after a merge.
* `Up to date` is shown when there is nothing to pull.
* Hold the mouse over the text next to the button to see the installed version, the branch and the commit
  that Lente uses, and the time and the result of the last check and the last pull.
* If GitHub can't be checked, `can't check for a new version` is shown, and the reason is in the
  tooltip and in the system log.  The button still works.
* Lente refuses the pull if the watcher is not running, and refuses Sync Script while a pull is
  in progress.
* While a pull is in progress, a spinner and `git pull in progress...` are shown next to the
  button.  When the pull is done, a notice shows the result, for example `Already up to date.`,
  the files changed, or the git error.  After a pull that failed, `git pull failed` is shown next to
  the button, and the error is in the tooltip.
* If the watcher gives no result within 5 minutes, a notice asks you to check the log.  The full
  git output of each pull is in `public/.git_pull.log` on the Lente host.

`install.sh` sets this up.  To do it by hand, once on the Lente host, the full steps, with commands and
troubleshooting, are in the comments at the top of `public/git_pull_watcher.sh`.

* The remote of your private scripts repo must use SSH (`git@github.com:OWNER/REPO.git`), check with
  `git remote -v`.  A public repo can also use HTTPS, it needs no key, so skip the next two steps.
* Create a dedicated SSH key without a passphrase in `public/.ssh` (`id_ed25519`) and add its
  public key to the GitHub repo as a read-only Deploy key.  `public/.ssh` is in `.gitignore` and
  is not sent to stations.
* Create `public/.ssh/known_hosts` for github.com, then test a pull with the key, as shown in
  the script comments.
* Run the watcher as a systemd service so it starts on every boot and restarts if it exits.
  Use the host user that owns the repo::

    [Unit]
    Description=Lente Git Pull Watcher
    After=network-online.target
    Wants=network-online.target

    [Service]
    Type=simple
    User=lente
    WorkingDirectory=/home/lente/git/scripts
    ExecStart=/home/lente/git/scripts/public/git_pull_watcher.sh
    Restart=always
    RestartSec=5

    [Install]
    WantedBy=multi-user.target

  Save it as `/etc/systemd/system/lente-git-pull-watcher.service`, then::

    sudo systemctl daemon-reload
    sudo systemctl enable --now lente-git-pull-watcher.service

* Test it by pressing `git pull` and checking `public/.git_pull.log`.
* After a pull that changes `public/git_pull_watcher.sh`, the watcher starts itself again.


.. _change-scripts-repo:

Change the Repo or the Branch
=============================

**From Sistemi's example scripts to your own repo.**  Your repo must be a copy of Sistemi's with its history, for
example a fork, see :ref:`Your Own Git Repo <_development:Your Own Git Repo>`.  On the Lente computer run
`install.sh` again, and enter the SSH address of your repo::

    curl -fO https://raw.githubusercontent.com/sistemicorp/scripts/master/public/install.sh
    bash install.sh --lente

It asks you to add a deploy key, as for a new installation, and which branch Lente uses.  It shows the old and
the new version before it changes anything, and starts Lente again.

* The accounts, stations, results and settings stay.  The license stays too, unless your repo has one, which then
  replaces it.
* Files that you added and that are in no repo stay too, it lists them.  Lente also sends these to the stations.
* It stops and changes nothing if work would be lost: the clone has changed files or commits that are not in your
  repo, your repo has another history, or it has files such as `users.sqlite` that would replace the ones of Lente.
  Push commits that you made on this computer to a branch of your repo first, with your own Git account::

      cd ~/git/scripts
      git push git@github.com:my-company/scripts.git HEAD:refs/heads/first-tests

* The stations get the scripts of the new repo, see below.

This is for a Lente that was installed with `install.sh`.  For one behind the proxy see
:ref:`Your Own Scripts Repo <cloud-scripts-repo>`.

**To another branch.**  Lente can use any branch, for example `release`.  The `git pull` button and
:ref:`auto_git_pull <auto-git-pull>` then only get what is pushed to that branch.  To change it later, on the Lente
computer::

    cd ~/git/scripts
    git checkout release

**When the stations get the scripts.**  Lente sends the scripts with their version and git commit, for example
`0.11.31+27747fd`, and the `Station Manager` shows it for each station.  A station with
`Install new scripts automatically` on is synced when its version or its commit is not the one of Lente, also after
a merge or a change of the branch that keeps the version.

* Lente gets the commit from `git_pull_watcher.sh`.  When that does not run, only the version in `public/VERSION`
  counts.  After a change with the same version press `Sync Script`, it always sends the scripts.
* `.dirty` after the commit means that the scripts had changes that were not committed.  Lente does not send such
  changes automatically, only with `Sync Script`, or together with a new version or commit.

**A conflict in** `public/VERSION` comes with each merge of two branches that both have new commits.  Keep either
version, and commit the merge on a computer with the `pre-commit` hook, which then writes the right one.  When you
resolve it on GitHub the version can stay the same, the commit still shows the difference.


.. _auto-git-pull:

Automatic Git Pull
==================

The root Lente can pull new scripts without anyone pressing `git pull`.  Push to GitHub, and a minute or
two later the stations have the new scripts.  On the :doc:`Settings page <lente_settings>` of the root Lente turn on
`Pull new scripts from the repo automatically`, and restart it.

This updates Lente.  Lente then updates each station that has `Install new scripts automatically` on, which is the
default.  A station with a user logged in or a script loaded is updated when it is free.

To update only some of the stations, turn off `Install new scripts automatically` in the `Prism Defaults` of the
`Station Manager`, and turn it on in the `Settings` of those Prisms.  A Lente below decides this on its own `Settings`
page, with `Get new scripts from the Lente above`.

* **Every push is a release.**  Whoever can push to the branch can run code on your stations.  Use a separate
  branch, for example `production`, protect it on GitHub, and :ref:`let Lente use it <change-scripts-repo>`.
  Merge into it to release.
* A push that does not change `public/VERSION`, such as a merge, is released too, see
  :ref:`Change the Repo or the Branch <change-scripts-repo>`.
* A pull that fails is not tried again for the same commit.  The error is shown next to the `git pull` button
  and in the system log.  Fix the cause, then press `git pull` or push a new commit.


.. _health-checks:

Health Checks
*************

Prism and Lente check the computer they run on.  All checks are on without any settings.
A check that fails is shown in the notification log.

To change a limit or to turn a check off, for a Prism use its :doc:`settings in Lente <prism_settings>`, for a Lente
its :doc:`Settings page <lente_settings>`.

The `disk_space` check compares the free disk space with its limits: less than 5% is `Critical`, 10% `Error` and 20%
`Warn`.  Prism checks
the disk of its result backup folder, Lente checks the disk of its result stage folder, where
results from the stations arrive.

* Prism runs the checks on boot up, when the test configuration changes, and with every ping to
  Lente.  When the severity is `Critical` Prism does not allow testing to begin.
* Lente runs the checks on boot up and every 60 seconds.  When the severity is `Critical` Lente
  refuses result uploads.  The stations keep the results staged and send them again once the
  disk space is fixed, so no results are lost.
* Prism and Lente report their health in the ping to their Lente, and the `Station Manager`
  `Health` column shows it.  `Warn` is shown in yellow, `Error` and `Critical` in red.  Point at `Health` to
  see each check of that computer, with the value that was measured.  The button next to it copies them, to
  paste in an email or a chat.

Only `disk_space` can be `Critical`.  The other checks never stop testing or uploads,

.. list-table::
   :header-rows: 1
   :widths: 18 40 42

   * - Check
     - Fails when
     - Do this
   * - `license`
     - There is no valid license, `Warn`.  Prism then stops sending results after a
       while, and Lente can't read encrypted results
     - Add the license file to `public`, and start Prism or Lente again
   * - `quarantine`
     - There are results in the `quarintine` folder in `public/result`, `Warn`.  They could not be stored
     - On Lente, the reason is in the `.reason.txt` file next to each result.  Move the files out of the
       folder when they are dealt with
   * - `result_backlog`
     - A Prism has a result that was not sent for more than 1 hour, `Warn`, or 24 hours, `Error`
     - Check the connection to Lente, the enrollment and the license.  While Lente can't be reached this is only
       shown on the Prism
   * - `clock`
     - The clock of a Prism differs from that of its Lente by more than 1 minute, `Warn`, or 10 minutes,
       `Error`.  Its results get the wrong time
     - Set the clock, and turn on the time synchronization (NTP) of both computers
   * - `memory`
     - 90% or more of the memory of a Prism is used for 5 minutes, `Warn`
     - Close other programs, or add memory
   * - `cpu_temperature`
     - The CPU of a Prism is at 90 °C or more for 5 minutes, `Warn`.  A computer without a sensor is not checked
     - Clean the fan and the air vents
   * - `database`
     - A Lente can't use its results database for more than 5 minutes, `Error`.  The results stay staged
     - Check that the database runs, and its settings
   * - `auto_sync_scripts`
     - Never, it shows if new scripts are installed automatically on that computer, `on` or `off`.  The root Lente
       does not have it
     - Nothing, or change the setting
