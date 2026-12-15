-- Maré do cassino (escondida): o ciclo de sorte de cada pessoa.
-- Uma linha por pessoa; atualizada a cada jogada nos jogos solo.
-- As derrotas seguidas (fôlego) saem de casino_plays, sem tabela nova.

CREATE TABLE casino_tide (
    user_id         BIGINT PRIMARY KEY REFERENCES profiles (user_id),
    phase           TEXT NOT NULL CHECK (phase IN ('warmup', 'drop', 'rebound', 'abyss')),
    phase_plays     INTEGER NOT NULL DEFAULT 0,
    phase_target    INTEGER NOT NULL DEFAULT 0,
    session_profit  NUMERIC(14, 2) NOT NULL DEFAULT 0,
    peak_profit     NUMERIC(14, 2) NOT NULL DEFAULT 0,
    last_play_at    TIMESTAMPTZ NOT NULL,
    day             DATE NOT NULL,
    sessions_today  INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX casino_plays_user_game ON casino_plays (user_id, game, id DESC);
