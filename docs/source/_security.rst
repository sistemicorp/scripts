Security
########

Production security is important.  Sistemi Lente/Prism have features and suggestions to improve security.

When setting up a new deployment for the first time it is recommended that security features be disabled
until the system is operating correctly and only then able encryption and other security features.

Settings.json
=============

Most of the security of the system is set by the :doc:`Lente Settings <lente_settings>`, and by the
:doc:`Prism Settings <prism_settings>` that an Admin sets in Lente.

Each Prism and Lente has its own `settings.json`, made when the computer is installed.

The file has the `site_key` and passwords.  It is not in the git repo, don't add it, and it is not sent between
Lente and Prism computers.

A Prism does not need the Lente settings, such as the database password, so leave them out there.

The settings that a Prism gets from Lente are signed with the `site_key`, also without HTTPS, and Prism refuses them if
they were changed on the way.  Only an Admin of Lente can change them, and Lente records each change, also of its own
settings.


Manifest Checking
=================

Turn it on for Prism with `Check that scripts were not changed` in the :doc:`Prism Settings <prism_settings>`, and for
Lente with the setting of the same name in the :doc:`Lente Settings <lente_settings>`.

The Manifest (file) is created by Lente to ensure the integrity of all the scripts and supporting files.
The manifest is a list of files and corresponding hashes, which Prism will use to validate there are no
changes to the files it will use to test.  The Manifest file itself is encrypted with the `site_key`
and cannot be viewed.

Only the Lente that is marked as `root_authority` in `settings.json` will create the Manifest.  All other
Lente's will pass along the Manifest.

Manifest checking needs a valid license file.  Without a license the check always passes.

Prism checks the Manifest at startup, after a script sync, and each time a script is validated or
loaded.  A Lente that is not `root_authority` checks it before it syncs scripts to its stations.

The check fails if,

* the Manifest cannot be read, for example the `site_key` is different from the root Lente's
* a file in the Manifest has changed
* a file in the Manifest is missing

When the check fails a `manifest failed` notice is shown, and the station log names the file.
Prism will not load a script while the check fails, and a Lente will not sync scripts.

Files that are not in the Manifest do not fail the check.  Scripts and drivers can create files
under `./public/prism` while running, for example a driver's working folder.  The next script sync
removes these files, because each station replaces its whole `./public/prism` folder.

If some files need to be excluded from Manifest checking, create `./public/prism/manifest.exclude` and list
the path names of the files to be excluded, for example,

::

    # comments are allowed, startswith #
    public/prism/scripts/example/prod_v0/prod_0.scr

Files excluded from the Manifest are still sent to stations.  To keep files out of the scripts
package entirely, see `Script Sync Exclusions`_.


Script Sync Exclusions
======================

When Lente synchronizes scripts to stations, it packages everything under `./public/prism`, plus
`public/VERSION`, `public/openssl_req.cnf`, the scripts `prism.sh`, `lente.sh` and `install.sh`, and the
license file.  Each station replaces its
whole `./public/prism` folder with the package.  Python cache files (`*.pyc`, `__pycache__`) are never included.

To keep other files or folders out of the package, create `./public/prism/scripts_zip.exclude` and
list glob patterns, relative to `./public/prism`, one per line.  A pattern that names a folder
excludes everything below it.  Excluded files are also left out of the Manifest.

::

    # comments are allowed, startswith #
    drivers/my_driver/vendor_tool
    scripts/*/temp/*

As a safeguard, Lente will not create a package larger than `Largest scripts package` in the
:doc:`Lente Settings <lente_settings>` (default 100 MB, uncompressed).  If the limit is exceeded, the sync fails and
the Lente log
names the file that crossed the limit.



Prism/Lente Files
=================

Prism/Lente "programs" are access via a browser.  Technically, the user could be on a different computer
and accessing Prism/Lente remotely. Remote access is common for Lente, and not common for Prism.

Because Prism/Lente are accessed via the browser, a Ubuntu (operator) account need only provide the Chrome
browser and access to `localhost` (127.0.0.1:6590).  One could create a boot script for the operator to run Chrome
automatically and point to Prism.

All the files that Prism/Lente use should be in another Ubuntu account, and not accessible by other accounts.
If the account home directory is encrypted, and/or the whole hard drive is encrypted, then the files are
protected.


Lente
=====

It is assumed that Lente are "physically secure", which means physical access to the computers is
restricted in some way, for example, locked in a secure room.  When Lente shares the computer of a Prism this is
not so, see :ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.

The following are further suggestions to improve security,

* encrypt the hard disk by the OS
* strong admin password
* use Account Roles for users
* Lente accepts connections on port 6595, stations and browsers connect to it.  Lente never connects
  to a station.  If OPC UA is enabled it uses 4841.  Postgres (5432) only needs to be reachable from
  the Lente computer.


Prism
=====

Prism stations are considered insecure.  Presumably anyone on the production floor can access a Prism.
Often login names and passwords are common to a group of people, or shared among them to access the computer.

The following are further suggestions to improve security,

* encrypt the hard disk by the OS
* strong admin password
* set a unique `site_key`, see :doc:`settings.json <settings_json>`
* enable result encryption, `Encrypt the results` in the :doc:`Prism Settings <prism_settings>`
* regularly purge the backups from the disk, (or keep no copy of the results, not recommended)
* use Account Roles for users
* A Ubuntu Operator account could launch Chrome in kiosk mode and launch the Prism URL
* Prism only connects out to Lente (port 6595).  Port 6590 is the Prism browser UI, so it only needs
  to be reachable from where operators use Prism, usually just `localhost`.  If OPC UA is enabled
  it uses 4840.
* If nobody uses Prism from another computer, turn on `Only this computer can open the Prism pages` in the
  :doc:`Prism Settings <prism_settings>`.  Port 6590 is then closed to the network, without a firewall.


Postgres DB
===========

* Change the default password!

  * Also remember to use the same password in :doc:`settings.json <settings_json>`.


.. _https:

HTTPS and SSL Certificates
==========================

Prism/Lente are not public domain servers and are considered private
internal servers.  Therefore we can avoid cost and complexity by using our own generated/signed keys.
These keys will still be using the same TLS protocol over the connection and are therefore just as secure.

However, since the (Chrome) browser is not able to authenticate the self signed keys/certificate it
will indicate that the connection is "untrusted" and will prompt the user to validate the connection.

With HTTPS the connection between Prism/Lente is now encrypted.  A Lente and the Prism stations
directly below it use the same certificate, and a station only connects to a computer that presents
that certificate, so a computer without this `cert.pem`/`key.pem` can't stand in for Lente or
a Prism station.

Lente only accepts requests from stations that an admin has enrolled, see
:ref:`Station Enrolment <station-enrolment>`.

On deployed Prism/Lente computers the user account is presumed to be secure.  The Ubuntu filesystem should
be encrypted, and the user account that hosts the files for Prism/Lente should be password protected.  Operator
accounts do not need access to the Prism/Lente files. See :ref:`Ubuntu File System <deployment-ubuntu-filesystem>`.

The same certificate and key files can be used to secure the OPC-UA server.

`install.sh` makes the certificate and key when it installs a Lente with HTTPS.  To generate them by hand,
use the following commands.  Update `public/openssl_req.cnf` with organization information, if desired.
Prism/Lente use `public/cert.pem` and `public/key.pem`.

::

    ~/git/scripts/public$ openssl req -x509 -newkey rsa:4096 -nodes -out cert.pem -keyout key.pem -days 3650 -config openssl_req.cnf

    ~/git/scripts/public$ ls -al
    total 84
    drwxrwxr-x 6 martin martin  4096 Jun 10 09:42 ./
    drwxrwxr-x 7 martin martin  4096 Jun 10 09:06 ../
    -rw-rw-r-- 1 martin martin  1968 Jun 10 09:42 cert.pem              <-- created
    -rw------- 1 martin martin  3272 Jun 10 09:41 key.pem               <-- created
    -rwxrwxr-x 1 martin martin  2954 May 28 11:35 lente.sh*
    drwxr-xr-x 2 root   root    4096 Jun  4 15:32 log/
    drwxrwxr-x 4 martin martin  4096 Jun 10 09:13 prism/
    -rwxrwxr-x 1 martin martin  4409 May 28 11:35 prism.sh*
    drwxr-xr-x 5 root   root    4096 May 29 16:11 result/
    -rw-rw-r-- 1 martin martin  1646 Jun 10 09:06 settings.json
    drwxr-xr-x 2 root   root    4096 May 29 16:18 traveller/
    -rw-r--r-- 1 root   root   28672 May 28 11:37 users.sqlite
    -rw-rw-r-- 1 martin martin   121 Jun 10 09:06 VERSION


* Generate the cert/key files once for each Lente.  Keep `key.pem` private, like `site_key`.
* A new Prism gets both from its Lente, `key.pem` only after it is enrolled.  Don't copy `key.pem` to a
  station yourself.  A Lente below another Lente has its own certificate.
* If you make new files on Lente, copy the new `cert.pem` to each Prism, delete its `key.pem`, and start
  Prism again.
* Set `use_https` in the :doc:`settings.json <settings_json>` of Lente and of each Prism to enable HTTPS.
  With `use_https` on, Lente does not start if `cert.pem` or `key.pem` is missing.  Prism needs
  `cert.pem`.
* An upstream Lente (`result_server_url`) is not checked against the site certificate.  Over HTTPS
  it needs a certificate signed by a public certificate authority, for example from Let's Encrypt.
* In the browser, connect over HTTPs,

  * for Prism use `https://127.0.0.1:6590`
  * for Lente use `https://127.0.0.1:6595`

* Prism/Lente docker images will have to be restarted to use HTTPS.
