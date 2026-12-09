-- Usuario de solo lectura para que el chat consulte TeslaMate sin poder cambiar nada.
-- Se ejecuta una vez como el dueño de la base de datos:
--   psql -U teslamate -d teslamate -v clave="'LA_CLAVE'" -f teslamate_lectura.sql
CREATE ROLE alarvitesla_lectura LOGIN PASSWORD :clave;
GRANT CONNECT ON DATABASE teslamate TO alarvitesla_lectura;
GRANT USAGE ON SCHEMA public TO alarvitesla_lectura;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO alarvitesla_lectura;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO alarvitesla_lectura;
-- Los tokens de TeslaMate no se le enseñan ni cifrados.
REVOKE SELECT ON TABLE tokens FROM alarvitesla_lectura;
ALTER ROLE alarvitesla_lectura SET default_transaction_read_only = on;
ALTER ROLE alarvitesla_lectura SET statement_timeout = '20s';
