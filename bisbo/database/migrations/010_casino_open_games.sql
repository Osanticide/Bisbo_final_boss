-- Parte 7B: jogos abertos do cassino (Crash, Crash em grupo e Mines).
--
-- A aposta sai da carteira quando o jogo começa e a linha fica aqui até o
-- jogo acabar. Se o bot reiniciar com jogos abertos, a aposta de cada linha
-- é devolvida quando ele ligar. Cada pessoa só tem um jogo aberto por vez.

CREATE TABLE casino_open_games (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL UNIQUE REFERENCES profiles (user_id),
    game        TEXT NOT NULL,
    bet         NUMERIC(14, 2) NOT NULL CHECK (bet > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
