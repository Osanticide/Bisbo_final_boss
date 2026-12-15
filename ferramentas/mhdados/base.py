"""Base provisoria (SQLite), separada do PostgreSQL do bot."""
import json
import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cacador (
    chave  TEXT PRIMARY KEY,
    valor  REAL NOT NULL,
    origem TEXT
);
CREATE TABLE IF NOT EXISTS armaduras (
    id          INTEGER PRIMARY KEY,
    monstro     TEXT,
    rank_jogo   TEXT NOT NULL,      -- 'baixo' | 'alto' | 'inicial'
    tier        TEXT NOT NULL,
    set_jogo    TEXT,
    rank        INTEGER NOT NULL,   -- 1, 2 ou 3
    vida        INTEGER NOT NULL,
    defesa      INTEGER NOT NULL,
    reducao_defesa REAL NOT NULL,   -- defesa / (100 + defesa)
    fogo TEXT, agua TEXT, gelo TEXT, trovao TEXT, dragao TEXT,  -- 'resiste' | 'neutro' | 'fraco'
    jogo_resist TEXT,               -- soma das pecas no jogo (JSON)
    origem      TEXT,               -- de onde veio cada valor (JSON)
    revisar     TEXT                -- motivo, se precisa revisar
);
"""


def abrir(pasta):
    con = sqlite3.connect(Path(pasta) / "provisorio.sqlite")
    con.executescript(ESQUEMA)
    return con


def gravar_armaduras(con, linhas, cacador):
    con.execute("DELETE FROM armaduras")
    con.execute("DELETE FROM cacador")
    for chave, (valor, origem) in cacador.items():
        con.execute("INSERT INTO cacador VALUES (?,?,?)", (chave, valor, origem))
    cols = ["monstro", "rank_jogo", "tier", "set_jogo", "rank", "vida", "defesa", "reducao_defesa",
            "fogo", "agua", "gelo", "trovao", "dragao", "jogo_resist", "origem", "revisar"]
    for ln in linhas:
        valores = [json.dumps(ln[c], ensure_ascii=False) if isinstance(ln.get(c), (dict, list)) else ln.get(c)
                   for c in cols]
        con.execute(f"INSERT INTO armaduras ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", valores)
    con.commit()
