# mhdados — app de dados do Monster Hunting

Ferramenta do Bisbo Final Boss que puxa os dados do Monster Hunter Wilds de várias
fontes para a gente analisar e calibrar o jogo. Já tem a **etapa 0 (importação)** e a
**etapa 1 (caçador e armaduras, lote 2)**.

## Instalação (uma vez)

Dentro da pasta `ferramentas/`:

```
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

No Linux, troque a segunda linha por `source .venv/bin/activate`.

## Uso

Sempre dentro de `ferramentas/`, com o ambiente ativado:

```
python -m mhdados importar
python -m mhdados exportar
```

- `importar` baixa tudo para a pasta `mh_dados/`. A primeira vez demora (as imagens
  são a parte mais pesada). Se cair no meio, é só rodar de novo: as imagens já baixadas
  são puladas.
- `importar --so mhdb,wiki` roda só algumas etapas (`mhdb`, `wiki`, `kiranico`, `mhst2`, `imagens`).
- `importar --so mhst2` baixa a base de Monster Hunter Stories 2 do Kiranico (golpes e monstros), usada como sugestão de ataques.
- `exportar` cria um `mh_dados_DATA.zip` para mandar para o Claude.
- `status` mostra o que já foi importado e quantos erros cada fonte teve.
- `adaptar --etapa 1` converte as armaduras do MHDB para o formato do jogo e grava a
  base provisória (`provisorio.sqlite`) e o relatório (`relatorios/etapa1_armaduras.json`).
  Na primeira vez, copia os valores chutados para `regras/etapa1_armaduras.json`: dá para
  editar esse arquivo e rodar de novo, sem mexer no código.

### Wiki

A monsterhunterwiki.org bloqueia downloads automáticos (erro 403), e o app não contorna isso.
Por enquanto, rode `importar --so mhdb,kiranico`. Os módulos da wiki que a gente precisar são
abertos no navegador e salvos à mão em `mh_dados/bruto/wiki/MHWilds/data/Monsters/`.

## O que vem na pasta `mh_dados/`

| Pasta ou arquivo | Conteúdo |
| --- | --- |
| `bruto/mhdb/` | Respostas da API do MHDB (monstros, armaduras, armas, itens...) |
| `bruto/wiki/` | Módulos de dados da monsterhunterwiki.org (ataques, drops, status...) |
| `bruto/kiranico/` | HTML das páginas de monstros do Kiranico, só como reserva |
| `imagens/` | Ícones e renders dos monstros e renders das armas, com `indice.json` |
| `regras/` | Valores chutados e regras de adaptação de cada etapa, editáveis |
| `relatorios/` | Resultado de cada etapa |
| `provisorio.sqlite` | Base provisória no formato do jogo (separada do PostgreSQL do bot) |
| `manifesto.json` | Versão do app, data e resumo de cada fonte, com os erros |
| `importacao.log` | Registro completo da execução |

A pasta não depende do computador: pode ser copiada e usada em outro lugar.
