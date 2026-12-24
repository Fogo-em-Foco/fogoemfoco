-- Só cria o que falta. Nenhum comando daqui toca em daily_summary, a tabela antiga do Brasil.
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

-- Resposta pronta de /api/focos, em gzip, uma por dia (~1,4 MB). É só um atalho: sai dos
-- brutos acima, pode ser apagada sem perda e só vale se source_fetched_at for igual ao deles.
CREATE TABLE IF NOT EXISTS ready_days (
    day               DATE        PRIMARY KEY,
    version           INTEGER     NOT NULL,
    body              BYTEA       NOT NULL,
    source_fetched_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE ready_days ALTER COLUMN body SET STORAGE EXTERNAL;

ALTER TABLE daily_global ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_detections ENABLE ROW LEVEL SECURITY;
ALTER TABLE ready_days ENABLE ROW LEVEL SECURITY;
