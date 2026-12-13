-- Parte 6: trabalho (como no Bisbo).
--
-- job_progress       nível de profissão de cada pessoa em cada emprego
--                    (guardado: trocar de emprego e voltar continua de onde parou)
-- job_contracts      carteira de trabalho: cada vez que a pessoa entra num
--                    emprego; ended_at NULL = contrato atual (no máximo um)
-- profiles.last_work_at   último trabalho (o intervalo de 4h vale para a
--                         pessoa, não para o emprego: trocar não zera)

CREATE TABLE job_progress (
    user_id      BIGINT NOT NULL REFERENCES profiles (user_id),
    job_key      TEXT NOT NULL,
    level        INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    xp           INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    total_works  INTEGER NOT NULL DEFAULT 0 CHECK (total_works >= 0),
    total_earned NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (total_earned >= 0),
    PRIMARY KEY (user_id, job_key)
);

CREATE TABLE job_contracts (
    id         BIGSERIAL PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES profiles (user_id),
    job_key    TEXT NOT NULL,
    hired_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at   TIMESTAMPTZ,
    works      INTEGER NOT NULL DEFAULT 0 CHECK (works >= 0),
    earned     NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (earned >= 0)
);

-- No máximo um contrato em aberto por pessoa.
CREATE UNIQUE INDEX job_contracts_one_active
    ON job_contracts (user_id) WHERE ended_at IS NULL;

CREATE INDEX job_contracts_user_recent ON job_contracts (user_id, id DESC);

ALTER TABLE profiles
    ADD COLUMN last_work_at TIMESTAMPTZ DEFAULT NULL;
