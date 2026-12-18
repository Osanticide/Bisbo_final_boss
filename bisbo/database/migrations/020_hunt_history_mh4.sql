-- Monster Hunting, MH4: contagem de caçadas por tipo de arma (para sempre) e a marca de
-- promoção no histórico. O histórico detalhado passa a guardar as 15 últimas caçadas de cada
-- caçador (antes: 15 dias).

CREATE TABLE hunt_weapon_counts (
    user_id     BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    weapon_type TEXT NOT NULL,
    victories   INTEGER NOT NULL DEFAULT 0,
    defeats     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, weapon_type)
);

-- O que já está no histórico entra na contagem.
INSERT INTO hunt_weapon_counts (user_id, weapon_type, victories, defeats)
SELECT user_id, weapon_type,
       count(*) FILTER (WHERE result = 'vitoria'),
       count(*) FILTER (WHERE result <> 'vitoria')
FROM hunt_history
GROUP BY user_id, weapon_type;

ALTER TABLE hunt_history ADD COLUMN promotion BOOLEAN NOT NULL DEFAULT false;
