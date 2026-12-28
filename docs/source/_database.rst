Results Database
################

Lente stores the test results in a Postgres database, or in Microsoft SQL Server.  This page describes its
tables, and how to query them.  The tables and columns have the same names in both.

The examples are for Postgres.  See `Microsoft SQL Server`_ for what is different there.

Database Schema
***************

This diagram shows the dB schema and relationships,

.. image:: static/db_schema_01.png

All of the tables are connected together thru the foreign key `record_id`.


record
======
This represents the instance of a test that ran.  Its a top level record that captures
all the conditions of the test when it ran.

The `info_*` section are fields that are set via the Prism Configuration and are related
to the the `info` section of the script.

The `key#` items are indexed keys that your script can set via `add_key()` api.  These keys should be used
as high level identifiers for making SQL queries.  For example, a product serial number
should probably be a key so that you can find the test record for a product serial number.
Typically these `key#` fields are not known until the test is run and retrieves the information.
For example, a key might be a microcontroller UID (MAC address) which is read at test time.

Save the unit's serial number (or other unique id) in `key0`, with `add_key("sn", value, slot=0)`.
The Lente Throughput & Yield chart uses the `product` and `key0` to count each unit once,
see :doc:`Lente screenshots <lente_screenshots>`.
Use each `key#` for the same id in every test stage and product, see
:ref:`_traceability:Key Slot Plan`.

test_item
=========
For each test `record` there will multiple `test_items` as directed by the script.

Note that the name of the test item should be treated like a serial number and should be "formatted".
See :ref:`_prodplan:Naming Proposal`.

measurement
===========
For each `test_item` there may be multiple `measurements`.  measurement has two foreign keys, `record`
and `test_item`.

Note that the name of the measurement should be treated like a serial number and should be "formatted".
See :ref:`_prodplan:Naming Proposal`.  Prism `measurement()` checks that the name is unique in
the test item and at most 128 characters long, including the module and item names.

`value` is text, as the script sent it.  `value_num` is the same value as a number, for statistics in SQL.
It is NULL when the unit is `STR` or `Boolean`, and when the value is not a finite number, such as `nan`.
A number sent with unit `None` is stored in `value_num`.

blob
====
For each `test_item` there may be multiple JSON `blob`.  blob has two foreign keys, `record`
and `test_item`.

log
===
A large string that represents the `log_bullet()` messages that appear in the GUI.  This
represents what was shown in the Test Portal during the test.

The log ends with the result summary line, such as `PASS Duration`.  When the test fails, it is
followed by the `fid` and `msg` of each failed test item, see :ref:`prism_programs:Binning Failures`.
Script errors, such as a resource that cannot be opened, are also in the log.

The log is text, so it is not easy to query with SQL.  When a binning code (`fid`) is needed in SQL,
for example for a failure Pareto, also store it as a measurement.

jsonb
=====
*NOTE this feature is experimental.*

A custom JSON object that will be stored as a `jsonb` object which Postgres treats special
(see Postgres documentation).

Using `jsonb` is provided to allow one to essentially create their own "tables" in JSON.


SQL Queries
***********

Lente provides only basic test result monitoring or "dashboarding".  Because all Prism results end up in
an SQL database, adding dashboarding relevant for your business is easy.  The difficult part is choosing
among the many 3rd party options.

There are two classes of tools, those for developing SQL scripts, exploring the database schema, and those for
creating dashboards.

An example of a dashboarding tool is,

* `Grafana <https://grafana.com/>`_

An example of an SQL Tool is,

* `dBeaver <https://dbeaver.io/>`_

Note that the Lente `Result Search` and `Results Analytics` pages have a `Copy SQL Hint` button, which copies
the SQL query that Lente is using, and may provide a starting point for your own queries.


Stats For All Measurements
==========================

An SQL script that will list all the measurements for a given set of records that meet the filtering criteria,

::

    -- Measurement Stats for all test measurements
    select m.name,
           count(m.value_num) count_val,
           avg(m.value_num) avg_val,
           stddev(m.value_num) std_val,
           min(m.value_num) min_val,
           max(m.value_num) max_val
    from measurement m join record on m.record_id = record.id
    where m.value_num is not null
           -- add/remove filters as required, see schema for fields
           AND record.info_product = 'myproduct'
           AND record.info_bom = 'mybom'
           AND record.info_lot = 'mylot'
           AND record.info_location = 'mylocation'
           AND record.meta_result = 'PASS'
           AND record.meta_script = 'public/prism/scripts/mystage/myname.scr'
           AND record.meta_start >= '2023-11-10'
           AND record.meta_start <= '2023-11-15'
           group by m.name
           order by m.name


Test Item Duration
==================

An SQL script that will list all the stats for Test Item durations (how long did the test take),

::

    -- Test Time for all test measurements
    select ti.name,
           count(ti._duration) count_val,
           AVG(CAST(ti._duration as Float)) avg_val,
           stddev(CAST(ti._duration as Float)) std_val,
           min(CAST(ti._duration as Float)) min_val,
           max(CAST(ti._duration as Float)) max_val
    from test_item ti join record on ti.record_id = record.id
    where record.info_product = 'myproduct'
           -- add/remove filters as required, see schema for fields
           AND record.info_bom = 'mybom'
           AND record.info_lot = 'mylot'
           AND record.info_location = 'mylocation'
           AND record.meta_result = 'PASS'
           AND record.meta_script = 'public/prism/scripts/mystage/myname.scr'
           AND record.meta_start >= '2023-11-10'
           AND record.meta_start <= '2023-11-15'
           and CAST(ti._duration as Float) > 0.2
           group by ti.name
           order by ti.name

Lente dB Hook
*************

See Postgres Documentation regarding Functions. PostgreSQL functions, also known as Stored Procedures,
allow you to carry out operations that would normally take several queries and round trips in a single
function within the database.

When each record is added to the dB, Lente will call Postgres dB Function,
`public.lente_hook()`.  The purpose of this function stub is to allow you to add your own functions to be
called when a new Result record is added to the dB.

::

    CREATE FUNCTION lente_hook()
        RETURNS int4
        LANGUAGE plpgsql
    AS $function$
        declare
            NEW record;
        begin
            -- Uncomment next line to get the last record just inserted, use as arg to your function(s)
            -- execute 'SELECT * FROM record WHERE record.id=(SELECT max(record.id) FROM record)' into NEW;

            -- create your own functions, and call them here
            -- if NEW.info_product = 'widget_1' then
            --    raise log 'NEW %', NEW;
            --    public.my_function(NEW);
            -- end if;

            -- to view log, open terminal: $ docker logs -f lente_postgres

            RETURN 0;
        END;
    $function$
    ;

Review the comments in the snippet, as well as how to add logging statements for debugging.  While
developing your script you may also want to review Lente's log as it will also show helpful information.

If `lente_hook()` returns a non-zero value, Lente will log error the value into its log.

Note `if NEW.info_product = 'widget_1' then`, this is an example of having your scripts called based on
the product.  You can add more qualifiers as desired based on `record` fields.  A common use is to only call the
Function if the result is a PASS (or FAIL).


Adding Your Own Function
========================

The first step is to add your own Function and test it.  Using dBeaver,

.. image:: static/db_function_01.png

1. Open up the Functions tab.  Note that stub function `lente_hook()` should already be installed.
2. Right Click on Functions and Create New Function.

.. image:: static/db_function_02.png

You will be asked to create a name, select a Language and return type.  The options used in the
image are typical.

.. image:: static/db_function_03.png

1. dBeaver will create an empty Function for you, you will need to add `return 0`, and a logging statement is added just for testing.
2. You will need to add parameter for the last record inserted that `lente_hook()` will send.
3. Modify `lente_hook()` to call your new function.

Export Measurement Example
==========================

Here is an example function that exports a measurement into a new table only for records that PASS and are from product "widget_1".

First, create your new table. Your script could create the table if it doesn't exist.  Note the table has a reference
to the record id.  id/record_id are not required but are good practice.

.. image:: static/db_function_04.png

The script that populates this new table,

::

    -- DROP FUNCTION public.test_example();

    CREATE OR REPLACE FUNCTION public.test_example(new record)
        RETURNS int4
        LANGUAGE plpgsql
    AS $function$
        declare
            meas_button VARCHAR(10);
        begin
            -- if the DUT result is a PASS
            if new.meta_result = 'PASS' then
                -- get button the user pressed
                meas_button := (select measurement.value from measurement
                                where new.id = measurement.record_id and
                                measurement.name = 'example.prod_v0.tst00xx.TST040_buttons.button');
                raise log 'Button %', meas_button;

                -- export to my new table
                INSERT INTO example_button(id, record_id, button)
                VALUES(default, new.id, meas_button);

            end if;
            return 0;
        END;
    $function$
    ;

The `lente_hook()` that calls the above function,

::

    -- DROP FUNCTION public.lente_hook();

    CREATE OR REPLACE FUNCTION public.lente_hook()
     RETURNS integer
     LANGUAGE plpgsql
    AS $function$
        declare
            NEW record;
            rv integer;
        begin
            -- Uncomment next line to get the last record just inserted, use as arg to your function(s)
            execute 'SELECT * FROM record WHERE record.id=(SELECT max(record.id) FROM record)' into NEW;

            -- create your own functions, and call them here
            if NEW.info_product = 'widget_1' then
               raise log 'NEW %', NEW;
               rv := public.test_example(NEW);
            end if;

            -- to view log, open terminal: $ docker logs -f lente_postgres

            RETURN 0;
        END;
    $function$
    ;


Microsoft SQL Server
********************

Lente can store its results in SQL Server 2019 or later, instead of Postgres.  Your IT department installs,
secures and backs up the server.  Results are not moved from one database to the other.


Set Up the Database
===================

Lente logs in with a SQL Server user name and password.  Windows and Entra ID logins are not supported.

Your database admin makes the database and a login for Lente.  Lente makes its tables when it first starts,
and changes them when a new version needs it, so its login is the owner of this one database,

::

    CREATE LOGIN lente WITH PASSWORD = '<db password>';
    CREATE DATABASE resultbasekeysv1;
    ALTER DATABASE resultbasekeysv1 SET READ_COMMITTED_SNAPSHOT ON;
    ALTER AUTHORIZATION ON DATABASE::resultbasekeysv1 TO lente;

With `READ_COMMITTED_SNAPSHOT` on, a user who reads results does not delay a result that is being stored.
Lente shows a system notice when it is off.

In `settings.json`, replace the ``postgres`` setting with ``mssql``, see :ref:`settings_json:Lente Only`,

::

    "mssql": {
      "resultbasekeysv1": {
        "user": "lente",
        "pw": "<db password>",
        "ip": "10.0.0.5:1433",
        "ca_file": "public/sql_server_ca.pem"
      }
    }

The connection is always encrypted.  With ``ca_file`` Lente also checks that it is connected to the right
server.  It is the certificate of the CA that signed the certificate of the server, in PEM format.  `ip` must
then be the host name that is in the server's certificate.  Without ``ca_file`` the certificate is not checked.


SQL Queries on SQL Server
=========================

* The standard deviation is `STDEV`, not `stddev`
* `jsonb`, and `blob` in the table of that name, are text.  Use the JSON functions of SQL Server, for example
  `JSON_VALUE(jsonb, '$.my_key')`
* Text is compared with capitals, `'Lot1'` is not `'lot1'`
* A measurement limit that is not a number (NaN), or is infinite, is stored as `NULL`
* A query of Lente is ended after 60 seconds


Hook on SQL Server
==================

The hook is the stored procedure `dbo.lente_hook`.  Lente makes a stub that does nothing, and calls it after each
result.  Change it with `ALTER PROCEDURE`, Lente does not replace it,

::

    ALTER PROCEDURE dbo.lente_hook AS
    BEGIN
        SET NOCOUNT ON;
        DECLARE @id int = (SELECT max(id) FROM dbo.record);

        IF EXISTS (SELECT 1 FROM dbo.record WHERE id = @id AND info_product = 'widget_1')
            EXEC dbo.my_procedure @id;

        RETURN 0;
    END

If it returns a non-zero value, or fails, Lente logs an error.  The result stays stored.


Purge Old Station Logs
**********************

Prism and Lente can send their own log files to the database, with `Send Logs` in the `Admin` menu or with
`send_logs_on_startup`, see :ref:`settings_json:Logs Sent at Startup`.  They help with a recent problem, and
old ones are not useful, but Lente does not delete them.  Your database admin can add a job to Postgres
that deletes them every night.

* The job is optional.  Without it Lente works the same, and the logs build up
* It deletes station logs older than 90 days, the records whose `meta_script` starts with `PRISMSENDLOG`
  or `LENTESENDLOG`, and their rows in the other tables
* It never deletes test results, or the logs of test results
* It does not delete files.  The copies of the results in the `bkup` folders stay, see
  :doc:`System <_system>`
* Each Lente has its own database.  Set up the job on each one that needs it
* The job here is for Postgres.  On SQL Server your database admin can make a SQL Server Agent job with the
  same rules

The job is run by `pg_cron <https://github.com/citusdata/pg_cron>`_, a Postgres extension.  The template is
`public/postgres/station_log_purge.sql`.


See What Would Be Deleted
=========================

This only reads, run it any time,

::

    select id, meta_script, info_location, meta_start
    from record
    where (meta_script like 'PRISMSENDLOG%' or meta_script like 'LENTESENDLOG%')
      and meta_start < (now() at time zone 'utc') - interval '90 days'
    order by meta_start;

`info_location` is the name of the computer that sent the log.


Install pg_cron
===============

`pg_cron` is not in the `postgres:16` Docker image.  `public/postgres/Dockerfile` adds it, and has the
settings it needs.

#. Back up the database, see :ref:`Back Up Lente <install_guide:7. Back Up Lente>`
#. Make the image, on the computer that runs Postgres::

       cd ~/git/scripts
       docker build -t lente-postgres:16 public/postgres

#. Replace the Postgres container.  The data stays, it is in the folder.  Use the same options as when you
   first started it, with the new image name at the end, for example::

       docker stop lente_postgres
       docker rm lente_postgres
       docker run --name lente_postgres --restart=always -p 127.0.0.1:5432:5432 \
           -v ~/lente_postgres_data/datadir:/var/lib/postgresql/data \
           -e POSTGRES_PASSWORD='<db password>' -d lente-postgres:16

Lente connects again by itself.  Until then the stations keep their results.

If `docker logs lente_postgres` shows a `collation version mismatch`, the new image has a newer Linux than the
old one.  Run ``REINDEX DATABASE resultbasekeysv1;`` and then
``ALTER DATABASE resultbasekeysv1 REFRESH COLLATION VERSION;``

For a Postgres that is not in Docker, install the package `postgresql-16-cron`, set these in
`postgresql.conf`, and restart Postgres.  A managed Postgres service may offer `pg_cron` as an option,
follow its instructions.

::

    shared_preload_libraries = 'pg_cron'
    cron.use_background_workers = on


Set Up the Job
==============

Run the template as the Postgres superuser,

::

    cd ~/git/scripts
    docker exec -i lente_postgres psql -U postgres -v ON_ERROR_STOP=1 < public/postgres/station_log_purge.sql

It ends with a table that shows the job.  The template,

* adds the function `purge_station_logs()` to the results database.  It deletes everything or, if there is an
  error, nothing
* adds the user `lente_purge` for the job.  It has no password, and can only read and delete results, so the job
  does not use the user Lente connects with
* adds the job, every day at 03:00 GMT

To keep the logs for another number of days, run it again with the number, for example ``-v days=30`` after
``ON_ERROR_STOP=1``.  To change the time, edit the schedule in the template and run it again.


Check That It Ran
=================

In the `postgres` database, not in the results database,

::

    docker exec lente_postgres psql -U postgres -c \
        "select status, return_message, start_time from cron.job_run_details order by start_time desc limit 5"

The `status` is `succeeded`.  The number of logs deleted is in the Postgres log,

::

    docker logs lente_postgres 2>&1 | grep 'purge_station_logs:'

To run it now, without waiting for the night,

::

    docker exec lente_postgres psql -U postgres -d resultbasekeysv1 -c "select purge_station_logs(90)"

The database files do not get smaller, Postgres uses the free space for new results.


Restore a Backup
================

A backup of the results can be restored on a Postgres without `pg_cron`.  Users are not in the backup, so
make the job's user before ``pg_restore``, or it shows `role "lente_purge" does not exist`,

::

    docker exec lente_postgres psql -U postgres -c "create role lente_purge login"

The job is not in the backup either.  Run the template again to set it up.


Remove the Job
==============

::

    docker exec -i lente_postgres psql -U postgres -v ON_ERROR_STOP=1 <<'EOF'
    SELECT cron.unschedule(jobid) FROM cron.job WHERE jobname = 'purge_station_logs';
    \connect resultbasekeysv1
    DROP FUNCTION public.purge_station_logs(integer);
    DROP OWNED BY lente_purge;
    DROP ROLE lente_purge;
    EOF
