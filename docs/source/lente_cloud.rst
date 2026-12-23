Cloud
#####

Lente running on the (GCP) Cloud.


GCP
***

Lente should be able to run any cloud but GCP was picked as a first example because they
have a free tier that is free for "life", rather than one year like some of the more popular others.

**The instructions to be presented are certainly not the only way to put Lente on the cloud, and
given the security issues around the Cloud, you should get an expert opinion to set this up.**

There are two ways to structure Lente on the Cloud (GCP),

* Lente and Postgres running on the same instance
* Lente running on a VM, and Postgres running as an SQL

Running both Lente and Postgres on one VM is easier to setup, and is basically the same setup
as when you create a Lente on a local machine.  The CONS of doing it this way is that the Postgres DB
of your results are tied to the instance, you have to keep the instance running or else you will lose
all your data.  You may not be able to expand the VM Instance disk size if you fill it up.

Running the Postgres as a SQL resource is not that much more difficult to set up in the GCP dashboard.
The extra step is that you have to specifically set the Postgres SQl to ALLOW connections from the VM.  There
is in fact an online wizard that guides you thru the process.  Postgres as a separate resource also
enables access to several Google SQL tools, for example, backups, maintenance, and security.

For a production environment, if you choose to have Lente/Postgres in the cloud, the recommended
approach is to use Postgres as a separate resource from the VM running Lente.


Lente/Postgres On Instance VM
=================================

Log into your Google Cloud Account.

Create an instance VM and use a Ubuntu 24.04 Minimum image.

Do not open port 6595 to the internet.
Python Prism stations and users reach the cloud Lente over a VPN, such as GCP Cloud VPN or
WireGuard, and the Firewall allows port 6595 only from the VPN address range,

::

    VPC Network -> Firewall Rules
    Name            Type	Targets	        Filters	                        Protocols / ports	    Action	Priority	Network
    lente-ingress   Ingress Apply to all    IP ranges: <your VPN range>     tcp:6595    Allow   1000        default

**Never use the IP range 0.0.0.0/0 for Lente.**
That allows connections from any address on the internet.

Turn on `use_https`, see :ref:`https`, so passwords and results are encrypted on the VPN too.

Browser stations reach Lente over the internet through a proxy instead,
see :ref:`lente-proxy`.

Open an SSH to the VM and install Docker Engine following
https://docs.docker.com/engine/install/ubuntu/ ("Install using the apt repository").
Then allow your user to run Docker, and reboot,

::

    sudo usermod -aG docker your-user # and then REBOOT!

After you have rebooted, open a new SSH terminal.
Run these commands to install `scripts`,

::

    mkdir ~/git
    cd ~/git
    git clone https://github.com/sistemicorp/scripts.git


Start Postgres, with your own database password in place of `<db password>`,

::

    mkdir -p ~/lente_postgres_data
    docker run --name lente_postgres --restart=always -p 127.0.0.1:5432:5432 \
        -v ~/lente_postgres_data/datadir:/var/lib/postgresql/data \
        -e POSTGRES_PASSWORD='<db password>' -d postgres:16

**Keep the** ``127.0.0.1:`` **in this command.**
Without it Docker opens the database port on every network of the VM, and a firewall on the VM (ufw)
does not stop that.
Don't use the commands of the demo pages in the cloud, their password is public.

Set the same password as `pw` in `public/settings.json`, see
:ref:`Install Lente <install_guide:3. Install Lente>`.


Run the Lente start script

::

    cd ~/git/scripts/public
    ./lente.sh --restart=always start


.. _lente-proxy:

Public Lente Behind a Proxy
===========================

Browser stations reach Lente over the internet through a reverse proxy.
The proxy passes on only the station ping, result upload and enrolment.
Python Prism stations and the Lente web pages stay on the LAN or VPN.

::

    Browser stations --> CDN --> proxy (80, 443) --> Lente --> Postgres
    Python Prism     --> LAN or VPN -------------> Lente :6595
    Lente web pages  --> LAN or VPN -------------> Lente :6595

The files are in ``public/proxy/``.
``proxy.sh`` runs the proxy, Lente and Postgres in Docker, and gets the certificate
from Let's Encrypt.

You need,

* A domain name for Lente, for example ``lente.example.com``, served through a CDN that
  passes ports 80 and 443 to the VM.
* The origins of your browser station apps, for example ``https://app1.example.com``.
* Firewall rules that allow ports 80 and 443 only from the CDN's address ranges, and port
  6595 only from the VPN.
  Use the cloud Firewall, as a firewall on the VM (ufw) does not limit ports that Docker
  opens.

Install Docker and clone `scripts` as above, but do not start Lente with ``lente.sh``.
Then,

::

    cd ~/git/scripts/public/proxy
    ./proxy.sh setup
    ./proxy.sh admin you@example.com
    ./proxy.sh start
    ./proxy.sh status

``setup`` asks for the domain, an email for Let's Encrypt, the station app origins, the VPN
address for Python Prism, and the CDN's address ranges.
It makes the site certificate if there is none, see :ref:`https`.
It lists the :doc:`settings.json <settings_json>` values to change, for example
``use_https`` on, ``demo`` off, and ``"postgres"`` as the Postgres ``ip``.
Change them and run ``setup`` again, until it says "Setup done".

``admin`` adds your admin account, and asks for its password (at least 12 characters).
A new Lente has no users, and the demo users do not work behind the proxy.
Skip it if ``public/users.sqlite`` already has your admin.

When ``status`` shows Lente as healthy, open ``https://<VPN address>:6595`` from the VPN and
log in with that account.
Add the other users in Account Management.

* Station app origins may have wildcards, like ``https://*.example.com`` or
  ``https://app[1-9].example.com``.
  ``setup`` refuses an origin that would match other people's domains, like ``https://*.com``.
* To change a setting, run ``./proxy.sh setup`` again, or edit ``.env``, then
  ``./proxy.sh start``.
* To update, run ``./proxy.sh update``, ``./proxy.sh stop``, then ``./proxy.sh start``.
* The Let's Encrypt certificate renews by itself.
* The results database is in the Docker volume ``lente_postgres_data``.
  Its password is taken from ``settings.json`` when the database is first made.
* A Lente at a factory can send its results to this Lente, with ``result_server_url`` set
  to ``https://lente.example.com``.
* Each station is enrolled once, see :ref:`Station Enrolment <station-enrolment>`.

From a computer outside the VPN, check that only the station paths answer.
Every line should say PASS.

::

    ./check_exposed.sh --server <VM address> --cdn-only \
        https://lente.example.com https://app1.example.com

To try the setup on a LAN first, without a domain or CDN, use ``./proxy.sh setup --test``.
It makes a self-signed certificate, so check with
``./check_exposed.sh --insecure --resolve <address> ...``.
