# Regras para criar mecânicas novas

Documento interno do Bisbo Final Boss. Antes de criar qualquer coisa nova
(um jogo, um emprego, uma loja, um evento, um sistema), passe por esta lista.
Cada pergunta precisa de uma resposta **decidida** antes de começar a
programar. Se alguma ficar em aberto, pergunte primeiro: não decida sozinho.

As respostas que já demos ficam nas tabelas, para servir de modelo.

---

## 1. Dinheiro (CP)

**Regra de ouro:** nenhuma fonte nova de CP entra no ar sem um ralo (um jeito
de gastar CP) junto. Foi o atraso dos ralos que inflacionou a economia antiga.

Toda mecânica que mexe com CP precisa responder:

1. **De onde sai o CP que a pessoa paga?** Escolha uma:
   - **Só da carteira:** o banco fica protegido (cassino, apostas, riscos).
   - **Plano da loja:** primeiro a carteira; se ela não cobrir, o banco; se nenhum dos dois cobrir sozinho, os dois juntos.
   - **De uma conta que a pessoa escolhe** (depositar, sacar, transferir).
2. **Para onde vai o CP pago?**
   - para a carteira do Bisbo;
   - para o Jackpot do Bisbo;
   - para outra pessoa;
   - ou divide entre eles. Nesse caso, diga em quais porcentagens.
3. **De onde sai o CP que a pessoa ganha?**
   - **Criado na hora:** entra dinheiro novo na economia. Precisa de um ralo à altura.
   - **De outra pessoa, do Bisbo ou do jackpot:** só muda de lugar.
4. **Para onde vai o ganho?** O padrão é a **carteira**.
5. **Tem taxa?** O padrão das movimentações é 5%, tirada de dentro do valor digitado e enviada ao Bisbo.
6. **O valor aceita `tudo` e `metade`?** Sobre qual conta eles valem?
7. **Como aparece no `/extrato`?** Cada movimentação precisa de:
   - um tipo novo de lançamento (`EntryKind`);
   - o texto e o emoji desse tipo em `economy.toml`;
   - o registro do tipo no `spec.py`.
8. **Ralo e fonte estão equilibrados?** Faça a conta de quanto entra e quanto sai por dia, mais ou menos.

Lembretes técnicos:
- CP é sempre `Decimal` com 2 casas e aparece como `1.234,56 CP`.
- Toda mudança de saldo passa pelo `EconomyRepository.apply`, que grava o lançamento no extrato.
- Trave as contas envolvidas com `lock`, sempre na mesma ordem: perfis primeiro, depois jackpot e outras tabelas.

### Como está hoje

| Mecânica | Sai de | Vai para |
|---|---|---|
| Depositar e sacar | carteira ou banco | outra conta da pessoa (−5% para o Bisbo) |
| Transferir | carteira | carteira de quem recebe (−5% para o Bisbo) |
| Loja (títulos, cores) | plano da loja | carteira do Bisbo |
| Trabalho (salário) | criado na hora | carteira |
| Rewards (daily, weekly, monthly) | criado na hora | carteira |
| Cassino: aposta | **só da carteira** | perda: 10% para o jackpot e 90% para o Bisbo |
| Cassino: prêmio (jogos contra a casa) | criado na hora | carteira |
| Cassino: pote dividido (Race, Pool) | apostas de quem perdeu | quem acertou (−10% da casa: 10% jackpot / 90% Bisbo); ninguém acertou → tudo para o jackpot |
| Cassino: devolução (bot reiniciou, bolão cancelado) | — | carteira de quem apostou |
| Jackpot do Bisbo | jackpot | carteira de quem foi sorteado |
| `/admin dar-cp` (temporário) | criado na hora | carteira |

---

## 2. XP e níveis

1. **Dá XP de perfil (social)?** Quanto? Fixo ou proporcional?
2. **Dá XP de profissão?** Isso só vale para o trabalho.
3. **Pode subir de nível?** O XP passa por `ProfileService.add_xp`, e o aviso sai pelo `bot.handle_level_up`, no canal onde o comando foi usado.
4. **Dá para farmar XP?** Mecânica repetível e sem custo não deve dar XP, como o cassino.

### Como está hoje

| Mecânica | XP de perfil |
|---|---|
| Mensagem | sim, sem intervalo |
| Voz | 22 XP a cada 10 min (AFK não conta) |
| Trabalho | 3% a 15% do salário base (sobe com o nível do emprego) |
| Rewards | 10 (daily), 40 (weekly), 150 (monthly) |
| Cassino | **não dá** |

---

## 3. Tempo e limites

1. **Tem intervalo (cooldown)?** De quanto tempo? Por pessoa ou geral?
2. **Tem tempo mínimo ou máximo?** Por exemplo, as 24h antes de poder sair do emprego.
3. **Tem reset?** Os horários seguem Brasília (UTC−3), como os rewards e o jackpot.
4. **Tem limite de uso ou de valor?** O cassino não tem nenhum limite.
5. **O estado precisa sobreviver a uma reinicialização do bot?** Se precisar, ele fica no banco de dados, nunca só na memória.
6. **Roda sozinho em algum horário?** É o caso do sorteio do jackpot. Se o bot estiver desligado na hora, o que acontece quando ele ligar?

---

## 4. Comandos

1. **Nome e idioma:**
   - Perfil, economia e trabalho: em português (`/perfil`, `/saldo`, `/trabalho`…).
   - Rewards: em inglês (`/reward daily`…).
   - Cassino: grupo em português e jogos em inglês (`/cassino slots`); jackpot em `/jackpot valor` e `/jackpot concorrentes`.
2. **Grupo ou comando solto?** Use só slash commands, porque o prefixo está desligado.
3. **Opções:** escolha fixa (`choices`), sugestão enquanto digita (`autocomplete`) ou texto livre?
4. **Quem pode usar?** Todos, administradores (`/admin …`) ou só o dono?
5. **Onde funciona?** Em qualquer canal ou num canal específico? Se for num canal específico, o ID dele vai no `.env`.

---

## 5. Quem vê o quê

1. **A resposta é pública ou só quem usou vê?**
   - Listas, guias, extrato e consultas: só quem usou vê.
   - Ações (trabalhar, jogar, comprar, resgatar): públicas.
   - Erros: só quem usou vê.
2. **Tem anúncio?** Compras, níveis e vitórias grandes são anunciados. Diga em que canal e com que limite (por exemplo, prêmio de 10× ou mais).
3. **Menciona a pessoa?** As menções ficam presas: nunca `@everyone` nem cargos.
4. **Tem alguma regra escondida?** Se tiver, ela vai para o `REGRAS_DA_CASA.txt`, e o guia **não pode mentir**: ele omite as regras escondidas, mas nunca afirma nada falso.
5. **Precisa de guia ou de comando `info`?** Toda mecânica pública precisa ser explicada em algum lugar dentro do bot.

---

## 6. Visual e textos

1. **Embeds:** os embeds de uma pessoa usam a **cor do perfil dela**. As exceções são:
   - os embeds de erro e de aviso;
   - a compra de cor, que mostra a cor comprada.
2. **Textos:** todos ficam em `bisbo/texts/*.toml`, nunca dentro do código.
   - Cada texto novo é registrado no `spec.py`, com os `{campos}` que ele aceita.
   - Um texto em forma de lista faz o bot sortear uma das opções.
   - Respeite os limites do Discord: títulos de modal e rótulos até 45 caracteres, botões até 80, menus até 150.
3. **Listas longas usam páginas** (os botões ◀ ▶ do `Paginator`). Defina quantos itens cabem por página.
4. **Datas** aparecem no formato do Discord (`<t:...:R>`), que se ajusta ao fuso de quem lê.

---

## 7. Itens e catálogos

1. **A mecânica tem itens** (empregos, títulos, cores…)? Então eles ficam num catálogo TOML em `bisbo/catalog/`, conferido quando o bot liga.
2. **Como tirar um item de uso?** Desligue em vez de apagar: `ativo = false` ou `na_loja = false`.
3. **O identificador nunca muda** depois que alguém usou o item.
4. **Tem preço?** Preços fixos ficam no catálogo.

---

## 8. Banco de dados

1. **Precisa de tabela ou coluna nova?** Ela entra numa migração numerada nova (`NNN_nome.sql`). Uma migração que já rodou nunca é editada.
2. **O que acontece com quem já existe?** Decida se aplica de forma retroativa e silenciosa (como os títulos de nível) ou se começa do zero.
3. **E com quem saiu do servidor?** O perfil continua guardado, mas fica escondido dos rankings e sorteios (`in_guild`).
4. **Bots:** não têm perfil, com exceção do próprio Bisbo.

---

## 9. Processo

1. **Base de ideias:** os bots antigos servem só como referência. Quando um sistema existe nos dois bots antigos, a base é o Bisbo; a exceção é o cassino, cuja base é a Cindy. A meta é ficar "semelhante, não exatamente igual".
2. **Rodada de perguntas** antes de programar, com cenários e sugestões. Quem decide é o Henrique.
3. **Uma parte por vez.** Nada é escrito nem commitado sem pedido.
4. **Entrega:** código, textos, testes (`pytest`) e o README atualizado. Se a mecânica tiver números escondidos, o `REGRAS_DA_CASA.txt` também é atualizado.

---

## Checklist rápido

Copie a lista abaixo para o planejamento de cada mecânica nova:

- [ ] De onde sai o CP pago? Para onde vai?
- [ ] De onde sai o CP ganho? Para onde vai?
- [ ] Tem taxa? Aceita `tudo` e `metade`? Sobre qual conta?
- [ ] Qual o tipo de lançamento no extrato (`EntryKind`), com texto e emoji?
- [ ] Qual é o ralo que equilibra a nova fonte?
- [ ] Dá XP? Quanto? Avisa a subida de nível onde?
- [ ] Tem intervalo, reset, limite ou horário automático?
- [ ] O estado fica guardado no banco?
- [ ] Nome dos comandos, idioma, opções e permissões?
- [ ] Qual canal? Público ou só quem usou vê? Tem anúncio?
- [ ] Tem regra escondida? (vai para o `REGRAS_DA_CASA.txt`)
- [ ] Onde fica o guia ou o `info`?
- [ ] Cor dos embeds, textos em TOML e registro no `spec.py`?
- [ ] Usa páginas? Quantos itens por página?
- [ ] Tem catálogo? Como desligar um item?
- [ ] Precisa de migração? É retroativa?
- [ ] Testes e README atualizados?
