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

.. _deployment-new-prism:

* Prism

  * Install Ubuntu and Docker per :ref:`Prism Full Install <prism-full-install>` (Requirements
    section only).  Git and a clone of the scripts repo are not needed.
  * Make a folder for the Prism files, this becomes Prism's `public` folder::

        mkdir -p ~/prism/public
        cd ~/prism/public

  * Get the Prism helper script `prism.sh` from Lente.  This works on networks without internet
    access, replace `192.168.0.10` with the IP address of your Lente::

        curl -O http://192.168.0.10:6595/prism.sh
        chmod +x prism.sh

  * Copy in the `settings.json` for this station, see `settings.json` details below.
    The file must be supplied, Prism does not start without it.

    * `site_key` must be the same as on Lente.

  * Get the Prism Docker image (needs internet access, or load the image from a file with
    `docker load`)::

        docker pull sistemicorp/prismng

  * Enrol the station with its Lente.  This shows the name of the station and asks for a code,
    see :ref:`Station Enrolment <station-enrolment>`.  The script must be run from the `public`
    folder, because that folder is mounted into the Prism container.  The ``--server`` flag is the
    IP address of the Lente this Prism reports to::

        ./prism.sh --server=192.168.0.10 enroll

  * Start Prism, also from the `public` folder.  Use ``--restart=always`` so Prism starts every time
    the computer is turned on::

        ./prism.sh --server=192.168.0.10 --restart=always start

  * On its first start Prism downloads the scripts package from Lente, installs it into
    `public/prism`, and then starts as usual.  After that Lente keeps the scripts up to date,
    see `auto_sync_scripts` below.

    * If the download fails, Prism logs the reason in `public/log/prism.log`, also shown by
      `docker logs prism`, and exits.  Usual causes are Lente not reachable, a station
      that is not enrolled or is refused by Lente, or a `site_key` that does not match Lente
      (decrypt failed).  Fix it and start Prism again.

  * For a Prism without a Lente, git clone your scripts repo and start Prism from its
    `public` folder with `--server=none`, as in the :ref:`Prism Full Install <prism-full-install>`.

* Lente

  * install "full" per :ref:`Lente Full Install <lente-full-install>` HOWEVER,
    change the git source to be your repo.
  * Use Lente Station management to push your repo to downstream Prism (and/or
    Lente) computers.
  * Lente serves `public/prism.sh` at `http://<lente>:6595/prism.sh`, for setting up new Prism
    stations.
  * use the helper script `public/lente.sh`, run from the `public` folder, with option
    `--restart=always` so that Lente will automatically start on every computer boot up::

        cd ~/git/scripts/public
        ./lente.sh --restart=always start

  * the Postgres container must also be set to restart, see :ref:`Postgres <lente-demo-postgres>`.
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
  * Pick the station, or type a new name.  It must be exactly the name the station reports,
    including capitals, for example `station1 Prism` for a computer named `station1`.
  * Pick the type: Prism, Browser or Lente.
  * Copy the code.  It is shown once, works once and lasts 1 hour.

* Enter the code on the station

  * A downstream Lente has `Upstream Lente` in its own `Station Manager`, when `result_server_url`
    is set.  It shows the name to use for the code.
  * On a Prism run `prism.sh` with `enroll`, from its `public` folder, with the same ``--server``,
    ``--hostname`` and ``-n`` as for ``start``.  It shows the name to use for the code, and asks for the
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
* Back up `public/stations.sqlite` and `public/.env` of each Lente.  Without `stations.sqlite`
  every station must enrol again.  Treat both files as private.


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
    :ref:`Prism Full Install <prism-full-install>`
  * Google Chrome, with a bookmark to `http://127.0.0.1:6590` for the operator
  * no git or Python is needed, unless scripts are developed on this computer

* Prism

  * a `public` folder, for example `~/prism/public`, with `prism.sh` from Lente and this
    station's `settings.json`.  `site_key` is the same as on Lente, `"demo": false`, and `auto_sync_scripts` is set as you want.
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
  * the scripts version on the Prism matches Lente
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

  * examples and drivers that are not used are deleted from the fork
  * a `deploy` folder at the top of the repo, outside `public`, with a template `settings.json`
    for the Lente and for the Prism stations.  The real passwords and `site_key` are filled in
    when a computer is installed, and are not committed.

* Computers

  * one root Lente (`"root_authority": true`) on the production LAN, running from a clone of the
    private fork, with `git_pull_watcher.sh` so an admin can update the scripts from the
    `Station Manager`
  * one Prism per jig type, BLT on a :doc:`BOND <prism_bond>` Bed of Nails jig with a
    programmer, FAT with a label printer, each set up with the
    :ref:`Prism Computer Checklist <prism-computer-setup>`
  * `auto_sync_scripts` on, so a new scripts version reaches the stations without visiting them

* Releasing a script change

  #. develop and check the change with `prism_dev.py` and `--lint`
  #. commit, tag a release if wanted, and push to the private fork
  #. press `git pull` on the Lente `Station Manager`.  Lente syncs each station as soon as no
     user is logged in to it.


.. _deploy-settings-file:


Settings.JSON File
******************

* Each Lente/Prism computer will have its own (local) settings file.

  * When setting up a new Prism/Lente instance, this file must be manually edited or
    copied from a reference source to reflect this instances configuration.
  * In practice, most Prism computers can use the same file, and therefore the file
    should be stored in a separate place and used as a source when new Prism computers
    are added to the deployment.
  * The `settings.json` in your scripts repo should only be an example.  Do not commit the
    real deployment passwords to your repo.


* This file is NOT propagated within the deployment by Lente.
* This file contains passwords in plain text so it should be handled appropriately.
* `site_key` must be set, and must be the same on every computer in the deployment.  It encrypts
  the scripts package, the manifest, travellers and results.  It must be at least 16
  characters, and the demo value only works with `"demo": true`.  Generate a key with `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`.
* `max_runners` is the number of scripts that can be loaded at the same time, each in its own
  test portal.  The default is 1.  Set it above 1 only when Lente and the scripts package
  support it.
* `rest_api_token` turns on the REST API of a Prism, which is off by default, see
  :ref:`prism_drivers:rest`.  Set it only on stations that need it.
* To check `site_key`, each Prism/Lente logs a `site_key fingerprint` at startup, which is the same
  on every computer when the keys match.  The fingerprint does not reveal the key.  The Lente
  Station Manager `Site Key` column shows `Mismatch` or `Not set` in red, and a station with a
  different key shows a `site_key does not match Lente` notice.


::

        // This file is NOT propagated by Lente to Prism stations.
        // For each Prism/Lente install, this file should be modified as required.
        // See https://sistemicorp.github.io/scripts/build/html/_deployment.html#settings-json-file
        {
          // turn on demo mode.  Creates test user accounts, ...
          // remove line, or set to false to disable demo mode
          "demo": true,

          // Number of test scripts that can be loaded at the same time, default 1
          // - each script needs its own hardware, see the Drivers page, Hardware in Use
          "max_runners": 1,

          // On startup optionally specify to load a traveller
          //"load_traveller": "public/traveller/traveller_TZ6T.pdf",
          //"load_user": "operator@here.com",

          // Site key, must be the same on every Prism/Lente in the deployment
          // - encrypts the scripts package, manifest, travellers and results
          // - the demo value only works with "demo": true, generate a real one with
          //   python3 -c "import secrets; print(secrets.token_urlsafe(24))"
          "site_key": "demo-site-key-change-me",

          // Result JSON file encryption, uses site_key
          // - a valid license file is required to encrypt results
          "result_encrypt": false,

          // By default results that are sent to Lente are backed up
          // locally, to disable this backup uncomment
          //"result_bkup_dir": null,

          // Result JSON files be backed up as encrypted, <true|false>,
          // If the results were not encrypted by Prism, they won't be ecrypted by Lente
          "results_bkup_encrypted": false,

          // Use https secure transport, requires public/cert.pem and public/key.pem files
          // For Lente & Prism stations, all must be configured the same,
          // with the same cert.pem/key.pem on every station
          "use_https": false,

          // REST API, lets a program on the LAN start scripts that use the rest driver
          // - off unless this token is set, at least 16 characters, clients send it with each request
          // - a different value than the other passwords, generate one with
          //   python3 -c "import secrets; print(secrets.token_urlsafe(24))"
          //"rest_api_token": "",

          // Manifest (enable/disable) checking
          // Validates "public/prism" contents (sent by Lente)
          // create manifest.exclude to list file exclusions
          "manifest_check": false,

          // network interface to use, used by VPNs
          //"net_iface": "tun0",

          // Send log files on startup for diagnostic purposes
          "send_logs_on_startup": true,

          // Health checks
          // Levels: Warn, Error, Critical (case insensitive)
          // "Warn" and "Error" only appear in the notification log
          // "Critical" additionally prevents new test sessions from starting on Prism,
          // and Lente refuses result uploads
          // First rule that matches for each health check is reported
          "health_checks": {
            "disk_space": {
              "enable": true,
              "rules": [
                // free format: <value> [MB|GB|%]
                {"free": "10%",    "level": "Critical"},
                {"free": "100 MB", "level": "Error"},
                {"free": "200 MB", "level": "Warn"}
              ]
            }
          },

          // OPCUA Configuration
          "opcua_server": {
            "enable": false,
            "security_policies":[
              "NoSecurity",
              "Basic256Sha256_Sign",
              "Basic256Sha256_SignAndEncrypt"
            ],
            "certificates": {
              "enable": false,
              // "path": "public",
              // "certificate_file": "cert.pem",
              // "private_key_file": "key.pem",
            }
          },

          // automatically sync public (scripts) folder
          // Lente: will sync all downstream clients
          // Prism: will sync with upstream Lente
          "auto_sync_scripts": true,

          // ------------------------------------------------------------------
          // Below are only used by Lente and can be removed for Prism stations

          // Enter IP Address:port, example "http://35.123.432.190:6595"
          // Use null to disable upstream sending.
          // Enrol this Lente with the upstream Lente in its Station Manager.
          "result_server_url": null,

          // This Lente computer is pyramid root and creates manifest
          "root_authority": true,

          // maximum size (MB, uncompressed) of the scripts package sent to stations,
          // see public/prism/scripts_zip.exclude to exclude files
          //"scripts_zip_max_mb": 100,

          // maximum size (MB) of one upload of results from a station, a station sends up to 10
          // results at a time.  Larger uploads are refused and stay on the station
          //"upload_max_mb": 20,

          // maximum number of stations on record that are only known from downstream Lentes.  When it
          // is reached their new stations are not listed, remove offline stations in the Station
          // Manager to make room
          //"max_stations": 50,

          "postgres": {
            // resultbasekeysv1 is the name of the dB and cannot be changed
            "resultbasekeysv1": {
              // !! Change "pw" to a real password for a real deployment,
              // !! This user/pw must match your postgres deployment too,
              "user": "postgres",
              "pw": "qwerty",
              // ip address of the postgres database, use `127.0.0.1` if locahost
              "ip": "127.0.0.1"
            }
          }
        }



For Prism stations, a number of items can be removed per the comments, which will make
the file smaller and easier to manage.

* see :ref:`HTTPS <https>` for creating necessary files if using HTTPS feature
* `health_checks` applies to Prism and Lente, see :ref:`Health Checks <health-checks>`.
  `results_bkup_encrypted` is used by Lente only
* On Prism, `result_server_url` is always set from the `--server` flag of `prism.sh`
* `auto_sync_scripts` also applies to Prism stations, keep it in the Prism file.  When it is
  `true` on a Prism, its Lente installs new scripts on it automatically.
* `send_logs_on_startup` applies to Prism and Lente.  When `true`, the station's log files are sent
  each time it starts, the same as pressing `Send Logs` in the `Admin` menu.  This is useful for
  remote diagnostics.

  * The logs are sent as a result record, and are found in Lente `Result Search` under the script
    name `PRISMSENDLOG_startup` or `LENTESENDLOG_startup` (`..._ui` when sent from `Send Logs`).
    The station's computer name is in the `location` field.
  * The three newest log files are sent: the current one and its two newest rotated copies.
    Older copies stay on the station.
  * Log files larger than 1 MB are skipped, and an error notice names each skipped file.


Other Settings
==============

These optional settings are not in the example file, the defaults are shown.

::

    // seconds without activity before a logged in user is no longer reported as active,
    // an active user blocks Sync Users and Sync Script to that station (Prism and Lente)
    // - the user must then log in again, use 0 to disable
    // - Prism: time does not count while a test is running, it starts when the test ends
    "session_inactive_timeout_s": 600,

    // hours before a browser login expires and the user must log in again (Prism and Lente)
    "browser_credentials_timeout_h": 168,

    // Prism only: Test Portal throughput chart, seconds per bar and number of bars
    "result_stats_time_bucket": 600,
    "result_stats_max_buckets": 20


As noted in the comments of the settings file, this file is NOT deployed as part of the
scripts synchronization that Lente does through station management.  The settings file is
to be configured for each computer (Lente or Prism) in the deployment.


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
  or ``-n`` in `prism.sh`, it is that name, for example `eol-012` for ``-n 2`` on `eol-01`.
* `*` and `?` are wildcards, and case is ignored.  With names such as `line1-01` and `line1-02`, a new
  station needs no change to the file, see :ref:`Prism Computer Names <prism-computer-names>`.
* A computer can be listed for more than one jig.
* A computer that is not in the file lists all scripts, for example an office computer that makes
  travellers.  The Home page shows the jigs of the computer, or that it is not in the file.
* A script without `jigs` is listed on every computer.
* A traveller for another jig is refused, and Prism shows which jig it needs.  Headless mode refuses
  the script too, so give it the same ``--hostname`` as the Prism GUI.
* Prism reads the file when it lists or loads a script, no restart is needed.
* An older Prism ignores `jigs`, update the stations first.

This helps the user pick the right script, it is not a security feature.


Prism/Lente Docker Images
*************************

On computers that are deployed, you will want the Docker images to run (and restart)
every time the computer boots up.

The helper scripts to start Prism/Lente (see :ref:`Helpers <system-helper-docker>`),
have a `restart=always` option that should be used.  Once that is done, Prism/Lente will forever
startup.

By default the helper scripts use the `latest` image from Docker Hub.  To hold a deployment at a
version, pass the image with its tag using `--image=` (or `-i`), and use the same tag on every
`update` and `start`.  Leaving it off any of these commands goes back to `latest`::

    ./lente.sh --image=sistemicorp/lente:v0.8.21 update
    ./lente.sh --image=sistemicorp/lente:v0.8.21 --restart=always start

    ./prism.sh --image=sistemicorp/prismng:<tag> update
    ./prism.sh --image=sistemicorp/prismng:<tag> --server=192.168.0.10 --restart=always start

The available tags are listed on Docker Hub.  Both helper scripts also take these flags:

* `-n <number>`, instance number, appended to the container name and hostname, for example
  `-n 2` runs container `lente2`.  Use the same number for `update` and `stop`.
* `-b`, use the Docker bridge network instead of the host network.
* `-v`, Lente only, start Lente with verbose logging.

Run `./lente.sh --help` or `./prism.sh --help` for the full list.


.. _lente-git-pull:

Lente Git Pull
**************

The root Lente (`"root_authority": true`) can update its scripts from GitHub with the `git pull`
button on the `Station Manager` page.  The button is shown to ADMIN users only.  With
`auto_sync_scripts` on, Lente then syncs the new scripts to its stations, see
:ref:`settings.json <deploy-settings-file>`.

Lente runs in a Docker container that has no git access, so the pull is done on the host computer
by the helper script `public/git_pull_watcher.sh`.  The button creates the file
`public/.git_trigger`, the watcher sees it and runs `git pull` in your scripts repo.  The
`public` folder is shared with the container by `lente.sh`, so no extra Docker setup is needed.

* Lente refuses the pull if the watcher is not running, and refuses Sync Script while a pull is
  in progress.
* While a pull is in progress, a spinner and `git pull in progress...` are shown next to the
  button.  When the pull is done, a notice shows the result, for example `Already up to date.`,
  the files changed, or the git error.  The last result and its time stay next to the button.
* If the watcher gives no result within 5 minutes, a notice asks you to check the log.  The full
  git output of each pull is in `public/.git_pull.log` on the Lente host.

Setup, done once on the Lente host.  The full steps, with commands and troubleshooting, are in
the comments at the top of `public/git_pull_watcher.sh`.

* The scripts repo remote must use SSH (`git@github.com:OWNER/REPO.git`), check with
  `git remote -v`.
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


.. _health-checks:

Health Checks
*************

When enabled/specified in `settings.json` (see example above) Prism and Lente perform health checks.
Each check result is shown in the notification log, at the severity of the first rule that fails.

The `disk_space` check compares the free disk space against each rule, in order.  Prism checks
the disk of its result backup folder, Lente checks the disk of its result stage folder, where
results from the stations arrive.

* Prism runs the checks on boot up, when the test configuration changes, and with every ping to
  Lente.  When the severity is `Critical` Prism does not allow testing to begin.
* Lente runs the checks on boot up and every 60 seconds.  When the severity is `Critical` Lente
  refuses result uploads.  The stations keep the results staged and send them again once the
  disk space is fixed, so no results are lost.
* Prism and Lente report their health in the ping to their Lente, and the `Station Manager`
  `Health` column shows it.  `Warn` is shown in yellow, `Error` and `Critical` in red.
