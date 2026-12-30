.. _welcome-to-sistemi-s-lente-prism-documentation:

Sistemi Lente/Prism
===================

Prism and Lente are a production test system for electronics.  You write the tests for your
product in Python.  Prism runs them on the production floor, and Lente collects the results and
shows them on a dashboard.

.. image:: static/Screenshot_lente_throughput.png
   :alt: Lente Result Analytics, throughput and yield

**AI can do most of the heavy lifting.**  With the :doc:`Prism Assistant <_assistant>`, an AI
assistant such as Claude Code can plan your PCBA tests, write and lint the test scripts and Python
code, and help you run them in CI.  You review the work and try it on your hardware.

New here?  Read :doc:`What is Prism/Lente? <overview>`, then :doc:`try it <try_it>` on your own
computer, no test hardware is needed.


Start Here
----------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - You want to
     - Read
   * - Decide if Prism/Lente fits
     - :doc:`What is Prism/Lente? <overview>`, :doc:`Try It <try_it>`, :doc:`System <_system>`
   * - Install and look after the computers
     - :doc:`Installation Guide <install_guide>`, :doc:`Deployment <_deployment>`,
       :doc:`Security <_security>`,
       :doc:`Prism Settings <prism_settings>`, :doc:`Lente Settings <lente_settings>`,
       :doc:`settings.json <settings_json>`,
       :ref:`Prism Computer Names <prism-computer-names>`,
       :ref:`IP Addressing <_prodplan:IP Addressing>`
   * - Run tests on the production floor
     - :doc:`Operator Guide <operator_guide>`
   * - Supervise the production floor
     - :doc:`Line Lead Guide <line_lead_guide>`, :doc:`Test Portal Guide <test_portal_guide>`,
       :doc:`Travellers <prism_travellers>`
   * - Write tests for your product
     - :doc:`Your First Test <first_test>`, :doc:`Scripts <prism_scripts>`,
       :doc:`Programs <prism_programs>`
   * - Get help from an AI assistant
     - :doc:`Prism Assistant <_assistant>`, how to install and run it, for writing tests, deployment and
       upgrades

Questions?  Email info@sistemi.ca.


.. toctree::
   :hidden:
   :caption: Overview

   overview
   try_it
   prism_main
   lente_main
   Prism Screenshots <prism_screenshots>
   Lente Screenshots <lente_screenshots>
   _system

.. toctree::
   :hidden:
   :caption: Install and Run

   install_guide
   _deployment
   prism_without_lente
   prism_settings
   lente_settings
   _security
   Lente in the Cloud <lente_cloud>
   MES Integration <_mes_integration>

.. toctree::
   :hidden:
   :caption: Production Floor

   operator_guide
   line_lead_guide
   test_portal_guide
   Prism Accounts <prism_accounts>
   Lente Accounts <lente_accounts>
   prism_travellers

.. toctree::
   :hidden:
   :caption: Test Development

   first_test
   prism_sw_arch
   _development
   prism_scripts
   prism_programs
   prism_drivers
   _prodplan
   _traceability
   _coverage
   _jigs
   prism_bond
   prism_headless
   prism_barcode_count
   _assistant

.. toctree::
   :hidden:
   :caption: Reference

   settings.json <settings_json>
   _database
   _version_history
