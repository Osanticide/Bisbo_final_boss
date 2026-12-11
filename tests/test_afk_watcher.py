import pytest

from bisbo.admin.afk_watcher import AfkReason, AfkWatcher, is_silenced

HOUR = 60 * 60
MINUTE = 60


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def setup():
    clock = FakeClock()
    return AfkWatcher(clock=clock), clock


class TestIsSilenced:
    def test_ninguem_mutado(self):
        assert not is_silenced(self_mute=False, mute=False, self_deaf=False, deaf=False)

    @pytest.mark.parametrize("flag", ["self_mute", "mute", "self_deaf", "deaf"])
    def test_qualquer_mute_ou_ensurdecimento_conta(self, flag):
        flags = dict(self_mute=False, mute=False, self_deaf=False, deaf=False)
        flags[flag] = True
        assert is_silenced(**flags)


def test_sozinho_por_2_horas_vai_para_o_afk(setup):
    watcher, clock = setup
    watcher.observe(1, alone=True, silenced=False)
    clock.advance(2 * HOUR - 1)
    watcher.observe(1, alone=True, silenced=False)
    assert watcher.due() == {}
    clock.advance(1)
    assert watcher.due() == {1: AfkReason.ALONE}


def test_alguem_entrar_zera_o_sozinho(setup):
    watcher, clock = setup
    watcher.observe(1, alone=True, silenced=False)
    clock.advance(HOUR)
    watcher.observe(1, alone=False, silenced=False)  # alguém entrou...
    watcher.observe(1, alone=True, silenced=False)  # ...e saiu logo depois
    clock.advance(HOUR + 30 * MINUTE)
    assert watcher.due() == {}
    clock.advance(30 * MINUTE)
    assert watcher.due() == {1: AfkReason.ALONE}


def test_mutado_por_30_minutos_vai_para_o_afk(setup):
    watcher, clock = setup
    watcher.observe(1, alone=False, silenced=True)
    clock.advance(30 * MINUTE)
    assert watcher.due() == {1: AfkReason.SILENCED}


def test_desmutar_zera_o_mutado(setup):
    watcher, clock = setup
    watcher.observe(1, alone=False, silenced=True)
    clock.advance(29 * MINUTE)
    watcher.observe(1, alone=False, silenced=False)
    watcher.observe(1, alone=False, silenced=True)
    clock.advance(29 * MINUTE)
    assert watcher.due() == {}


def test_observar_de_novo_nao_reinicia_o_cronometro(setup):
    watcher, clock = setup
    watcher.observe(1, alone=False, silenced=True)
    clock.advance(20 * MINUTE)
    watcher.observe(1, alone=False, silenced=True)
    clock.advance(10 * MINUTE)
    assert watcher.due() == {1: AfkReason.SILENCED}


def test_mutado_tem_prioridade_quando_os_dois_valem(setup):
    watcher, clock = setup
    watcher.observe(1, alone=True, silenced=True)
    clock.advance(3 * HOUR)
    assert watcher.due() == {1: AfkReason.SILENCED}


def test_forget_e_tracked_users(setup):
    watcher, clock = setup
    watcher.observe(1, alone=True, silenced=False)
    watcher.observe(2, alone=False, silenced=True)
    assert watcher.tracked_users == {1, 2}
    watcher.forget(1)
    clock.advance(3 * HOUR)
    assert watcher.due() == {2: AfkReason.SILENCED}
    watcher.clear()
    assert watcher.tracked_users == set()


def test_na_call_com_gente_e_falando_nunca_vence(setup):
    watcher, clock = setup
    watcher.observe(1, alone=False, silenced=False)
    clock.advance(10 * HOUR)
    assert watcher.due() == {}
