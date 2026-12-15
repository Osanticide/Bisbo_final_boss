"""Uso:
    python -m mhdados importar [--pasta mh_dados] [--so mhdb,wiki,kiranico,mhst2,imagens]
    python -m mhdados adaptar  [--pasta mh_dados] [--etapa 1]
    python -m mhdados exportar [--pasta mh_dados]
    python -m mhdados status   [--pasta mh_dados]
    python -m mhdados catalogo --estudio estudio_monstros.json [--pasta mh_dados] [--saida ../bisbo/catalog/monster_hunting]
"""
import argparse
import datetime as dt
import sys
import zipfile
from pathlib import Path

from . import VERSAO, catalogo, etapa1_armaduras, fonte_kiranico, fonte_mhdb, fonte_mhst2, fonte_wiki, imagens
from .arquivos import gravar_json, ler_json
from .rede import Rede

ETAPAS = ("mhdb", "wiki", "kiranico", "mhst2", "imagens")

try:
    from rich.console import Console
    _console = Console()
except ImportError:  # rich e opcional: sem ele, mensagens simples
    _console = None


def criar_log(pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    arq = open(pasta / "importacao.log", "a", encoding="utf-8")

    def log(msg):
        linha = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
        arq.write(linha + "\n")
        arq.flush()
        if _console:
            cor = "red" if "ERRO" in msg else ("yellow" if "falhou" in msg else None)
            _console.print(linha, style=cor, highlight=False)
        else:
            print(linha, flush=True)
    return log


def cmd_importar(args):
    pasta = Path(args.pasta)
    escolhidas = ETAPAS if not args.so else tuple(s.strip() for s in args.so.split(","))
    for s in escolhidas:
        if s not in ETAPAS:
            sys.exit(f"Etapa desconhecida: {s}. Use: {', '.join(ETAPAS)}")
    for sub in ("bruto", "regras", "relatorios", "imagens"):
        (pasta / sub).mkdir(parents=True, exist_ok=True)

    log = criar_log(pasta)
    rede = Rede(log, pausa_padrao=0.3, pausas_por_site={
        "monsterhunterwiki.org": 0.6,
        "mhwilds.kiranico.com": 1.5,
        "mhst.kiranico.com": 1.5,
    })
    manifesto = ler_json(pasta / "manifesto.json", {}) or {}
    manifesto.setdefault("fontes", {})
    manifesto["versao_app"] = VERSAO
    inicio = dt.datetime.now()
    log(f"mhdados {VERSAO}: importando {', '.join(escolhidas)} para {pasta.resolve()}")

    ordem = [e for e in ETAPAS if e in escolhidas]  # imagens precisa do MHDB e da wiki antes
    funcoes = {
        "mhdb": lambda: fonte_mhdb.importar(rede, pasta, log),
        "wiki": lambda: fonte_wiki.importar(rede, pasta, log),
        "kiranico": lambda: fonte_kiranico.importar(rede, pasta, log),
        "mhst2": lambda: fonte_mhst2.importar(rede, pasta, log),
        "imagens": lambda: imagens.importar(rede, pasta, log),
    }
    for etapa in ordem:
        log(f"--- {etapa} ---")
        resumo = funcoes[etapa]()
        resumo["importado_em"] = dt.datetime.now().isoformat(timespec="seconds")
        manifesto["fontes"][etapa] = resumo
        gravar_json(pasta / "manifesto.json", manifesto)

    erros = sum(len(manifesto["fontes"].get(e, {}).get("erros", [])) for e in ordem)
    minutos = (dt.datetime.now() - inicio).total_seconds() / 60
    log(f"Pronto em {minutos:.1f} min: {rede.baixados} downloads, {rede.bytes / 1e6:.1f} MB, {erros} erros.")
    log("Para enviar ao Claude: python -m mhdados exportar")


ADAPTAR = {"1": etapa1_armaduras.adaptar}


def cmd_adaptar(args):
    pasta = Path(args.pasta)
    log = criar_log(pasta)
    log(f"mhdados {VERSAO}: adaptando etapa {args.etapa}")
    ADAPTAR[args.etapa](pasta, log)
    manifesto = ler_json(pasta / "manifesto.json", {}) or {}
    manifesto.setdefault("etapas", {})[args.etapa] = dt.datetime.now().isoformat(timespec="seconds")
    manifesto["versao_app"] = VERSAO
    gravar_json(pasta / "manifesto.json", manifesto)
    log("Pronto. Base em provisorio.sqlite e relatorio em relatorios/.")


def cmd_exportar(args):
    pasta = Path(args.pasta)
    if not (pasta / "manifesto.json").exists():
        sys.exit("Nao achei manifesto.json. Rode 'importar' primeiro.")
    nome = Path(f"mh_dados_{dt.datetime.now():%Y%m%d_%H%M}.zip")
    with zipfile.ZipFile(nome, "w", zipfile.ZIP_DEFLATED) as z:
        for arq in sorted(pasta.rglob("*")):
            if arq.is_file() and not arq.name.endswith(".tmp"):
                z.write(arq, arq.relative_to(pasta.parent))
    print(f"Pacote criado: {nome.resolve()} ({nome.stat().st_size / 1e6:.1f} MB)")


def cmd_status(args):
    m = ler_json(Path(args.pasta) / "manifesto.json")
    if not m:
        sys.exit("Ainda nao ha importacao nesta pasta.")
    print(f"mhdados {m.get('versao_app')}")
    for fonte, r in m.get("fontes", {}).items():
        erros = len(r.get("erros", []))
        print(f"- {fonte}: importado em {r.get('importado_em')}, {erros} erros")


def cmd_catalogo(args):
    try:
        catalogo.gerar(args.estudio, args.pasta, args.saida)
    except catalogo.ErroCatalogo as e:
        sys.exit(str(e))
    print("Pronto. Rode os testes do bot (pytest) antes de commitar.")


def main():
    p = argparse.ArgumentParser(prog="mhdados", description="App de dados do Monster Hunting")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("importar", help="baixa os dados das fontes")
    pi.add_argument("--pasta", default="mh_dados")
    pi.add_argument("--so", help="so algumas etapas, separadas por virgula: " + ",".join(ETAPAS))
    pe = sub.add_parser("exportar", help="compacta a pasta em .zip para enviar")
    pe.add_argument("--pasta", default="mh_dados")
    pa = sub.add_parser("adaptar", help="converte os dados brutos para o formato do jogo")
    pa.add_argument("--pasta", default="mh_dados")
    pa.add_argument("--etapa", default="1", choices=sorted(ADAPTAR))
    ps = sub.add_parser("status", help="mostra o que ja foi importado")
    ps.add_argument("--pasta", default="mh_dados")
    pc = sub.add_parser("catalogo", help="gera os catalogos TOML do bot a partir do Estudio")
    pc.add_argument("--estudio", required=True, help="JSON exportado do Estudio de monstros")
    pc.add_argument("--pasta", default="mh_dados")
    pc.add_argument("--saida", default=str(Path(__file__).resolve().parents[2] / "bisbo" / "catalog" / "monster_hunting"))
    args = p.parse_args()
    {"importar": cmd_importar, "adaptar": cmd_adaptar, "exportar": cmd_exportar,
     "status": cmd_status, "catalogo": cmd_catalogo}[args.cmd](args)


if __name__ == "__main__":
    main()
