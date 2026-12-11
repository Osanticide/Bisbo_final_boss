-- Entrega 5B: títulos.
--
-- owned_titles       inventário de títulos (separado de futuros inventários)
--   id               ordem em que a pessoa conseguiu (vira o número da lista)
--   title_key        identificador do título no catalog/titles.toml
--   source           'purchase' (comprado) ou 'level' (ganho por nível)
-- profiles.equipped_title   título em uso (NULL = sem título)
-- ledger_entries.note       detalhe da movimentação (ex.: nome do item comprado)

CREATE TABLE owned_titles (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES profiles (user_id),
    title_key   TEXT NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('purchase', 'level')),
    acquired_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, title_key)
);

CREATE INDEX owned_titles_user_order ON owned_titles (user_id, id);

ALTER TABLE profiles
    ADD COLUMN equipped_title TEXT DEFAULT NULL;

ALTER TABLE ledger_entries
    ADD COLUMN note TEXT DEFAULT NULL;
