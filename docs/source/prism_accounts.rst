Accounts
########

Prism has the concept of Users and Roles.

The User logged in and performing tests will be noted in the Result JSON.

You may decide on one global operator User, or a User for each individual.

Users
*****

Users should be added to the system, rather than using the Admin account.

Users are identified by a unique login name, for example `operator1` or an email address.  It has 3 to 64 letters,
digits or ``. _ + - @``, and upper and lower case are the same.

Users are added by an Admin user in Account Management.

A User account must be set `Active` in order to login.

Only one User can be logged in to Prism at a time.

Logging out exits the Script Runner.  If channels are still testing, the tests finish first, then
the Script Runner exits, unless a User logs in before then.  A User logged out for being idle
leaves the Script Runner loaded.

A User is logged out after 10 minutes without activity.  This time does not count while a test is
running, it starts when the test ends.  To change it see `Seconds without activity before logout` in
:doc:`Prism Settings <prism_settings>`.

Closing the browser (every Prism page) logs the User out a few seconds later.  This aborts any
running tests and exits the Script Runner.

If a User is logged in from another browser, the login page names them and offers
`Log them out and continue`.  This also aborts any running tests and exits the Script Runner.

After many failed logins Prism refuses more of them for up to 10 minutes.  A browser that logged in to the
account before has its own limit, so other people can't lock a User out.

When the password of a User changes, also when Lente sends a new one, the User must log in again with the new password.
The browser where Users change their own password stays logged in.


Roles
*****

The following roles are defined,

::

    ADMIN       Administrator, rights to do anything
    OPERATOR    Operator
    CONFIGMAN   Configuration Management
    DEVELOPER   Developer
    Sync Users  Lente sends the User to its stations.  Stored as SERVERSYNC


The `ACCOUNT` role is shown in Account Management but is not used, accounts are managed by Admin users.



Admin
=====

The Admin(istrator) role has access to all system functions and menus.

In general it's good practice to have two Users with Admin role.

Operator
========

Prism ONLY

Basic role for operating Prism.

Operator allows the User to scan a traveller and run tests.
The User **cannot** use `Test Configuration` page.

ConfigMan
=========

Prism ONLY

Allows the User to use the `Test Configuration` page, which allows the user to pick which
script to run, and fill in any parameters for the script, and also to be able to create
a Traveller.

Developer
=========

Same as Administrator, except without access to the account management and Lente pages.

Sync Users
==========

A User with this setting means their profile is controlled from Lente.  You
may edit the user here on Prism, but if Users are sync'd from Lente, your changes
will be overridden by the profile on Lente within a minute or so.  This includes a password that is changed on Prism.

All changes to this User should be made on Lente.

Lente sends these Users to the stations by itself after each change.  A running test ends first.  See
:ref:`Sync Users <sync-users>` of Lente.

