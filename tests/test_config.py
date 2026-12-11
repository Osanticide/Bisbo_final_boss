import pytest

from bisbo.config import ConfigError, load_config

REQUIRED = {
    "DISCORD_TOKEN": "token",
    "DISCORD_GUILD_ID": "123",
    "DATABASE_URL": "postgresql://u:p@localhost/db",
}


@pytest.fixture
def env(monkeypatch, tmp_path):
    # Roda numa pasta vazia para não ler um .env de verdade.
    monkeypatch.chdir(tmp_path)
    for name in (*REQUIRED, "LOG_LEVEL", "AFK_CHANNEL_ID", "LEVEL_UP_CHANNEL_ID"):
        monkeypatch.delenv(name, raising=False)
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_canais_opcionais_vazios_viram_none(env):
    config = load_config()
    assert config.afk_channel_id is None
    assert config.level_up_channel_id is None


def test_canais_opcionais_preenchidos(env):
    env.setenv("AFK_CHANNEL_ID", "1580962290436542525")
    env.setenv("LEVEL_UP_CHANNEL_ID", "1357728259198025821")
    config = load_config()
    assert config.afk_channel_id == 1580962290436542525
    assert config.level_up_channel_id == 1357728259198025821


def test_canal_com_texto_e_invalido(env):
    env.setenv("LEVEL_UP_CHANNEL_ID", "geral")
    with pytest.raises(ConfigError, match="LEVEL_UP_CHANNEL_ID"):
        load_config()


def test_falta_obrigatoria(env):
    env.delenv("DISCORD_TOKEN")
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_config()
