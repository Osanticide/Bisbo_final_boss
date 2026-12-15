-- Monster Hunting, entrega MH1 (era 012; renumerada porque o 012 ficou com a maré do cassino): ficha do caçador, equipamentos, estoque e bolsa.
--
-- hunters            a ficha (só existe depois do /hunter profile create)
--                    level / xp: nível de caçador, global (XP guardado dentro do nível)
--                    weapon_id / armor_id: o que está equipado
-- hunter_equipment   cada arma ou armadura que a pessoa tem (sem limite, pode repetir)
--                    item_key: identificador em armas.toml / armaduras.toml
-- hunter_stock       materiais e itens guardados (sem limite de quantidade)
-- hunter_bag         o que a pessoa quer levar em cada caçada (até o limite por item);
--                    antes de caçar, a bolsa é preenchida com o que houver no estoque
-- hunter_regions     tier liberado em cada região (a progressão de tier é por região)

CREATE TABLE hunters (
    user_id    BIGINT PRIMARY KEY REFERENCES profiles (user_id),
    level      INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    xp         INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    weapon_id  BIGINT,
    armor_id   BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE hunter_equipment (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('weapon', 'armor')),
    item_key    TEXT NOT NULL,
    rank        SMALLINT NOT NULL CHECK (rank BETWEEN 1 AND 3),
    obtained_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX hunter_equipment_user ON hunter_equipment (user_id, kind, id);

ALTER TABLE hunters
    ADD CONSTRAINT hunters_weapon_fk
        FOREIGN KEY (weapon_id) REFERENCES hunter_equipment (id) ON DELETE SET NULL,
    ADD CONSTRAINT hunters_armor_fk
        FOREIGN KEY (armor_id) REFERENCES hunter_equipment (id) ON DELETE SET NULL;

CREATE TABLE hunter_stock (
    user_id  BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, item_key)
);

CREATE TABLE hunter_bag (
    user_id  BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, item_key)
);

CREATE TABLE hunter_regions (
    user_id BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    region  TEXT NOT NULL,
    tier    SMALLINT NOT NULL DEFAULT 1 CHECK (tier BETWEEN 1 AND 11),
    PRIMARY KEY (user_id, region)
);
