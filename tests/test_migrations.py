import pytest

from bisbo.database.migrations import MigrationError, discover_migrations


def test_migracoes_do_projeto_sao_validas():
    migrations = discover_migrations()
    assert migrations, "Nenhuma migração encontrada."
    assert migrations[0].version == 1
    assert migrations[0].name == "profiles"


def test_ordena_por_numero(tmp_path):
    (tmp_path / "010_b.sql").write_text("")
    (tmp_path / "002_a.sql").write_text("")
    assert [m.version for m in discover_migrations(tmp_path)] == [2, 10]


def test_nome_invalido(tmp_path):
    (tmp_path / "perfis.sql").write_text("")
    with pytest.raises(MigrationError):
        discover_migrations(tmp_path)


def test_numero_repetido(tmp_path):
    (tmp_path / "001_a.sql").write_text("")
    (tmp_path / "001_b.sql").write_text("")
    with pytest.raises(MigrationError):
        discover_migrations(tmp_path)
