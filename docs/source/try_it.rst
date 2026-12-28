Try It
######

Run Prism and Lente on one computer, test a pretend product, and see your results on the
dashboard.  No test hardware or license is needed.

Before You Start
****************

You need a PC with

* Ubuntu 24.04, and internet access
* Google Chrome
* Git: `sudo apt install git`
* Docker, and your user in the `docker` group, see the Prism Demo
  :ref:`Requirements <prism_demo:Requirements>`

This demo uses simple passwords and is not secure.  Use it on a network you trust, and see the
:doc:`Installation Guide <install_guide>` for a real installation.


1. Start Lente
**************

Lente needs a Postgres database.  Start one, with its data in a folder of your home directory::

    mkdir -p ~/lente_postgres_data
    docker run --name lente_postgres -p 127.0.0.1:5432:5432 \
        -v ~/lente_postgres_data/datadir:/var/lib/postgresql/data \
        -e POSTGRES_PASSWORD=qwerty -d postgres:16

Get the Sistemi `scripts` repo, and start Lente from its `public` folder::

    mkdir -p ~/git
    cd ~/git
    git clone https://github.com/sistemicorp/scripts.git
    cd ~/git/scripts/public
    ./lente.sh start

Open http://127.0.0.1:6595 in Chrome.  Press `Login`, and use `admin@here.com` with the password
`password`.  The top of the page shows `dB Connected`.


2. Connect Prism to Lente
*************************

Prism gets its own folder, as it would on another computer.  It can't use the folder of Lente, see
:ref:`Prism and Lente on One Computer <prism-lente-one-computer>`.  It only needs two files::

    mkdir -p ~/prism/public
    cd ~/prism/public
    cp ~/git/scripts/public/prism.sh ~/git/scripts/public/settings.json .

Lente only accepts stations that you enrol.  Run::

    ./prism.sh --server=127.0.0.1 enroll

It shows the name of this station, for example `station1 Prism`, and waits for a code.

In Lente,

#. open `Station Manager`, and press `New Code` under `Station Credentials`
#. select the type `Prism`, enter the name of this computer, for example `station1`, and check that the
   window shows the same name as Prism.  Press `Create`
#. copy the code

.. image:: static/Screenshot_try_code.png
   :alt: Enrolment code in the Lente Station Manager

Enter the code where Prism is waiting.  It answers that the station is enrolled.


3. Run a Test
*************

Start Prism, from the same folder::

    ./prism.sh --server=127.0.0.1 start

On its first start Prism gets the test scripts from Lente, which takes a few seconds.

Open http://127.0.0.1:6590, and log in with the same user and password.  The top of the page shows
`Lente: connected`.

#. Open `Test Configuration` in the left menu
#. Select the group `example`, and the script `prod_0.scr`
#. Press `Validate`, then `Start Testing`.  The `Test Portal` opens in a new tab

.. image:: static/Screenshot_try_config.png
   :alt: Test Configuration with prod_0.scr validated

Press `START ALL`.  The test asks you to press a button, any one, and then to enter some text, any
text.  It passes after about 15 seconds.

Run it again, and this time don't press the button.  The test fails after 10 seconds, and shows
which test item failed.

.. image:: static/Screenshot_try_results.png
   :alt: Test Portal after a pass, and after a fail


4. See the Results in Lente
***************************

Go back to Lente.  `Home` shows your pass and fail counts, the yield, and your Prism in the list of
stations.

.. image:: static/Screenshot_try_lente_home.png
   :alt: Lente Home with the results of the demo

* `Result Analytics`, `Failure Pareto` shows which test item failed, and how often
* `Result Search` lists each result.  Select one to see every measurement

.. image:: static/Screenshot_try_pareto.png
   :alt: Failure Pareto with the failed test item

Without a license a Prism sends a limited number of results to Lente, which is enough for this
demo, and the `System Log` shows `not licensed`.  Results that are not sent stay on the Prism.


Stop
****

::

    cd ~/prism/public
    ./prism.sh stop
    cd ~/git/scripts/public
    ./lente.sh stop
    docker stop lente_postgres

`Error response from daemon: No such container` at the end of a stop is normal.

To continue later, start Postgres with `docker start lente_postgres`, then Lente and Prism as above.
The station stays enrolled, and the results are kept.


Next
****

* Write a test yourself, see :doc:`Your First Test <first_test>`
* Plan your system, see :doc:`System <_system>` and :doc:`Production Planning <_prodplan>`
* Talk to us, info@sistemi.ca
