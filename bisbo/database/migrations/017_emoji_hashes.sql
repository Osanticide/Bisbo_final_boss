-- Monster Hunting: de qual PNG saiu cada emoji do bot.
-- Ao ligar, se o PNG mudou (o hash não bate), o bot apaga o emoji e cria de novo.
-- Antes disso, trocar um ícone não mudava o emoji já criado.

CREATE TABLE bot_emoji_hashes (
    name        TEXT PRIMARY KEY,  -- nome do emoji no Discord (mh_wpn_lance, mh_hud_phial...)
    sha256      TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
