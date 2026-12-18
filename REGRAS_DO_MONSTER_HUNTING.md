# Regras do Monster Hunting

Documento interno do Bisbo Final Boss. Vale para tudo o que mexe no
Monster Hunting: um monstro novo, uma arma, uma região, um status, um item,
um comando, uma tela.

Ele **soma** ao `REGRAS_DE_MECANICAS.md`, não o substitui. A checklist de lá
continua obrigatória; aqui ficam as regras próprias do Monster Hunting e as
respostas que já demos, para servir de modelo.

---

## 0. Onde mora cada coisa

| O quê | Onde | Quem edita |
|---|---|---|
| Decisões definitivas | Doc "Monster Hunting — Guia de decisões" | Claude, depois que o Henrique decide |
| Golpes, Especiais e passivas das armas | Doc "Monster Hunting — Armas (decisões)" | idem |
| Planejamento do app de dados | Doc "Monster Hunting — App de dados (planejamento)" | idem |
| Kits dos monstros, imagens e nomes | Estúdio de monstros (página publicada) | Henrique |
| Dados brutos, regras de adaptação e base provisória | `ferramentas/mhdados/` e a pasta `mh_dados/` | Claude escreve o código; Henrique roda |
| Dados que o bot usa | catálogos TOML em `bisbo/catalog/monster_hunting/` | **gerados** por `python -m mhdados catalogo`, nunca editados à mão |
| Decisões fixas do gerador (tipos de arma, itens da bolsa) | `ferramentas/mhdados/catalogo.py` | Claude, depois que o Henrique decide |
| Ícones e renders dos monstros, **por região** (os ícones viram emojis `mh_<região>_<monstro>`) | `bisbo/assets/<região>/monster_icons/<chave>.png` (128×128, menos de 256 KB) e `bisbo/assets/<região>/monster_renders/<chave>.png` | Henrique garimpa; Claude prepara |
| Ícones das armas (emojis `mh_wpn_<tipo>`) | `bisbo/assets/weapon_icons/<tipo>.png`, 128×128 | Henrique garimpa; Claude prepara |
| Ícones do HUD da caçada e das outras telas (emojis `mh_hud_<nome>`) | `bisbo/assets/hud_icons/<nome>.png`, 128×128, desenhados por `ferramentas/hud/draw_icons.py` | Claude |
| Regras escondidas | `REGRAS_DA_CASA.txt` | Claude, junto com o código |

Regras:

- O Guia guarda **só decisões definitivas**. O que está em aberto não entra.
- Monstro repetido em outra região (o Rathalos do Rise) tem ícone e render próprios
  daquela região. Sem o arquivo, fica sem: o bot avisa no log quando liga.
- Um catálogo gerado nunca é editado à mão. Mudou um dado? Muda na origem
  (Estúdio ou regras do app) e gera de novo.
- Mudou um número no código? Atualiza o Guia na mesma entrega.

---

## 1. Pilares

Os pilares decidem qualquer empate. Estão no Guia; em resumo:

1. **Cadastro feito à mão, com ajuda.** O Claude puxa e pré-preenche; o
   Henrique decide e registra. Nada entra direto de uma base externa.
2. **Um motor de combate só** para Caçada, Showdown, torre e PvP.
3. **Todo ganho de CP tem um gasto correspondente.**
4. **O RNG nunca é injusto contra o jogador.** Pode ser cruel, não roubado.
   Exceção consciente: se os dois zerarem a vida no mesmo turno, o caçador perde.
5. **As bases externas são ponto de partida, não dependência.** Os dados
   viram nossos (Estúdio, catálogos, banco). O bot nunca chama uma API externa
   para funcionar.

---

## 2. Como uma mudança nasce

Toda mudança de jogo passa pelo mesmo ciclo:

**puxar dados → adaptar com valores chutados → simular → relatório → decidir → congelar**

1. **Rodada de perguntas** com propostas: cada pergunta vem com opções e a
   recomendada marcada com ★. O Henrique responde pelo número.
2. **Discordar é obrigatório** quando houver motivo: o Claude diz o que acha
   e por quê, e o Henrique decide.
3. **Simulação antes de congelar.** Nenhum número de combate entra sem rodar
   no simulador contra as referências da seção 3.
4. **Decidiu, registra.** A decisão vai para o Guia (ou para o doc de Armas)
   antes do código.
5. **Uma parte por vez.** Nada é escrito nem commitado sem pedido.

---

## 3. Referências de balanceamento

Toda arma, monstro ou regra nova é medida contra estes números. Se a
simulação sair deles, ou se muda a coisa nova ou se decide mudar a referência
(e aí o Guia é atualizado).

| Referência | Valor |
|---|---|
| Duração da luta | ~16 turnos com arma rank 2 do tier do monstro; chefes ~20; Zoh Shia ~21 |
| Cada rank de arma | +20% de dano; a luta encurta ~15% |
| Cada rank de armadura | +10% de vida e de defesa |
| Poder da arma (dano base) | 300 no rank 1 do tier 1 (100% de potência); a ficha chama de "Poder" |
| Multiplicador do tier | 1,00 · 1,12 · 1,24 · 1,36 · 1,48 · 1,70 · 1,82 · 1,94 · 2,06 · 2,18 · Temperados 2,35 |
| Vida do monstro | 4.000 × multiplicador do tier × classe (Comum 1,0 · Forte 1,12 · Chefe 1,2 · Final 1,3) |
| Classe Forte | vida base no jogo de 5.200 ou mais |
| Vida do caçador | 500 base + armadura (500 × tier × rank no tier 1 rank 1) |
| Defesa | 25 no tier 1 rank 1; reduz o dano físico em defesa ÷ (100 + defesa), fora do limite de 75% |
| Golpe do monstro | um golpe de 100% tira 9,5% da vida total do caçador com armadura rank 2 do tier |
| Dano médio do kit | o kit fica como o Henrique montou; só os alvos fixos são ajustados (Zoh Shia 131%; Arkveld, Lagiacrus, Seregios e Gore Magala 125%; Rey Dau e Mizutsune 120%) |
| Resultado esperado | 97% a 99% de vitória com rank 2; a dificuldade aparece no consumo de itens (0,9 a 2,3 poções por luta) antes das estrelas |
| Fator de potência das armas | calibrado no motor (`bisbo/hunting/engine`) para todas matarem no mesmo número de turnos: monstros do tier 1, arma rank 2 sem atributo, alvo de 16 turnos, jogador automático "mediano" (tabela no doc de Armas e em `ferramentas/mhdados/catalogo.py`) |

### Ao criar uma arma nova

- Kit no formato das outras: 4 golpes + Especial, o Trocar modo no lugar fixo
  quando houver modos, 2 buffs e 2 debuffs passivos, estilo de evasão
  (Bloqueio ou Esquiva) e vida própria (em % da vida total).
- Calibrar o fator de potência no simulador até a arma matar no mesmo número
  de turnos que as outras.
- Conferir o pico de dano (golpes acima de ~500% chamam atenção).

### Ao criar um monstro novo

- [ ] Região e tier em cada rank (um tier só por rank).
- [ ] Classe: Forte se a vida base no jogo for de 5.200 ou mais.
- [ ] Tendência: Bloqueio (feras e brutos) ou Esquiva (voadores, serpentes, ágeis), 70/30.
- [ ] Kit no Estúdio, com pelo menos 1 Especial (2 usos, ~200%) e "Kit revisado".
- [ ] Elemento e status vindos do jogo.
- [ ] Ícone e render no Estúdio.
- [ ] Nomes dos materiais (em inglês, os do jogo).
- [ ] Armadura e armas: só as que existem no jogo para aquele rank.
- [ ] Simulação contra as 14 armas no tier dele.

### Ao criar uma região nova (Rise, World)

- O nível do caçador é global; a progressão de tier é por região.
- 5 tiers de Rank Baixo, 5 de Rank Alto e Temperados, cada tier com chefe fixo.
- Os dados passam pelo app de dados (nova fonte se preciso) e pelo Estúdio.
- Ícones e renders vão para `bisbo/assets/<região>/`, nunca reaproveitados de outra região.

---

## 4. Combate

- **Status:** existem só 5 (veneno, sono, paralisia, sangramento, explosão).
  Concussão, perder a ação, proteções e buffs são **efeitos**, não status.
- No caçador, só o Especial aplica status. No monstro, qualquer golpe do kit
  pode aplicar, com a chance do kit.
- Um status por vez; o mesmo não renova; um diferente substitui.
- Elemento muda dano, nunca causa status.
- **Por um fio:** uma vez por caçada, o golpe que mataria o caçador às vezes deixa
  1 de vida. A chance é metade da vida que ele já tirou do monstro (monstro com 20%
  de vida = 40%; inteiro = 0). Quando acontece, a Adrenalina dá +10% de dano por 2
  turnos. A fórmula é pública.
- Um número novo de status, dano ou chance passa pela seção 3.

---

## 5. Dinheiro (CP)

### Como está hoje

| Mecânica | Sai de | Vai para |
|---|---|---|
| Fabricação e upgrade | plano da loja (carteira → banco → os dois) | carteira do Bisbo |
| Loja de itens do `/camp` | plano da loja | carteira do Bisbo |
| Missão de promoção | plano da loja | carteira do Bisbo; na derrota, metade volta |
| Venda de material e equipamento ao bot | criado na hora | carteira |
| Devolução de metade da promoção perdida | criado na hora | carteira |
| Investigação (quando entrar) | plano da loja | carteira do Bisbo |

Regras:

- Caçar **não dá CP direto**. O CP vem da venda do que se dropou.
- Toda movimentação tem `EntryKind` próprio, com texto e emoji no `economy.toml`.
- Preços seguem as fórmulas do Guia (fabricação: 850 × tier × 1 / 1,8 / 3;
  upgrade: 75% do rank novo; material: 2% do custo da arma do rank dele).
- Fonte nova de CP só entra com ralo à altura (pilar 3).

---

## 6. XP

| Mecânica | XP |
|---|---|
| Caçada vencida: XP de caçador | 80 × (1 + 0,3 × (tier − 1)) × estrelas (1,00 · 1,19 · 1,38 · 1,56 · 1,75) × (1 + 0,02 × níveis acima do piso, até 10) |
| Caçada vencida: XP de perfil (social) | o dobro do ritmo da voz: 25 + 3 por tier acima do 1º (Temperados: 55) |
| Missão de promoção vencida | XP de caçador em dobro |
| Derrota, desistência ou pausa expirada | nada |

O XP de perfil passa pelo `ProfileService.add_xp`; o aviso de nível sai na
thread da caçada.

---

## 7. Comandos e telas

- Quatro árvores, nomes em inglês:
  - `/hunt`: a caçada e o que gira em torno dela;
  - `/hunter`: o caçador (ficha, bolsa, inventário, equipamento);
  - `/camp`: o acampamento, um menu central (forja, loja e o que vier);
  - `/weapon`: o guia de cada tipo de arma.
- Tudo funciona **só no canal de caçada** (`HUNT_CHANNEL_ID` no `.env`);
  cada caçada abre uma thread própria.
- Nada no Monster Hunting funciona antes de `/hunter profile create`.
- Interface em Components V2 (discord.py 2.6+). O container usa a cor de
  perfil da pessoa, como os embeds do bot.
- **Quem vê o quê:** a luta é pública na thread (só o dono clica); ficha
  dos outros é pública; inventário, bolsa, forja, loja e erros só para quem usou.
- **Anúncios** no canal de caçada: promoção de tier e equipamento rank 3 fabricado.
- **Guia:** `/hunt guide`, em páginas. Não mente, mas omite as regras escondidas.
- **Guia das armas:** `/weapon guide [arma]`, só para quem usou: abas Visão geral,
  Golpes e Especial, e um menu para trocar de arma. O botão 📖 Guia da arma da
  própria ficha abre o da arma equipada.
- Nomes de monstros, armas, armaduras, materiais e itens: os reais do jogo,
  em inglês. Textos do bot: português, em TOML, registrados no `spec.py`.
- Limites do Discord: 40 componentes por mensagem; rótulos e títulos de
  modal até 45 caracteres; botões até 80; menus até 150.

---

## 8. Dados e catálogos

- Monstros, armas, armaduras, materiais e itens ficam em catálogos TOML
  gerados (seção 0) e conferidos quando o bot liga.
- O identificador de um item **nunca muda** depois que alguém o usou.
- Para tirar um item de uso: `ativo = false`, nunca apagar.
- Imagens: guardadas uma vez; os emojis do bot são criados por script.

---

## 9. Banco e tempo

- Toda luta em andamento fica no banco e sobrevive a um reinício.
- Um jogador tem no máximo uma caçada ativa.
- Caçada pausada expira em 24 horas como derrota; uma checagem roda a cada
  poucos minutos e quando o bot liga.
- Derrota, desistência e pausa expirada: 5 minutos de cooldown no `/hunt`.
- Itens usados saem do estoque na hora em que são usados, qualquer que seja o resultado.
- Se o bot reiniciar no meio da luta, ela continua de onde parou, com o turno recomeçando
  em 45 segundos cheios.
- No fim, o resumo sai numa mensagem nova na thread; 5 minutos depois, a thread é
  trancada e arquivada.
- Histórico detalhado por 15 dias; depois, só a contagem por monstro e região.
- Migrações novas a partir de `014_`; uma migração que já rodou nunca é editada.

---

## 10. Regras escondidas

Vão para o `REGRAS_DA_CASA.txt` (seção do Monster Hunting), nunca para o guia:

- a vantagem escondida do caçador nos tiers baixos;
- como a IA lê as últimas ações do jogador e o peso de cada estrela;
- os pesos de escolha dos golpes do monstro.

---

## 11. Entrega

- Código, textos, catálogos gerados, migração, testes (`pytest`) e README.
- O motor de combate é puro (sem Discord e sem banco) e aceita semente de
  sorteio, para os testes serem repetíveis.
- O motor e o simulador usam as mesmas regras; uma mudança em um entra no outro.
- `REGRAS_DA_CASA.txt` e o Guia atualizados quando mexerem em números.

---

## Checklist rápido do Monster Hunting

Use junto com a checklist do `REGRAS_DE_MECANICAS.md`:

- [ ] Passou pela rodada de perguntas, com ★ e com a decisão do Henrique?
- [ ] Respeita os 5 pilares?
- [ ] Foi simulado contra as referências da seção 3?
- [ ] A decisão está no Guia (ou no doc de Armas)?
- [ ] O dado nasce no Estúdio ou nas regras do app, e o catálogo foi gerado?
- [ ] Nomes reais do jogo, em inglês? Textos em TOML e no `spec.py`?
- [ ] Qual árvore de comando (`/hunt`, `/hunter`, `/camp`)? Funciona só no canal de caçada?
- [ ] Quem vê? Tem anúncio?
- [ ] Mexe em CP? Qual `EntryKind`? Qual ralo?
- [ ] Dá XP de caçador ou de perfil? Quanto?
- [ ] Precisa de migração? O estado sobrevive a um reinício?
- [ ] Tem regra escondida? Foi para o `REGRAS_DA_CASA.txt`?
- [ ] Motor e simulador continuam iguais?
- [ ] Testes, README e Guia atualizados?
