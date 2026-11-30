CREATE SCHEMA IF NOT EXISTS netpulse;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'netpulse_rw') THEN
        CREATE ROLE netpulse_rw LOGIN PASSWORD 'change_me';
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS netpulse.five_min_traffic (
    id BIGSERIAL PRIMARY KEY,
    window_start TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    sn TEXT NOT NULL,
    device_name TEXT,
    target_ip INET,
    sys_name TEXT,
    traffic_role TEXT,
    service_size BIGINT NOT NULL,
    cache_size BIGINT NOT NULL,
    missing_point TEXT NOT NULL DEFAULT '',
    source_host TEXT,
    source_app TEXT NOT NULL DEFAULT 'netpulse',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_five_min_traffic_sn_window UNIQUE (sn, window_start)
);

CREATE INDEX IF NOT EXISTS idx_five_min_traffic_window_start
    ON netpulse.five_min_traffic (window_start);

CREATE INDEX IF NOT EXISTS idx_five_min_traffic_sn_window
    ON netpulse.five_min_traffic (sn, window_start DESC);

CREATE INDEX IF NOT EXISTS idx_five_min_traffic_target_ip_window
    ON netpulse.five_min_traffic (target_ip, window_start DESC);

GRANT USAGE ON SCHEMA netpulse TO netpulse_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA netpulse TO netpulse_rw;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA netpulse TO netpulse_rw;

ALTER DEFAULT PRIVILEGES IN SCHEMA netpulse
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO netpulse_rw;

ALTER DEFAULT PRIVILEGES IN SCHEMA netpulse
    GRANT USAGE, SELECT ON SEQUENCES TO netpulse_rw;
