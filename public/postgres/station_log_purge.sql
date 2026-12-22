-- Template: delete old station logs from the Lente results database, every night.
--
-- Station logs are the Prism/Lente log files sent by "Send Logs" and send_logs_on_startup.
-- They are records whose meta_script starts with PRISMSENDLOG or LENTESENDLOG.
-- Test results, and their logs, are not deleted.
--
-- Optional, for the database admin.  Read this first:
--   https://sistemicorp.github.io/scripts/build/html/_database.html#purge-old-station-logs
--
-- Needs Postgres with pg_cron.  Run with psql as a superuser, it can be run again:
--   docker exec -i lente_postgres psql -U postgres -v ON_ERROR_STOP=1 < station_log_purge.sql
-- Keep logs for another number of days, add for example:  -v days=30
--
-- The function deletes from the tables of the results database that refer to record.  When Lente
-- changes its database schema, check that none is missing.

\if :{?days}
\else
  \set days 90
\endif

-- ---------------------------------------------------------------------------------------------
\connect resultbasekeysv1

CREATE OR REPLACE FUNCTION public.purge_station_logs(days integer)
    RETURNS integer  -- number of station logs deleted
    LANGUAGE plpgsql
    SET search_path = pg_catalog, pg_temp
AS $function$
    declare
        ids integer[];
    begin
        if days is null or days < 1 then
            raise exception 'purge_station_logs: days must be 1 or more';
        end if;

        -- meta_start is in UTC
        ids := array(select r.id from public.record r
                     where (r.meta_script like 'PRISMSENDLOG%' or r.meta_script like 'LENTESENDLOG%')
                       and r.meta_start < (now() at time zone 'utc') - make_interval(days => days));

        -- all of it or nothing, a function runs in one transaction
        delete from public.log         where record_id = any(ids);
        delete from public.jsonb       where record_id = any(ids);
        delete from public.blob        where record_id = any(ids);
        delete from public.measurement where record_id = any(ids);
        delete from public.test_item   where record_id = any(ids);
        delete from public.record      where id = any(ids);

        raise log 'purge_station_logs: % deleted, older than % days', cardinality(ids), days;
        return cardinality(ids);
    end;
$function$;

-- The job's own user: no password, and it can only read and delete results
SELECT 'CREATE ROLE lente_purge LOGIN'
    WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lente_purge') \gexec

GRANT USAGE ON SCHEMA public TO lente_purge;
GRANT SELECT, DELETE ON public.record, public.test_item, public.measurement, public.blob,
                        public.jsonb, public.log TO lente_purge;
REVOKE EXECUTE ON FUNCTION public.purge_station_logs(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.purge_station_logs(integer) TO lente_purge;

-- ---------------------------------------------------------------------------------------------
-- pg_cron is not in the results database, so a backup of the results can be restored on a
-- Postgres without pg_cron
\connect postgres

CREATE EXTENSION IF NOT EXISTS pg_cron;

-- minute hour day month weekday, in GMT: every day at 03:00
SELECT cron.schedule_in_database('purge_station_logs', '0 3 * * *',
                                 format('SELECT public.purge_station_logs(%s)', :days::integer),
                                 'resultbasekeysv1', 'lente_purge') AS job_id;

SELECT jobid, jobname, schedule, command, database, username, active FROM cron.job;
