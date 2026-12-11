import random

import pytest

from bisbo.texts import TextError, load_texts

SPEC = {
    "demo.greeting": frozenset({"nome"}),
    "demo.section.title": frozenset(),
}


def write(tmp_path, content: str, name: str = "demo.toml"):
    (tmp_path / name).write_text(content, encoding="utf-8")


def test_textos_do_projeto_sao_validos():
    texts = load_texts()
    assert texts.unknown_keys == []
    assert texts.get("profile.view.title", nome="Fulano") == "Perfil de Fulano"


def test_le_secoes_e_preenche_campos(tmp_path):
    write(tmp_path, 'greeting = "Oi, {nome}!"\n[section]\ntitle = "Título"\n')
    texts = load_texts(tmp_path, SPEC)
    assert texts.get("demo.greeting", nome="Ana") == "Oi, Ana!"
    assert texts.get("demo.section.title") == "Título"


def test_lista_sorteia_uma_opcao(tmp_path):
    write(tmp_path, 'greeting = ["A {nome}", "B {nome}"]\n[section]\ntitle = "T"\n')
    texts = load_texts(tmp_path, SPEC, rng=random.Random(1))
    results = {texts.get("demo.greeting", nome="x") for _ in range(50)}
    assert results == {"A x", "B x"}


def test_chaves_duplas_viram_chave_literal(tmp_path):
    write(tmp_path, 'greeting = "{{literal}} {nome}"\n[section]\ntitle = "T"\n')
    assert load_texts(tmp_path, SPEC).get("demo.greeting", nome="x") == "{literal} x"


def test_texto_ausente(tmp_path):
    write(tmp_path, 'greeting = "Oi"\n')
    with pytest.raises(TextError, match="demo.section.title: texto ausente"):
        load_texts(tmp_path, SPEC)


def test_campo_que_nao_existe(tmp_path):
    write(tmp_path, 'greeting = "Oi {nomee}"\n[section]\ntitle = "T"\n')
    with pytest.raises(TextError, match=r"campo \{nomee\} não existe"):
        load_texts(tmp_path, SPEC)


def test_acesso_a_atributo_nao_e_permitido(tmp_path):
    write(tmp_path, 'greeting = "{nome.upper}"\n[section]\ntitle = "T"\n')
    with pytest.raises(TextError):
        load_texts(tmp_path, SPEC)


def test_chave_sem_par(tmp_path):
    write(tmp_path, 'greeting = "Oi {nome"\n[section]\ntitle = "T"\n')
    with pytest.raises(TextError, match="sem par"):
        load_texts(tmp_path, SPEC)


def test_lista_vazia_ou_tipo_errado(tmp_path):
    write(tmp_path, "greeting = []\n[section]\ntitle = 3\n")
    with pytest.raises(TextError) as error:
        load_texts(tmp_path, SPEC)
    assert "demo.greeting" in str(error.value)
    assert "demo.section.title" in str(error.value)


def test_toml_quebrado(tmp_path):
    write(tmp_path, 'greeting = "sem fechar\n')
    with pytest.raises(TextError, match="arquivo inválido"):
        load_texts(tmp_path, SPEC)


def test_chave_desconhecida_vira_aviso(tmp_path):
    write(tmp_path, 'greeting = "Oi"\nextra = "x"\n[section]\ntitle = "T"\n')
    assert load_texts(tmp_path, SPEC).unknown_keys == ["demo.extra"]


def test_texto_acima_do_limite_do_discord(tmp_path):
    write(tmp_path, 'greeting = "Oi"\n[section]\ntitle = "' + "x" * 46 + '"\n')
    with pytest.raises(TextError, match="o máximo é 45"):
        load_texts(tmp_path, SPEC, limits={"demo.section.title": 45})


def test_limite_vale_para_cada_opcao_da_lista(tmp_path):
    write(tmp_path, 'greeting = "Oi"\n[section]\ntitle = ["curto", "' + "x" * 46 + '"]\n')
    with pytest.raises(TextError):
        load_texts(tmp_path, SPEC, limits={"demo.section.title": 45})
