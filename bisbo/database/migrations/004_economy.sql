-- Entrega 5A: economia básica.
--
-- wallet / bank      saldo em CP com centavos (nunca negativo)
-- ledger_entries     extrato: uma linha para cada mudança de saldo
--   account          'wallet' ou 'bank'
--   amount           valor com sinal (+ entrou, - saiu)
--   balance_after    saldo daquela conta logo depois da mudança
--   kind             tipo: deposit, withdraw, transfer_out, transfer_in,
--                    fee, admin_grant, purchase...
--   counterparty_id  a outra pessoa envolvida (transferência, taxa)
--   fee              taxa cobrada na operação (quando houver)
--   operation_id     agrupa as linhas de uma mesma operação

ALTER TABLE profiles
    ADD COLUMN wallet NUMERIC(14, 2) NOT NULL DEFAULT 0
        CHECK (wallet >= 0),
    ADD COLUMN bank   NUMERIC(14, 2) NOT NULL DEFAULT 0
        CHECK (bank >= 0);

CREATE TABLE ledger_entries (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES profiles (user_id),
    account         TEXT NOT NULL CHECK (account IN ('wallet', 'bank')),
    amount          NUMERIC(14, 2) NOT NULL CHECK (amount <> 0),
    balance_after   NUMERIC(14, 2) NOT NULL CHECK (balance_after >= 0),
    kind            TEXT NOT NULL,
    counterparty_id BIGINT,
    fee             NUMERIC(14, 2),
    operation_id    UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ledger_entries_user_recent
    ON ledger_entries (user_id, created_at DESC, id DESC);
