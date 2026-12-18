-- Monster Hunting, MH2.5: o caçador escolhe a tela compacta da caçada (melhor no celular).
-- O bot lembra a escolha: as próximas caçadas já começam no mesmo modo.

ALTER TABLE hunters
    ADD COLUMN hunt_compact BOOLEAN NOT NULL DEFAULT false;
