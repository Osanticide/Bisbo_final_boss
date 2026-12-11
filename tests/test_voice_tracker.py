from bisbo.profiles.voice_tracker import VoiceTracker


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_tracker():
    clock = FakeClock()
    return VoiceTracker(clock=clock), clock


def test_entrar_e_sair_conta_o_tempo():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(90)
    tracker.leave(1)
    assert tracker.collect() == {1: 90}
    assert tracker.collect() == {}


def test_coleta_inclui_quem_continua_em_call():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(60)
    assert tracker.collect() == {1: 60}
    clock.advance(30)
    assert tracker.collect() == {1: 30}
    assert tracker.active_users == {1}


def test_fracao_de_segundo_nao_se_perde_entre_coletas():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(10.6)
    assert tracker.collect() == {1: 10}
    clock.advance(10.6)
    # 0,6 + 10,6 = 11,2 -> 11 segundos
    assert tracker.collect() == {1: 11}


def test_entrar_duas_vezes_nao_reinicia_a_contagem():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(30)
    tracker.join(1)  # ex.: trocou de canal
    clock.advance(30)
    tracker.leave(1)
    assert tracker.collect() == {1: 60}


def test_sair_sem_ter_entrado_e_ignorado():
    tracker, _ = make_tracker()
    tracker.leave(42)
    assert tracker.collect() == {}


def test_resync_comeca_e_encerra_sessoes():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(20)
    tracker.resync([2])  # 1 saiu enquanto o bot estava fora, 2 já estava em call
    assert tracker.active_users == {2}
    clock.advance(10)
    assert tracker.collect() == {1: 20, 2: 10}


def test_restore_devolve_segundos_para_a_fila():
    tracker, clock = make_tracker()
    tracker.join(1)
    clock.advance(60)
    collected = tracker.collect()
    tracker.restore(collected)  # ex.: o banco falhou
    clock.advance(5)
    assert tracker.collect() == {1: 65}
