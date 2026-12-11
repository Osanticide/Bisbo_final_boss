-- Entrega 5C: cores do perfil.
--
-- owned_colors       inventário de cores (separado do de títulos)
--   id               ordem em que a pessoa comprou (vira o número da lista)
--   color_key        identificador na paleta (catalog/colors.toml);
--                    NULL quando é cor livre
--   name             nome da cor (o da paleta, ou o que a pessoa escolheu)
--   value            a cor em RGB inteiro (1 a 16777215; o preto vira 1)
--   source           'palette' ou 'custom' (cor livre)
--
-- Cada pessoa tem cada cor (código) uma vez só.
-- A cor em uso continua em profiles.color (NULL = cor padrão do bot).

CREATE TABLE owned_colors (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES profiles (user_id),
    color_key   TEXT,
    name        TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 32),
    value       INTEGER NOT NULL CHECK (value BETWEEN 1 AND 16777215),
    source      TEXT NOT NULL CHECK (source IN ('palette', 'custom')),
    acquired_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, value)
);

CREATE INDEX owned_colors_user_order ON owned_colors (user_id, id);
