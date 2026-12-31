Accounts
########

Lente has the concept of Users and Roles.



Users
*****

Users should be added to the system, rather than using the Admin account.

Users are identified by a unique login name, for example `operator1` or an email address.

* It has 3 to 64 letters, digits or ``. _ + - @``, and starts with a letter or a digit.  Upper and lower case are
  the same.
* It can't be changed later, make a new account instead.

`Email` is where Lente sends its emails to.  It is optional, and several Users can have the same one.  If it is empty
Lente uses the login name, when that is an email address.  An active User with the role `ADMIN` or `EMAIL` needs an
address.

Users are added by an Admin user in Account Management.

A new User account must be set `Active` in order to login.


Roles
*****

The following roles are defined,

::

    ADMIN       Administrator, rights to do anything
    OPERATOR    Operator
    CONFIGMAN   Configuration Management
    DEVELOPER   Developer
    Sync Users  Lente sends the User to its stations.  Stored as SERVERSYNC
    DASHBOARD   Dashboard, read-only results viewer
    EMAIL       Email notifications, gets the summary of results and station health, and the product alerts


The `ACCOUNT` role is shown in Account Management but is not used, accounts are managed by Admin users.

The menu only lists the pages the User's roles can open.


Active
======

`Active` is not a Role.  It is a separate setting on the Account Management page.

Without `Active` set, the User cannot log into the system.

This allows you to disable a User without deleting their account.

Admin
=====

The Admin(istrator) role has access to all system functions and menus.

In general it's good practice to have two Users with Admin role.

Operator
========

PRISM ONLY

Basic role for operating Prism.

Operator allows the User to scan a traveller and run tests.
The User **cannot** use `Test Configuration` page.

ConfigMan
=========

PRISM ONLY

Allows the User to use the `Test Configuration` page, which allows the user to pick which
script to run, and fill in any parameters for the script, and also to be able to create
a Traveller.

Developer
=========

Allows the User to create a Traveller and to use the `Shutdown` page.
The User **cannot** use the `Station Manager` or `Account Management` pages.

.. _sync-users:

Sync Users
==========

A User with this setting means their profile is controlled from Lente.  You
may edit the user on a Prism station, but if Users are sync'd from Lente, your changes
will be overridden by the profile on Lente.

All changes to this User should be made on Lente.

Lente sends these Users to all its Prisms and downstream Lentes by itself.  There is nothing to press.

* A change, also of a password, is sent a few seconds after the last one.  Each station gets it with its next ping,
  normally within half a minute.
* A Prism that runs a test gets the change when the test ends.  A loaded script doesn't matter.  An offline station
  gets it when it is back.
* If a station can't save the accounts Lente tries again, first after a minute, then less often, up to 30 minutes.
* A User who is not `Active`, is deleted, or doesn't have this role any more can't log in to the stations after that.
  `Account Management` asks before such a change.
* A User who is logged in to a station is logged out when the account is disabled there, or gets a new password.  On
  Prism this also exits a loaded script.
* An account of the station itself with the same login name becomes the one of Lente, with its password and roles.
  Whoever is logged in with it is logged out once.  Other accounts of the station are not changed.
* A new Lente without an active User with this role sends nothing.  So a Lente that lost its accounts doesn't disable
  those of the stations.

`Account Management` shows under the table which stations have the accounts, and why the others wait.  The column
`Accounts` of the :ref:`Station Manager <lente_screenshots:Station Manager>` shows the same.

Dashboard
=========

LENTE ONLY

A read-only results viewer, for example a screen on the production floor that shows test
results as they come in.

A Dashboard User can open the Home, `Result Search` and `Result Analytics` pages.
Home shows them the yield summary and the stations table.
They cannot export CSV files, send logs, or open any other page.

A Dashboard User is not logged out when idle.
They still need to log in again when the browser login expires, after one week by default.

These limits only apply when Dashboard is the User's only role (`Sync Users` and `Email` aside).
If the User also has another role, for example Operator, that role's rights and idle logout apply.

Email
=====

LENTE ONLY

The User gets the email summary of the results and the health of the stations, at the `Email` of the
account.  An address gets one summary, also if several Users have it.  Admin Users get it without this role.  Email has to be set up first, see
:ref:`Email <email-notifications>`.

The role gives no rights, a User with only this role can't open any restricted page.

Lente does not send this role to other Lentes, each Lente has its own recipients.


.. _login-code:

Login Code for Admins
*********************

Lente can ask an Admin for a code after the password, and sends the code by email.  Then a stolen password
is not enough to log in.  Use it when Lente can be reached from outside your network.

#. Set up email, see :ref:`Email <email-notifications>`, and restart Lente
#. Each Admin logs in and presses `Send me a test email` in `Account Management`.  An Admin who doesn't get it
   can't log in after the next step
#. On the :doc:`Settings page <lente_settings>`, under `Accounts`, turn on `Admins need a code by email to log in`, and
   press `Save`.  Lente sends you a code, enter it.  This proves that you can still log in
#. Press `Restart`

* A code is valid for 10 minutes and 5 tries.
* On your own computer, tick `Don't ask for a code in this browser for 30 days`.  A new password, or an update
  of Lente, makes it ask again.
* A code you did not ask for means that someone else knows your password.  Change it.
* If an Admin account also has `Sync Users`, its password is on the stations too, and Prism does not ask for a
  code.  Better use another account on the stations.

**The code doesn't arrive.**  Check the spam folder.  If the mail server is down, an Admin who is still logged in can
turn the code off on the `Settings` page.  If nobody is, turn it off from a terminal on the Lente computer, see
:ref:`lente_settings:Command to Reset Settings`.


Changed Passwords
*****************

A new password logs the User out in all other browsers.


.. _forgotten-admin-password:

Forgotten Admin Password
************************

There is no "forgot password" link on the login page.

**Another Admin can log in.**  They open `Account Management`, select the account, and set a new password.
This also works for any other User who forgot their password.

**No Admin can log in.**  Set a new password from a terminal on the Lente computer, in the Ubuntu account
that has the Lente files::

    cd ~/git/scripts/public
    docker run --rm -it --entrypoint python -v $(pwd):/app/public sistemicorp/lente \
        -m web_app.common.add_admin --reset me@example.com

A Lente :ref:`behind the proxy <lente-proxy>` has a shorter command::

    cd ~/git/scripts/public/proxy
    ./proxy.sh admin --reset me@example.com

It asks for the new password, at least 12 characters.  Lente can keep running, and no results or accounts
are lost.

* Only approved people may have access to the Lente computer's Ubuntu account, as whoever has it can do this.
* The account must be an Admin.  It keeps its roles, and is made `Active`.
* If you don't know the login name of the Admin account, leave out `--reset` and use another email.  This adds a
  new Admin, who can see all accounts in `Account Management`.
* If Lente is held at a version, use that image, for example `sistemicorp/lente:v<version>`.
* If the account comes from an upstream Lente, set the password on that Lente.  A password set here is replaced
  within a minute or so, if the upstream Lente can be reached.
* After many failed logins Lente refuses more of them for up to 10 minutes, also with the new password.
* Don't delete `public/users.sqlite`, it has all the accounts.

For a Prism without a Lente, see :ref:`Forgotten Password <forgotten-prism-password>`.

Have two Users with the Admin role, then one can help the other.
