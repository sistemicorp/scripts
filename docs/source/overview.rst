What is Prism/Lente?
####################

If you make an electronic product, every unit must be tested before it ships.  The tests
themselves are specific to your product, but the system around them is not: a program that runs
the tests, a results database, a dashboard, user accounts, version control and deployment.  Building
that system can take as much work as the product.

Prism/Lente is that system.  You write the tests, in Python, and it does the rest.

The Two Programs
****************

* **Prism** runs on the computer at each test station.  It is connected to your test jig, runs your
  tests, and shows the operator pass or fail on the jig's lights or display.  Its
  :doc:`Test Portal <test_portal_guide>` page shows the supervisor every measurement as it happens.
* **Lente** is the server.  It collects the results of every Prism in a Postgres database, shows
  yield and failures on a dashboard, and sends your test scripts and users to the stations.

Both are used in a web browser, and run as Docker containers.

If Lente or the network is down, testing continues.  Prism keeps the results, and sends them when
Lente is back.


How a Test Works
****************

.. image:: static/Screenshot_teensy4_1.png
   :alt: Script, drivers and test code on Prism, results to Lente

#. The operator scans a :doc:`Traveller <prism_travellers>`, a printed bar code that selects the
   test and its settings, so there is nothing to type.
#. Prism loads the **script**, a readable text file with the list of tests and their limits.
   A limit can be changed there, without changing code.
#. Each test in the script runs a function in your **Python test code**, which uses **drivers** to
   control the jig and the test equipment.
#. The jig shows the operator pass or fail.  Prism shows the reason in the Test Portal, for the
   supervisor, and saves every measurement in a result record.
#. Lente stores the record in the database, where you can search it, chart it, or read it with SQL.


What You Get
************

* Several jigs tested at the same time from one computer, which can share expensive test equipment
* Dashboards for throughput and yield, the most common failures, and test time
* A documented :doc:`database <_database>`, and :doc:`traceability <_traceability>` by serial number,
  lot, firmware version and test version
* User accounts with roles, so operators can only run tests
* Scripts under version control in your own Git repo, sent to the stations by Lente
* One production line, or several factories that report to a central Lente, see
  :doc:`System <_system>`
* Integration with an :doc:`MES <_mes_integration>` over OPC-UA
* Tests without the GUI, for example in CI, see :doc:`Headless Mode <prism_headless>`


What Is Yours, What Is Ours
***************************

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Sistemi supplies
     - You supply
   * - Prism and Lente, as Docker images
     - The computers, and a wired network
   * - The `scripts` repo: examples, drivers, and tools for test development
     - Your scripts and Python test code, in your own copy of the repo
   * - :doc:`BOND <prism_bond>`, an open source test board that can be the base of your jig
     - The test jig for your product, see :doc:`Test Jigs <_jigs>`
   * - This documentation, and the :doc:`Prism Assistant <_assistant>` for your AI assistant
     - Your test equipment, if you need it

Your results are stored in your own database, on your own computers or in your cloud account.


What You Need
*************

* A PC with Ubuntu 24.04 for each test station and for Lente, see
  :ref:`System Requirements <_deployment:System Requirements>`.  To try it, or with one test station,
  :ref:`one PC runs both <prism-lente-one-computer>`.
* Someone who can write Python, for the tests
* Someone who can design a jig, or adapt one, for your product

For licensing and support contact info@sistemi.ca.


Next
****

:doc:`Try It <try_it>` on your own computer.
