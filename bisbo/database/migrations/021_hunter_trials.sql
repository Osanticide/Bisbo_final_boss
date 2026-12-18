-- Monster Hunting, MH6: Hunter Trials. Uma linha por caçador e trial completada pelo menos
-- uma vez (insígnia e recorde). A trial em andamento vive no estado da caçada (hunts.state).

CREATE TABLE hunter_trials (
    user_id            BIGINT NOT NULL REFERENCES hunters (user_id) ON DELETE CASCADE,
    trial              SMALLINT NOT NULL,
    completions        INTEGER NOT NULL DEFAULT 0,
    first_completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    best_grade         NUMERIC(2, 1) NOT NULL,
    best_turns         INTEGER NOT NULL,
    PRIMARY KEY (user_id, trial)
);

-- Marca as lutas de trial no histórico (NULL = caçada comum).
ALTER TABLE hunt_history ADD COLUMN trial SMALLINT;
