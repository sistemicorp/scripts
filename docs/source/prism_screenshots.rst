Screenshots
###########

Home
****

Home shows the license operator, or that there is no valid license, the Prism and scripts versions,
and the Prism host name and IP.  Use these to check a setup when communications fail.
It also shows the :doc:`jigs <_jigs>` of the station, if your scripts use them.

.. image:: static/Screenshot_title_01.png


Scan Traveller page
*******************
After the User has logged in, they may scan a traveller to configure Prism testing, or
use the Test Configuration page to access scripts manually.


.. image:: static/Screenshot_prism_scan_traveller.png


Test Configuration page
***********************

Simple (No Variables) Script
============================

* Pull down selections allow the user to pick the script group, and then which script in that group to run
* The script is shown on the left.  The script cannot be modified with this `Prism` view
* The script is a JSON format text file, with the exception that lines beginning with `//` are comment lines
* This script example has no user configurable variables

.. image:: static/Screenshot_test_config_01.png

Variables Script
================

* This script is an example of a script with user configurable variables
* On the right side, there are (red) fields which need to be filled in
* The fields are validated by pattern checking

  * fields can be text input
  * fields can be pull down selections

.. image:: static/Screenshot_test_config_02.png

Test Portal
***********

* For the supervisor and the test developer, the operator looks at the jig, see the
  :doc:`Test Portal Guide <test_portal_guide>`
* The result after 4 channels of the demo script have finished
* For each channel a log table is shown
* Historical stats of your testing are shown in the plot on the left

.. image:: static/Screenshot_test_01.png

