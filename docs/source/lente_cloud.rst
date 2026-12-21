Cloud
#####

Lente running on the (GCP) Cloud.


.. contents::
   :local:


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

Do not open Lente to the internet.
Stations and users reach the cloud Lente over a VPN, such as GCP Cloud VPN or WireGuard,
and the Firewall allows port 6595 only from the VPN address range,

::

    VPC Network -> Firewall Rules
    Name            Type	Targets	        Filters	                        Protocols / ports	    Action	Priority	Network
    lente-ingress   Ingress Apply to all    IP ranges: <your VPN range>     tcp:6595    Allow   1000        default

**Never use the IP range 0.0.0.0/0 for Lente.**
That allows connections from any address on the internet.

Turn on `use_https`, see :ref:`https`, so passwords and results are encrypted on the VPN too.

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


Follow :ref:`these <lente-demo-postgres>` instructions to start postgres server.


Run the Lente start script

::

    cd ~/git/scripts/public
    ./lente.sh --restart=always start
