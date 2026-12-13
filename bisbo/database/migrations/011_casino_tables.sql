-- Parte 7D: mesas em grupo (Roulette, Roulette Master, Race) e bolões (Pool).
--
-- casino_table_bets  apostas das mesas em andamento. A aposta sai da carteira
--                    na hora; quando a rodada acaba, as linhas são apagadas e
--                    pagas. Se o bot reiniciar no meio, as linhas que sobrarem
--                    têm a aposta devolvida quando ele ligar.
-- casino_pools       bolões (sobrevivem a reinícios do bot).
-- casino_pool_bets   uma aposta por pessoa em cada bolão.

CREATE TABLE casino_table_bets (
    id          BIGSERIAL PRIMARY KEY,
    round_key   TEXT NOT NULL,
    user_id     BIGINT NOT NULL REFERENCES profiles (user_id),
    game        TEXT NOT NULL,
    choice      TEXT NOT NULL,
    bet         NUMERIC(14, 2) NOT NULL CHECK (bet > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX casino_table_bets_round ON casino_table_bets (round_key);

CREATE TABLE casino_pools (
    id            BIGSERIAL PRIMARY KEY,
    creator_id    BIGINT NOT NULL REFERENCES profiles (user_id),
    question      TEXT NOT NULL,
    options       TEXT[] NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open', 'closed', 'resolved', 'cancelled')),
    winner_index  INTEGER,
    channel_id    BIGINT,
    message_id    BIGINT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ
);

CREATE INDEX casino_pools_active ON casino_pools (status) WHERE status IN ('open', 'closed');

CREATE TABLE casino_pool_bets (
    id            BIGSERIAL PRIMARY KEY,
    pool_id       BIGINT NOT NULL REFERENCES casino_pools (id),
    user_id       BIGINT NOT NULL REFERENCES profiles (user_id),
    option_index  INTEGER NOT NULL,
    bet           NUMERIC(14, 2) NOT NULL CHECK (bet > 0),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (pool_id, user_id)
);
