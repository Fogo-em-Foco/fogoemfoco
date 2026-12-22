-- Sem framework de migração.
-- daily_summary: histórico antigo do Brasil (SIPAM, #9), congelado desde a V3.
-- Dia civil de America/Sao_Paulo. Rodar quantas vezes quiser: é idempotente.
CREATE TABLE IF NOT EXISTS daily_summary (
    date             DATE        PRIMARY KEY,
    total_detections INTEGER     NOT NULL CHECK (total_detections >= 0),
    total_source     INTEGER     NOT NULL DEFAULT 0 CHECK (total_source >= 0),
    by_state         JSONB       NOT NULL,
    by_frp_band      JSONB       NOT NULL,
    is_complete      BOOLEAN     NOT NULL,
    fetched_at       TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A tabela só é lida pelo backend FastAPI com a DATABASE_URL. Com RLS ligado e
-- nenhuma policy, a API pública do Supabase (chaves anon/authenticated) não lê nem
-- escreve nada; o papel dono da tabela, usado pelo backend, não é afetado.
ALTER TABLE daily_summary ENABLE ROW LEVEL SECURITY;

-- V3 (#16), NASA FIRMS, mundo todo, dia UTC. Nunca misturar com daily_summary.
-- Totais por dia, guardados para sempre. by_country usa o código ADM0_A3 do Natural Earth;
-- no_country são detecções longe de qualquer país (no mar, por exemplo).
CREATE TABLE IF NOT EXISTS daily_global (
    day          DATE             PRIMARY KEY,
    total        INTEGER          NOT NULL CHECK (total > 0),
    by_satellite JSONB            NOT NULL,
    by_day_night JSONB            NOT NULL,
    by_frp_band  JSONB            NOT NULL,
    by_country   JSONB            NOT NULL,
    no_country   INTEGER          NOT NULL CHECK (no_country >= 0),
    max_frp      DOUBLE PRECISION NOT NULL CHECK (max_frp >= 0),
    invalid      INTEGER          NOT NULL CHECK (invalid >= 0),
    fetched_at   TIMESTAMPTZ      NOT NULL,
    created_at   TIMESTAMPTZ      NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ      NOT NULL DEFAULT now()
);

-- CSV original da FIRMS em gzip, um por dia e produto (~0,8 MB). O job apaga após 35 dias.
CREATE TABLE IF NOT EXISTS raw_detections (
    day        DATE        NOT NULL,
    source     TEXT        NOT NULL,
    csv_gz     BYTEA       NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (day, source)
);

-- Já vem comprimido: não gastar CPU tentando comprimir de novo.
ALTER TABLE raw_detections ALTER COLUMN csv_gz SET STORAGE EXTERNAL;

ALTER TABLE daily_global ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_detections ENABLE ROW LEVEL SECURITY;
