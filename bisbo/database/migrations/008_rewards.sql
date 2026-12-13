-- Parte 6: rewards (diária, semanal e mensal, como no Bisbo).
-- Guarda quando cada recompensa foi resgatada pela última vez.

ALTER TABLE profiles
    ADD COLUMN daily_reward_at   TIMESTAMPTZ DEFAULT NULL,
    ADD COLUMN weekly_reward_at  TIMESTAMPTZ DEFAULT NULL,
    ADD COLUMN monthly_reward_at TIMESTAMPTZ DEFAULT NULL;
