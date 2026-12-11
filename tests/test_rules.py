import pytest

from bisbo.profiles.rules import (
    BioTooLongError,
    can_have_profile,
    counts_activity,
    is_countable_message,
    normalize_bio,
)

BOT_ID = 999


class TestCanHaveProfile:
    def test_humano_tem_perfil(self):
        assert can_have_profile(is_bot=False, user_id=1, bot_user_id=BOT_ID)

    def test_outros_bots_nao_tem_perfil(self):
        assert not can_have_profile(is_bot=True, user_id=2, bot_user_id=BOT_ID)

    def test_o_proprio_bisbo_tem_perfil(self):
        assert can_have_profile(is_bot=True, user_id=BOT_ID, bot_user_id=BOT_ID)


class TestCountsActivity:
    def test_humano_conta(self):
        assert counts_activity(is_bot=False)

    def test_bot_nao_conta(self):
        assert not counts_activity(is_bot=True)


class TestCountableMessage:
    def test_texto_conta(self):
        assert is_countable_message(content="oi", attachment_count=0, is_regular=True)

    def test_vazia_nao_conta(self):
        assert not is_countable_message(content="", attachment_count=0, is_regular=True)

    def test_so_espacos_nao_conta(self):
        assert not is_countable_message(content="   \n ", attachment_count=0, is_regular=True)

    def test_anexo_sem_texto_conta(self):
        assert is_countable_message(content="", attachment_count=1, is_regular=True)

    def test_mensagem_de_sistema_nao_conta(self):
        assert not is_countable_message(content="oi", attachment_count=0, is_regular=False)


class TestNormalizeBio:
    def test_texto_normal(self):
        assert normalize_bio("Oi, sou eu") == "Oi, sou eu"

    def test_tira_espacos_das_pontas(self):
        assert normalize_bio("  oi  \n") == "oi"

    def test_vazio_apaga(self):
        assert normalize_bio("") == ""
        assert normalize_bio("   \n\n ") == ""

    def test_quebras_de_linha_links_e_formatacao_sao_mantidos(self):
        bio = "**negrito**\n||spoiler||\nhttps://santicide.com"
        assert normalize_bio(bio) == bio

    def test_muitas_quebras_de_linha_sao_permitidas(self):
        bio = "a" + "\n" * 50 + "b"
        assert normalize_bio(bio) == bio

    def test_exatamente_100_caracteres(self):
        assert len(normalize_bio("x" * 100)) == 100

    def test_mais_de_100_caracteres(self):
        with pytest.raises(BioTooLongError):
            normalize_bio("x" * 101)
