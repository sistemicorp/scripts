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

This section is one VM that runs Lente and Postgres, reached over a VPN.  The parts are,

::

    Python Prism     --> VPN --> VM: Lente :6595 --> Postgres (127.0.0.1 only)
    Lente web pages  --> VPN --> VM: Lente :6595

Set up the firewall and the VPN before you start Lente, so it is never open to the internet.


Create the VM
-------------

Log into your Google Cloud Account.

Create an instance VM and use a Ubuntu 24.04 Minimal image.

* **Size.**  A small Lente with one Prism station runs on an `e2-medium` (2 vCPU, 4 GB).  Use a larger
  one for more stations, see :ref:`System Requirements <_deployment:System Requirements>`.
* **Fixed external IP.**  Every VPN client connects to this address.  A new VM has an `ephemeral` one,
  which is released when the VM is stopped.  Promote it to a static address in
  `VPC Network`, `IP addresses`, see `Google's instructions
  <https://docs.cloud.google.com/vpc/docs/reserve-static-external-ip-address>`__.
* **Disk snapshots.**  Attach a daily snapshot schedule to the boot disk, see
  :ref:`Back Up the VM <lente_cloud:Back Up the VM>`.


Firewall
--------

Do not open port 6595 to the internet.
Python Prism stations and users reach the cloud Lente over a VPN, such as WireGuard or GCP Cloud VPN.
The rule depends on where the VPN ends.

**WireGuard on the VM**, the steps are below.
Only the WireGuard port is open.
Lente's traffic arrives inside it, so there is **no rule for port 6595**,

::

    VPC Network -> Firewall Rules
    Name            Type	Targets	        Filters	                        Protocols / ports	    Action	Priority	Network
    wireguard       Ingress Apply to all    IP ranges: 0.0.0.0/0            udp:51820   Allow   1000        default

`0.0.0.0/0` is right for this rule, as the stations' public addresses can change.
WireGuard does not answer a computer that it has no key for.

**GCP Cloud VPN**, or another VPN that ends outside the VM.
Allow port 6595 only from the VPN address range,

::

    VPC Network -> Firewall Rules
    Name            Type	Targets	        Filters	                        Protocols / ports	    Action	Priority	Network
    lente-ingress   Ingress Apply to all    IP ranges: <your VPN range>     tcp:6595    Allow   1000        default

**Never use the IP range 0.0.0.0/0 for Lente's port 6595.**
That allows connections from any address on the internet.

**SSH.**  The `default` network comes with the rules `default-allow-ssh` and `default-allow-rdp`, which open
ports 22 and 3389 to the internet.

* Delete `default-allow-rdp`, Lente does not use it.
* Limit SSH to your own address, or to Google's Identity-Aware Proxy (IAP): make a rule that allows
  `tcp:22` from `35.235.240.0/20`, and connect with
  ``gcloud compute ssh <VM name> --tunnel-through-iap``, see `Google's instructions
  <https://docs.cloud.google.com/iap/docs/using-tcp-forwarding>`__.
  Check that you can connect with the new rule before you delete `default-allow-ssh`.


.. _lente-wireguard:

WireGuard VPN
-------------

These steps make a VPN between the VM and each computer that uses Lente: the Prism stations, and the
computers that open the Lente web pages.
The clients only send Lente's traffic through it, not their other internet traffic.

The addresses here are examples,

::

    10.99.0.1       the VM, this is Lente's address for the stations and users
    10.99.0.2 ...   one for each client, never use one twice

Pick a range that none of your networks use, check with ``ip route`` on the VM and the clients.

**On the VM**, as root,

::

    sudo -i
    apt-get update
    apt-get install wireguard-tools
    cd /etc/wireguard
    umask 077
    wg genkey > server.key
    wg pubkey < server.key > server.pub

    cat > wg0.conf <<EOF
    [Interface]
    Address = 10.99.0.1/24
    ListenPort = 51820
    PrivateKey = $(cat server.key)
    EOF

    systemctl enable --now wg-quick@wg0
    cat server.pub

The last line shows the VM's public key, each client needs it.

**On each Ubuntu client**, for example a Prism computer, as root.
Fill in the client's own address, the VM's public key and the VM's public IP address,

::

    sudo -i
    apt-get update
    apt-get install wireguard-tools
    cd /etc/wireguard
    umask 077
    wg genkey > client.key
    wg pubkey < client.key > client.pub

    cat > wg0.conf <<EOF
    [Interface]
    Address = 10.99.0.2/32
    PrivateKey = $(cat client.key)

    [Peer]
    PublicKey = <VM public key>
    Endpoint = <VM public IP>:51820
    AllowedIPs = 10.99.0.1/32
    PersistentKeepalive = 25
    EOF

    systemctl enable --now wg-quick@wg0
    cat client.pub

**On a Windows client**, install the WireGuard app from https://www.wireguard.com/install/, and select
`Add empty tunnel`.
The app makes the keys.
Leave its `PrivateKey` line, add the ``Address`` line below it and the ``[Peer]`` section from above, save,
and press `Activate`.

**Add each client on the VM**, as root, with the public key that the client shows,

::

    cat >> /etc/wireguard/wg0.conf <<EOF

    [Peer]
    # line1-eol-01
    PublicKey = <client public key>
    AllowedIPs = 10.99.0.2/32
    EOF

    wg syncconf wg0 <(wg-quick strip wg0)

The other clients stay connected.
To remove a client, delete its ``[Peer]`` section and run the last line again.

**Check**, from the client,

::

    ping -c 3 10.99.0.1

``sudo wg show`` on either computer shows a `latest handshake` when they are connected.
If there is none, check the keys, the firewall rule, and that the client's network allows UDP out.

* The ``.key`` files and ``wg0.conf`` are secret, never copy them to another computer.  Each client makes its
  own key.
* Use the VM's VPN address as ``--server=`` on each Prism, and in the browser.


Install Lente
-------------

Open an SSH to the VM and install Docker Engine following
https://docs.docker.com/engine/install/ubuntu/ ("Install using the apt repository").
Then allow your user to run Docker, and reboot,

::

    sudo usermod -aG docker your-user # and then REBOOT!

After you have rebooted, open a new SSH terminal.
Check that WireGuard started again, with ``sudo wg show``.
Run these commands to install `scripts`, from your own copy of the repo if you have one,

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

Set the same password as `pw` in `public/settings.json`, and do the rest of the **Settings** and **License**
in :ref:`Install Lente <install_guide:3. Install Lente>`.

Turn on `use_https`, see :ref:`https`, so passwords and results are encrypted on the VPN too.

Run the Lente start script

::

    cd ~/git/scripts/public
    ./lente.sh --restart=always start

From a VPN client open `https://10.99.0.1:6595`, and
:ref:`make your accounts <install_guide:4. Make Your Accounts>`.
Do this right away: until ``"demo"`` is ``false``, anyone on the VPN can log in with the demo password.

Then install each Prism with the Installation Guide,
:ref:`Install a Prism <install_guide:5. Install a Prism>`, with these differences,

* connect it to the VPN first
* use Lente's VPN address, for example ``--server=10.99.0.1``
* with `use_https`, get `prism.sh` with ``curl -k -O https://10.99.0.1:6595/prism.sh``, copy the site's
  `cert.pem` and `key.pem` to its `public` folder, and set ``"use_https": true`` in its `settings.json`

From a computer that is not on the VPN, check that Lente does not answer on the VM's public address.
This must fail,

::

    curl -k --connect-timeout 5 https://<VM public IP>:6595

Restart the VM once before production, and check that the VPN, Postgres and Lente come back by themselves.

Browser stations reach Lente over the internet through a proxy instead,
see :ref:`lente-proxy`.


Back Up the VM
--------------

Use both of these,

* **Disk snapshots** bring back the whole VM.  Make a daily snapshot schedule with a number of days to keep
  them, and attach it to the boot disk, see `Google's instructions
  <https://docs.cloud.google.com/compute/docs/disks/scheduled-snapshots>`__.
* **The results and the Lente files**, see :ref:`Back Up Lente <install_guide:7. Back Up Lente>`.  Copy them off
  the VM, a backup that is only on the VM is lost with it.  For example, from your own computer,

  ::

      gcloud compute scp <VM name>:results.dump .

Back up `/etc/wireguard` of the VM too.  Without it every client needs the new VM's key.
It has the VPN's secret key, keep it private.


Upgrade a Cloud Lente
---------------------

For a Lente that is already in the cloud, do these before the steps in :ref:`Upgrading <upgrading>`.

#. **Check the firewall.**  Look in `VPC Network`, `Firewall Rules` for a rule that opens port 6595 or 5432 to
   `0.0.0.0/0`.  Limit it now to the addresses of your own sites, don't wait for the upgrade.
#. **Check the database port.**  ``docker ps`` must not show `0.0.0.0:5432`.  If it does, make the Postgres
   container again.  The results are in the data folder and stay.  Check first that `Mounts` in
   ``docker inspect lente_postgres`` shows that folder, and back up the results.  Then,

   ::

       docker stop lente_postgres
       docker rm lente_postgres

   and run the ``docker run`` command in `Install Lente`_, with the data folder and Postgres version you had.
#. **Change the database password** if it is still the one from the demo.  A new password in the
   ``docker run`` command has no effect on a database that exists.  This asks for the new one,

   ::

       docker exec -it lente_postgres psql -U postgres -c '\password postgres'

   Set it as `pw` in `public/settings.json` too, and start Lente again.
#. **Turn off the demo users.**  Make your own admin account, then set ``"demo": false``, see
   :ref:`Demo Users and the First Admin <first-admin>`.
#. **Check the versions** of the VM with ``lsb_release -a`` and ``docker version``.  An old Docker can't run
   Lente, see :ref:`System Requirements <_deployment:System Requirements>`.
#. **Back up**, see `Back Up the VM`_.  Make an extra disk snapshot just before the upgrade.
#. **Set up the VPN**, see :ref:`lente-wireguard`, and connect every station and user to it.

Then upgrade.  Start each Prism with Lente's VPN address in ``--server=``.  When every station is back in the
`Station Manager`, delete the firewall rule for port 6595.


.. _lente-proxy:

Public Lente Behind a Proxy
===========================

Browser stations reach Lente over the internet through a reverse proxy.
The proxy passes on only the station ping, result upload, enrolment, script sync, and the Docker
images for a Lente at a factory.
Python Prism stations and the Lente web pages stay on the LAN or VPN.

::

    Browser stations   --> proxy (80, 443) --> Lente --> Postgres
    Lente at a factory --> proxy (80, 443) --> Lente
    Python Prism       --> LAN or VPN -------> Lente :6595
    Lente web pages    --> LAN or VPN -------> Lente :6595

The files are in ``public/proxy/``.
``proxy.sh`` runs the proxy, Lente and Postgres in Docker, and gets the certificate
from Let's Encrypt.

You need,

* A domain name for Lente, for example ``lente.example.com``, that points at the VM.
* The origins of your browser station apps, for example ``https://app1.example.com``.
* Firewall rules that allow ports 80 and 443 from everywhere, and port 6595 only from the VPN.
  With WireGuard on the VM there is no rule for 6595, see :ref:`lente-wireguard`.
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

``setup`` asks for the domain, an email for Let's Encrypt, the station app origins, and the VPN
address for Python Prism.  Leave the CDN address ranges empty, see below.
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
  Users and scripts are synced to it the same way, and it gets the Docker images for its stations,
  so it needs no VPN and no access to Docker Hub.
* Each station is enrolled once, see :ref:`Station Enrolment <station-enrolment>`.
* A CDN in front of the proxy is not needed.  If your company requires one, enter its address ranges
  in ``setup``, allow ports 80 and 443 only from these, and add ``--cdn-only`` to the check below.

From a computer outside the VPN, check that only the station paths answer.
Every line should say PASS.

::

    ./check_exposed.sh --server <VM address> \
        https://lente.example.com https://app1.example.com

To try the setup on a LAN first, without a domain, use ``./proxy.sh setup --test``.
It makes a self-signed certificate, so check with
``./check_exposed.sh --insecure --resolve <address> ...``.
