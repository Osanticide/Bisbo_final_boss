-- Monster Hunting, MH3.5b e MH3.5c: oferta e demanda e o histórico de preços.
-- price_moves: cada compra e venda que mexe no preço (quantidade negativa = anúncio tirado).
-- price_factors: o fator de hoje de cada item (sem linha = 1,00).
-- price_history: o fator de cada dia, para o gráfico. price_runs: dias já recalculados.

CREATE TABLE price_moves (
    id          BIGSERIAL PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('material', 'weapon', 'armor')),
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL DEFAULT 0,
    side        TEXT NOT NULL CHECK (side IN ('demand', 'supply')),
    source      TEXT NOT NULL CHECK (source IN ('market', 'bot_shop', 'bot_sale', 'listing', 'listing_cancel')),
    user_id     BIGINT NOT NULL,
    quantity    INTEGER NOT NULL CHECK (quantity <> 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX price_moves_time ON price_moves (created_at);
CREATE INDEX price_moves_item ON price_moves (kind, item_key, rank, created_at);

CREATE TABLE price_factors (
    kind        TEXT NOT NULL,
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL DEFAULT 0,
    factor      NUMERIC(6, 4) NOT NULL CHECK (factor > 0),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, item_key, rank)
);

CREATE TABLE price_history (
    kind        TEXT NOT NULL,
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL DEFAULT 0,
    day         DATE NOT NULL,
    factor      NUMERIC(6, 4) NOT NULL,
    PRIMARY KEY (kind, item_key, rank, day)
);

CREATE TABLE price_runs (
    day         DATE PRIMARY KEY,
    ran_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
