-- Runs once, on first initialization of an empty data volume.
-- The postgres database is for ops only; project accounts must not connect to it.
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;
