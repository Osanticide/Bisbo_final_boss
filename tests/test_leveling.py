import pytest

from bisbo.profiles.leveling import (
    LevelProgress,
    apply_xp,
    message_xp_reward,
    voice_xp_reward,
    xp_required,
)
from bisbo.ui.formatting import PROGRESS_EMPTY, PROGRESS_FILLED, progress_bar


class TestXpRequired:
    @pytest.mark.parametrize(("level", "expected"), [(1, 15), (2, 30), (10, 150), (50, 750)])
    def test_curva_15_vezes_o_nivel(self, level, expected):
        assert xp_required(level) == expected

    def test_nivel_menor_que_1_e_invalido(self):
        with pytest.raises(ValueError):
            xp_required(0)


class TestProgressBar:
    def test_vazia(self):
        assert progress_bar(0, 15) == PROGRESS_EMPTY * 10

    def test_cheia(self):
        assert progress_bar(15, 15) == PROGRESS_FILLED * 10

    def test_metade(self):
        assert progress_bar(5, 10) == PROGRESS_FILLED * 5 + PROGRESS_EMPTY * 5

    def test_arredonda_para_baixo(self):
        # 14/15 = 93% -> 9 blocos, a barra só enche ao completar.
        assert progress_bar(14, 15).count(PROGRESS_FILLED) == 9

    def test_valores_fora_do_limite(self):
        assert progress_bar(-5, 10) == PROGRESS_EMPTY * 10
        assert progress_bar(50, 10) == PROGRESS_FILLED * 10
        assert progress_bar(5, 0) == PROGRESS_EMPTY * 10


class TestApplyXp:
    def test_sem_subir_de_nivel(self):
        assert apply_xp(1, 0, 10) == LevelProgress(level=1, xp=10, levels_gained=0)

    def test_sobe_e_guarda_a_sobra(self):
        # nível 1 precisa de 15: 10 + 10 = 20 -> nível 2 com 5 XP
        assert apply_xp(1, 10, 10) == LevelProgress(level=2, xp=5, levels_gained=1)

    def test_exatamente_o_necessario(self):
        assert apply_xp(1, 5, 10) == LevelProgress(level=2, xp=0, levels_gained=1)

    def test_varios_niveis_de_uma_vez(self):
        # 15 (nv1) + 30 (nv2) + 45 (nv3) = 90 -> nível 4 com 10 de sobra
        assert apply_xp(1, 0, 100) == LevelProgress(level=4, xp=10, levels_gained=3)

    def test_ganho_zero_nao_muda_nada(self):
        assert apply_xp(3, 7, 0) == LevelProgress(level=3, xp=7, levels_gained=0)

    def test_ganho_negativo_e_invalido(self):
        with pytest.raises(ValueError):
            apply_xp(1, 0, -1)


class TestMessageXpReward:
    @pytest.mark.parametrize("total", [5, 10, 15, 500])
    def test_a_cada_5_mensagens_da_10_xp(self, total):
        assert message_xp_reward(total) == 10

    @pytest.mark.parametrize("total", [0, 1, 4, 6, 9, 11])
    def test_nas_outras_nao_da_nada(self, total):
        assert message_xp_reward(total) == 0


class TestVoiceXpReward:
    def test_menos_de_10_minutos_nao_da_nada(self):
        assert voice_xp_reward(0, 599) == 0

    def test_10_minutos_dao_22_xp(self):
        assert voice_xp_reward(0, 600) == 22

    def test_tempo_acumula_entre_entradas(self):
        # 6 min numa entrada (360 s) + 4 min em outra = 10 min
        assert voice_xp_reward(0, 360) == 0
        assert voice_xp_reward(360, 600) == 22

    def test_varios_blocos_de_uma_vez(self):
        assert voice_xp_reward(590, 1810) == 3 * 22  # passa de 600, 1200 e 1800

    def test_tempo_nao_pode_diminuir(self):
        with pytest.raises(ValueError):
            voice_xp_reward(100, 50)
