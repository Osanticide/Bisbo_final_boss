-- Entrega 2: XP retroativo das mensagens contadas antes do XP existir.
--
-- Regras na data desta migração: 10 XP a cada 5 mensagens válidas,
-- curva de 15 × nível, XP que sobra fica guardado no nível atual.
-- Nenhum aviso de nível é enviado por estas subidas.

DO $$
DECLARE
    r         RECORD;
    remaining BIGINT;
    lvl       INTEGER;
BEGIN
    FOR r IN
        SELECT user_id, level, xp, total_messages
        FROM profiles
        WHERE total_messages >= 5
        FOR UPDATE
    LOOP
        remaining := r.xp + (r.total_messages / 5) * 10;
        lvl := r.level;

        WHILE remaining >= 15 * lvl LOOP
            remaining := remaining - 15 * lvl;
            lvl := lvl + 1;
        END LOOP;

        UPDATE profiles
        SET level = lvl,
            xp = remaining,
            updated_at = now()
        WHERE user_id = r.user_id;
    END LOOP;
END;
$$;
