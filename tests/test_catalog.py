from decimal import Decimal as D

import pytest

from bisbo.catalog import CatalogError, load_titles


def write(tmp_path, content: str):
    path = tmp_path / "titles.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_catalogo_do_projeto_e_valido():
    catalog = load_titles()
    levels = [t.level for t in catalog.level_titles()]
    assert levels == list(range(10, 101, 10))
    for_sale = [t for t in catalog.all() if t.price is not None]
    assert len(for_sale) == 8
    assert all(D("500") <= t.price <= D("1000") for t in for_sale)


def test_le_titulo_a_venda_e_de_nivel(tmp_path):
    path = write(
        tmp_path,
        """
[titulos.a]
nome = "A"
descricao = "desc"
preco = 750.5

[titulos.n10]
nome = "Dez"
nivel = 10
""",
    )
    catalog = load_titles(path)
    a = catalog.get("a")
    assert (a.name, a.price, a.level, a.in_shop) == ("A", D("750.50"), None, True)
    assert catalog.get("n10").is_level_title
    assert catalog.get("nao_existe") is None
    assert catalog.get(None) is None


def test_ordem_da_loja_preco_depois_nivel(tmp_path):
    path = write(
        tmp_path,
        """
[titulos.caro]
nome = "Caro"
preco = 900
[titulos.n20]
nome = "Vinte"
nivel = 20
[titulos.barato]
nome = "Barato"
preco = 500
[titulos.n10]
nome = "Dez"
nivel = 10
[titulos.escondido]
nome = "Escondido"
preco = 1
na_loja = false
""",
    )
    catalog = load_titles(path)
    assert [t.key for t in catalog.shop_titles()] == ["barato", "caro", "n10", "n20"]
    assert [t.key for t in catalog.unlocked_by(15)] == ["n10"]
    assert catalog.get("escondido") is not None  # quem tem continua tendo


@pytest.mark.parametrize(
    ("block", "message"),
    [
        ('nome = "X"', "preco OU nivel"),
        ('nome = "X"\npreco = 10\nnivel = 10', "preco OU nivel"),
        ("preco = 10", "falta o nome"),
        ('nome = "' + "x" * 41 + '"\npreco = 10', "mais de 40"),
        ('nome = "X"\npreco = 10.555', "2 casas"),
        ('nome = "X"\npreco = 0', "mínimo"),
        ('nome = "X"\npreco = "dez"', "precisa ser um número"),
        ('nome = "X"\nnivel = 0', "inteiro a partir de 1"),
        ('nome = "X"\npreco = 1\nna_loja = "sim"', "true ou false"),
        ('nome = "X"\npreco = 1\ncor = "azul"', "campo desconhecido"),
    ],
)
def test_erros_de_preenchimento(tmp_path, block, message):
    path = write(tmp_path, f"[titulos.x]\n{block}\n")
    with pytest.raises(CatalogError, match=message):
        load_titles(path)


def test_identificador_invalido(tmp_path):
    path = write(tmp_path, '[titulos."Meu Título"]\nnome = "X"\npreco = 1\n')
    with pytest.raises(CatalogError, match="identificador"):
        load_titles(path)


def test_dois_titulos_no_mesmo_nivel(tmp_path):
    path = write(tmp_path, '[titulos.a]\nnome = "A"\nnivel = 10\n[titulos.b]\nnome = "B"\nnivel = 10\n')
    with pytest.raises(CatalogError, match="nível 10 já é"):
        load_titles(path)
