-- Resumo diário de detecções (#9). Uma tabela, sem framework de migração.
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
