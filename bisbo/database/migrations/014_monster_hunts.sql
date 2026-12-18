-- Monster Hunting, entrega MH2c: caçadas no banco, recompensas e histórico.
--
-- hunts               a caçada ativa de cada caçador (no máximo uma): o estado
--                     inteiro da luta em JSON, para sobreviver a um reinício
--                     paused_at: quando pausou (a pausa expira em 24 h como derrota)
-- hunt_history        cada caçada encerrada, detalhada; apagada depois de 15 dias
-- hunt_counts         a contagem que fica para sempre: monstro, região e tier
--                     (o tier serve à investigação do MH5, que conta kills por tier)
-- hunt_knowledge      fraquezas que cada caçador já descobriu em cada monstro
-- hunt_thread_closes  threads que o bot ainda vai trancar e arquivar (5 min depois do resumo)
--
-- hunters ganha:
--   recent_stars          estrelas das últimas caçadas (para o alívio depois de lutas difíceis)
--   hunt_cooldown_until   fim do cooldown de derrota (5 min)

ALTER TABLE hunters
    ADD COLUMN recent_stars SMALLINT[] NOT NULL DEFAULT '{}',
    ADD COLUMN hunt_cooldown_until TIMESTAMPTZ;

CREATE TABLE hunts (
    user_id    BIGINT PRIMARY KEY REFERENCES hunters (user_id) ON DELETE CASCADE,
    state      JSONB NOT NULL,
    paused     BOOLEAN NOT NULL DEFAULT false,
    paused_at  TIMESTAMPTZ,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX hunts_paused ON hunts (paused_at) WHERE paused;

CREATE TABLE hunt_history (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    region      TEXT NOT NULL,
    tier        SMALLINT NOT NULL,
    monster_key TEXT NOT NULL,
    map_key     TEXT NOT NULL,
    stars       SMALLINT NOT NULL,
    level       INTEGER NOT NULL,
    weapon_type TEXT NOT NULL,
    result      TEXT NOT NULL CHECK (result IN ('vitoria', 'derrota', 'desistencia', 'expirada')),
    turns       INTEGER NOT NULL,
    drops       JSONB NOT NULL DEFAULT '{}',
    items_used  JSONB NOT NULL DEFAULT '{}',
    hunter_xp   INTEGER NOT NULL DEFAULT 0,
    social_xp   INTEGER NOT NULL DEFAULT 0,
    started_at  TIMESTAMPTZ NOT NULL,
    ended_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX hunt_history_user ON hunt_history (user_id, ended_at DESC);
CREATE INDEX hunt_history_ended ON hunt_history (ended_at);

CREATE TABLE hunt_counts (
    user_id     BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    region      TEXT NOT NULL,
    monster_key TEXT NOT NULL,
    tier        SMALLINT NOT NULL,
    victories   INTEGER NOT NULL DEFAULT 0,
    defeats     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, region, monster_key, tier)
);

CREATE TABLE hunt_knowledge (
    user_id     BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    monster_key TEXT NOT NULL,
    element     TEXT NOT NULL,
    PRIMARY KEY (user_id, monster_key, element)
);

CREATE TABLE hunt_thread_closes (
    thread_id BIGINT PRIMARY KEY,
    close_at  TIMESTAMPTZ NOT NULL
);
