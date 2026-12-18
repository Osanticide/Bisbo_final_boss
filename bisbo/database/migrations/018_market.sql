-- Monster Hunting, MH3.5a: o mercado entre caçadores.
-- O item sai do inventário ao ser anunciado e fica aqui até alguém comprar, o vendedor tirar
-- ou o anúncio vencer (7 dias; aí volta para o inventário). O preço é o que o bot define na
-- hora de anunciar (2× o que o bot pagaria). Apagar a ficha apaga os anúncios.

CREATE TABLE market_listings (
    id          BIGSERIAL PRIMARY KEY,
    seller_id   BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('material', 'weapon', 'armor')),
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL DEFAULT 0 CHECK (rank BETWEEN 0 AND 3),  -- material: 0
    unit_price  NUMERIC(14, 2) NOT NULL CHECK (unit_price > 0),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL
);

CREATE INDEX market_listings_item ON market_listings (kind, item_key, rank);
CREATE INDEX market_listings_seller ON market_listings (seller_id);
CREATE INDEX market_listings_expiry ON market_listings (expires_at);
