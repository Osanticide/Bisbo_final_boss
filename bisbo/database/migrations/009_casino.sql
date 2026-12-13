-- Parte 7A: cassino (coinflip, slots, dice) e Jackpot do Bisbo.
--
-- casino_plays     uma linha por jogada (ranking, concorrentes do jackpot,
--                  calor e isca saem daqui)
-- casino_hangover  "ressaca" escondida de cada pessoa em cada jogo
-- casino_jackpot   valor acumulado (linha única) e início da semana atual
--                  (concorre quem jogou desde period_start)
-- casino_jackpot_draws  histórico dos sorteios (winner_id NULL = ninguém
--                  jogou e o valor acumulou)

CREATE TABLE casino_plays (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES profiles (user_id),
    game        TEXT NOT NULL,
    bet         NUMERIC(14, 2) NOT NULL CHECK (bet > 0),
    payout      NUMERIC(14, 2) NOT NULL CHECK (payout >= 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX casino_plays_user_time ON casino_plays (user_id, created_at DESC);
CREATE INDEX casino_plays_time ON casino_plays (created_at);

CREATE TABLE casino_hangover (
    user_id     BIGINT NOT NULL REFERENCES profiles (user_id),
    game        TEXT NOT NULL,
    remaining   INTEGER NOT NULL CHECK (remaining > 0),
    expires_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (user_id, game)
);

CREATE TABLE casino_jackpot (
    id            SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    amount        NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
    period_start  TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO casino_jackpot (id) VALUES (1);

CREATE TABLE casino_jackpot_draws (
    id             BIGSERIAL PRIMARY KEY,
    scheduled_for  TIMESTAMPTZ NOT NULL,
    drawn_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    winner_id      BIGINT REFERENCES profiles (user_id),
    amount         NUMERIC(14, 2) NOT NULL,
    competitors    INTEGER NOT NULL
);
