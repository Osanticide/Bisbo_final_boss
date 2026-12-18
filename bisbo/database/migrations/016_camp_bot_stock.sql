-- Monster Hunting, MH3c: o que os caçadores vendem ao bot no /camp.
-- Cada venda vira uma linha com o preço que o bot pagou. A Loja do bot (MH3d) revende
-- por 3× esse preço e zera o estoque a cada 7 dias.

CREATE TABLE bot_shop_stock (
    id          BIGSERIAL PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('material', 'weapon', 'armor')),
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL DEFAULT 0 CHECK (rank BETWEEN 0 AND 3),  -- material: 0
    unit_paid   NUMERIC(14, 2) NOT NULL CHECK (unit_paid > 0),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    seller_id   BIGINT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX bot_shop_stock_item ON bot_shop_stock (kind, item_key, rank);
CREATE INDEX bot_shop_stock_age ON bot_shop_stock (created_at);
