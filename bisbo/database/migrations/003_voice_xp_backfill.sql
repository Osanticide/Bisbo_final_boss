-- Entrega 3: XP retroativo do tempo em call contado antes do XP de call existir.
--
-- Regras na data desta migração: 22 XP a cada 10 minutos (600 s)
-- acumulados em call, curva de 15 × nível, XP que sobra fica no nível.
-- Soma em cima do nível/XP atuais (que já incluem o XP de mensagens).
-- Nenhum aviso de nível é enviado por estas subidas.

DO $$
DECLARE
    r         RECORD;
    remaining BIGINT;
    lvl       INTEGER;
BEGIN
    FOR r IN
        SELECT user_id, level, xp, voice_seconds
        FROM profiles
        WHERE voice_seconds >= 600
        FOR UPDATE
    LOOP
        remaining := r.xp + (r.voice_seconds / 600) * 22;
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
