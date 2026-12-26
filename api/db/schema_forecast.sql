-- Previsão experimental de detecções (V4). Só cria o que falta e não toca nas outras tabelas.

-- O que o modelo precisa de cada dia UTC, por hexágono H3. As detecções ficam para sempre (~40 KB por
-- dia); o clima, só enquanto uma previsão ainda o usa. As duas metades chegam em momentos diferentes.
CREATE TABLE IF NOT EXISTS hex_days (
    day             DATE PRIMARY KEY,
    cells           BYTEA,       -- hexágonos com detecção
    amounts         BYTEA,       -- quantas detecções e a maior FRP de cada um
    by_satellite    JSONB,       -- quantas detecções de cada satélite; zero é pane confirmada
    detections_at   TIMESTAMPTZ, -- quando a FIRMS foi consultada
    rain            BYTEA,       -- previsto para o dia seguinte, na rodada das 18:00 UTC deste dia
    air             BYTEA,       -- os outros campos da mesma rodada
    weather_version TEXT         -- o clima segue a ordem dos hexágonos desta versão do modelo
);

ALTER TABLE hex_days ALTER COLUMN cells SET STORAGE EXTERNAL;
ALTER TABLE hex_days ALTER COLUMN amounts SET STORAGE EXTERNAL;
ALTER TABLE hex_days ALTER COLUMN rain SET STORAGE EXTERNAL;
ALTER TABLE hex_days ALTER COLUMN air SET STORAGE EXTERNAL;

-- Uma previsão por dia UTC previsto. Depois de gravada, não muda.
CREATE TABLE IF NOT EXISTS forecasts (
    day           DATE        PRIMARY KEY,
    model_version TEXT        NOT NULL,
    weather_run   TIMESTAMPTZ NOT NULL,
    probability   BYTEA       NOT NULL, -- em décimos de milésimo, na ordem dos hexágonos do modelo
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE forecasts ALTER COLUMN probability SET STORAGE EXTERNAL;

-- As dos próximos dias (DEC-045). ``lead``: quantos dias depois do último dia completo; 2 é amanhã.
-- O mesmo dia é previsto três vezes, cada vez de mais perto. Depois de gravada, nenhuma muda.
CREATE TABLE IF NOT EXISTS forecasts_ahead (
    day           DATE        NOT NULL,
    lead          SMALLINT    NOT NULL CHECK (lead BETWEEN 2 AND 4),
    model_version TEXT        NOT NULL,
    weather_run   TIMESTAMPTZ NOT NULL,
    probability   BYTEA       NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, lead)
);

ALTER TABLE forecasts_ahead ALTER COLUMN probability SET STORAGE EXTERNAL;

ALTER TABLE hex_days ENABLE ROW LEVEL SECURITY;
ALTER TABLE forecasts ENABLE ROW LEVEL SECURITY;
ALTER TABLE forecasts_ahead ENABLE ROW LEVEL SECURITY;
