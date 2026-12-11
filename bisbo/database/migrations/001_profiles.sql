-- Entrega 1: base do perfil.
--
-- level / xp        progressão social (XP guardado dentro do nível atual)
-- bio               vazia até o membro escrever algo (máx. 100 caracteres)
-- color             cor do perfil em RGB inteiro; NULL = cor padrão do bot
-- total_messages    estatística: mensagens válidas enviadas
-- voice_seconds     estatística: tempo total em call, em segundos
-- in_guild          FALSE quando o membro sai do servidor (o perfil fica
--                   guardado, mas some de rankings e listas)

CREATE TABLE profiles (
    user_id        BIGINT PRIMARY KEY,

    level          INTEGER NOT NULL DEFAULT 1
        CHECK (level >= 1),
    xp             INTEGER NOT NULL DEFAULT 0
        CHECK (xp >= 0),

    bio            TEXT NOT NULL DEFAULT ''
        CHECK (char_length(bio) <= 100),
    color          INTEGER DEFAULT NULL
        CHECK (color IS NULL OR color BETWEEN 0 AND 16777215),

    total_messages BIGINT NOT NULL DEFAULT 0
        CHECK (total_messages >= 0),
    voice_seconds  BIGINT NOT NULL DEFAULT 0
        CHECK (voice_seconds >= 0),

    in_guild       BOOLEAN NOT NULL DEFAULT TRUE,

    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
