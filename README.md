# Bisbo Final Boss

Bot de Discord em Python, feito para um único servidor.
Organizado em pilares (administração, jogos e lazer, economia e perfil)
sobre um núcleo comum.

## Estado atual

### Entrega 1 — esqueleto e base do perfil
- Conexão com PostgreSQL e migrações numeradas.
- Criação automática de perfil (primeira mensagem, primeiro comando,
  entrada no servidor e `/perfil ver` em quem ainda não tem perfil).
- Bots não têm perfil, exceto o próprio Bisbo Final Boss.
- Quem sai do servidor mantém o perfil, marcado como fora.
- Estatísticas: mensagens válidas, tempo em call e data de criação.
- Comando `/perfil ver [membro]`.

### Entrega 2 — XP por mensagem e aviso de nível
- 10 XP a cada 5 mensagens válidas, sem tempo de espera entre elas.
- Curva de nível: `15 × nível`; o XP que sobra passa para o próximo nível.
- Aviso de nível novo em embed, no canal da mensagem, notificando a pessoa.
- XP retroativo das mensagens contadas antes da entrega 2 (sem aviso).
- Textos do bot em arquivos TOML (`bisbo/texts/`).

### Entrega 3 — XP por call e AFK automático
- 22 XP a cada 10 minutos em call; o tempo acumula entre entradas.
- O canal AFK não conta (nem XP, nem tempo em call).
- XP retroativo do tempo em call contado antes da entrega 3 (sem aviso).
- Aviso de nível ganho em call no canal `LEVEL_UP_CHANNEL_ID`.
- Vai para o AFK, sem aviso: quem está sozinho na call há 2 horas
  (bots não contam como companhia) ou mutado/ensurdecido há 30 minutos
  (pela própria pessoa ou pela moderação).
- "Sem falar por 30 minutos" fica com o próprio Discord: Configurações do
  servidor → Visão geral → Tempo limite de inatividade.
- O bot precisa da permissão **Mover membros**.

### Entrega 4 — bio
- `/perfil bio` abre um formulário já preenchido com a bio atual.
- Até 100 caracteres; deixar vazio e salvar apaga a bio.
- Quebras de linha, links e formatação do Discord são permitidos; o perfil
  mostra a bio exatamente como foi escrita.
- A confirmação aparece só para quem editou.

### Entrega 5A — economia básica
- CP com centavos, em carteira e banco (sem juros).
- `/saldo [membro]`, `/depositar valor`, `/sacar valor`,
  `/transferir origem valor membro` e `/extrato` (só o seu, 10 por página).
- Valores: `10`, `10,50`, `10.50`, `tudo` ou `metade`. O valor digitado é o
  total debitado.
- Taxa de 5% em depósito, saque e transferência, que vai para a carteira do Bisbo.
- Na transferência, quem recebe ganha na mesma conta de onde saiu.
- Não dá para transferir para si mesmo nem para bots (incluindo o Bisbo).
- Toda movimentação fica no extrato (tabela `ledger_entries`).
- O `/perfil ver` mostra carteira, banco e patrimônio.
- **Temporário:** `/admin dar-cp membro valor`, só para o dono do bot,
  até a ferramenta CLI existir.

### Entrega 5B — títulos
- Catálogo em `bisbo/catalog/titles.toml` (nome, descrição, preço ou nível).
  Para criar ou mudar títulos, edite o arquivo e reinicie o bot.
- `/perfil loja`: loja do perfil por categorias. Em Títulos: lista em
  páginas → escolha no menu → confirmação → compra. Só quem abriu vê; a
  compra é anunciada no canal.
- Pagamento: carteira; se não der, banco; se não der, os dois juntos.
  O CP vai para a carteira do Bisbo.
- Títulos de nível (10 a 100): entram no inventário ao subir e aparecem no
  aviso de nível. Ao ligar, quem já passou do nível recebe (sem aviso).
- `/perfil titulo`: lista pública dos seus títulos, numerada pela ordem em
  que você conseguiu. `numero: N` equipa; `numero: 0` tira o título.
- O título equipado aparece no perfil: "Perfil de Fulano · 〔Título〕".
- Título fora da loja (`na_loja = false`): sai da loja, quem tem continua.

### Entrega 5C — cores
- Catálogo em `bisbo/catalog/colors.toml`: preço da paleta (500 CP), preço da
  cor livre (1.500 CP) e as cores da paleta (nome e código `#RRGGBB`).
- `/perfil loja` → Cores: a cor livre fica no topo; a paleta vem em páginas.
  Cor livre: botão → formulário (código + nome, até 32 caracteres) →
  confirmação já pintada da cor → compra. Paleta: menu → confirmação → compra.
- Cada pessoa tem cada código uma vez só (comprado na paleta ou como livre).
  Cor livre igual a uma da paleta custa o preço da cor livre.
- `/perfil cor`: lista pública das suas cores, numerada pela ordem de compra.
  `numero: N` usa a cor; `numero: 0` volta para a cor padrão do bot.
- Preto puro (`#000000`) vira `#010101`, porque o Discord mostra 0 como "sem cor".
- **Regra do bot:** os embeds da pessoa usam a cor de perfil dela (perfil,
  saldo, extrato, listas, loja, aviso de nível...). Exceções: erros e avisos,
  e a confirmação/anúncio de compra de cor (mostram a cor comprada).

### Entrega 6 — trabalho e rewards
- Catálogo em `bisbo/catalog/jobs.toml` (nome, emoji, descrição, coeficiente,
  `ativo`). Emprego com `ativo = false` some da lista e não aceita gente nova.
- `/trabalhar` (comando solto) e `/trabalho lista`, `info`, `entrar` (com sugestões), `sair` e
  `carteira` (histórico de empregos, um por página).
- Salário = 1.200 × coeficiente × 1,15^(nível − 1) × 1,25^⌊(nível − 1) / 5⌋,
  pago na carteira. Um trabalho a cada 4 horas; sair só depois de 24 horas;
  para trocar, saia primeiro. O nível de cada emprego fica guardado.
- XP de profissão = 20% do salário; cada nível pede 1.000 × nível.
- XP de perfil por trabalho: 3% do salário base do emprego no nível 1, 15% no
  nível 10, e continua subindo. Pode avisar nível novo no canal do comando.
- `/perfil ver` ganhou a seção Profissão (ou "Desempregado").
- `/reward daily` (5 a 500 CP), `weekly` (200 a 1.000) e `monthly`
  (1.000 a 15.000), com sorteio que puxa para o mínimo. Reset à meia-noite de
  Brasília: todo dia, todo domingo e todo dia 1. `/reward info` mostra o que
  já pode resgatar.
- Bônus de nível nos rewards: +1% de CP por nível de perfil, até +50%.
  XP de perfil: 10 (diária), 40 (semanal), 150 (mensal).
- Salário e rewards aparecem no `/extrato`.

### Entrega 7A — cassino (coinflip, slots, dice) e Jackpot do Bisbo
- `/cassino coinflip`, `/cassino slots` e `/cassino dice`: só funcionam no canal
  do cassino (`CASINO_CHANNEL_ID` no `.env`). A aposta sai da carteira
  (aceita `tudo` e `metade`); sem aposta máxima nem limite de jogadas.
- Perda: 15% para o Jackpot do Bisbo, 85% para a carteira do Bisbo.
- Vitórias grandes ganham um anúncio escandaloso no canal.
- `/cassino guide`: guia em páginas (jogos, prêmios, jackpot). Não mostra
  chances nem as regras escondidas.
- `/cassino ranking`: lucro de cada um no cassino (prêmios − apostas).
- `/jackpot valor` e `/jackpot concorrentes` (respostas públicas). Sorteio automático toda segunda
  às 12h (Brasília) entre quem jogou na semana; anúncio no canal do cassino.
- `/admin cassino membro`: só administradores; mostra (sem mudar nada) o que a
  casa sabe da pessoa.
- **Regras escondidas:** veja `REGRAS_DA_CASA.txt` (segredo!). Inclui a **maré**
  (ciclo de sorte por sessão: Aquecimento → Virada → Recuperação → Abismo) e o
  **fôlego** (alívio depois de derrotas seguidas), guardados no banco
  (migração 012).

### Entrega 7D — jogos em grupo (o cassino fica completo)
- `/cassino roulette`: roleta de 37 casas, mesa de 60 s, **uma aposta por
  pessoa** (cor, par/ímpar ou número), pelos botões e valores fixos.
- `/cassino roulettemaster`: a mesma roleta, **uma aposta de cada tipo**,
  prêmios menores.
- `/cassino race`: corrida de 5 caracóis, mesa de 60 s, pote dividido entre
  quem acertou (menos 10% da casa); ninguém acertou → jackpot.
- `/cassino pool`: bolão sobre algo real (pergunta e 2 a 5 opções); quem cria
  não aposta e define o resultado; admins também podem definir ou cancelar.
  Sem resultado em 7 dias, é cancelado e devolve tudo. Sobrevive a reinícios.
- Se o bot reiniciar no meio de uma Roulette ou Race, as apostas voltam.

### Entrega 7C — Blackjack
- `/cassino blackjack valor`: 21 contra o dealer do Bisbo, com os botões Pedir,
  Parar e Dobrar (só nas duas primeiras cartas). Vitória paga 2× (o 21 de cara
  também); empate, a casa ganha. Largou a mão por 2 min, perde a aposta.

### Entrega 7B — Crash, Crash Party, Mines e Scratch
- `/cassino crash valor`: foguete solo; o botão Sacar paga aposta × multiplicador.
- `/cassino crashparty`: rodada em grupo; 60 s para entrar pelos botões
  100, 500, 1.000, 10.000 ou ALL IN (a carteira inteira); um foguete para todos.
- `/cassino mines minas valor`: campo de 20 casas (1, 3, 5, 10 ou 15 minas).
- `/cassino scratch bilhete`: raspadinha Bronze (100), Prata (1.000) ou Ouro (10.000).
- Cada pessoa tem um jogo com botões aberto por vez. Mines largado por 2 min
  perde a aposta. Se o bot reiniciar com jogos abertos, a aposta volta
  ("Devolução" no extrato).

### Monster Hunting — entrega MH6 (Hunter Trials)
- `/hunt trial`: lista as 3 Hunter Trials (só para quem usou), com estado, monstros, preço e
  recompensa, e o botão de começar. A trial abre uma thread própria.
  - Trial 1 libera no tier 4 do Wilds (Congalala, Uth Duna, Ajarakan, Rey Dau), Trial 2 no tier 7
    (Guardian Ebony Odogaron, Jin Dahaad, Guardian Arkveld, Gypceros) e Trial 3 no tier 10
    (Guardian Fulgur Anjanath, Gravios, Mizutsune, Gore Magala). Monstros no teto do bloco,
    com ★★, ★★★, ★★★ e ★★★★. Preço: 2.500, 4.000 e 6.000 CP.
  - A vida e a bolsa passam de uma luta para a outra (cura de 45%, 40% e 30% no intervalo, itens
    não voltam). Arma e armadura ficam travadas; status e efeitos zeram a cada luta.
  - Intervalo com imagem (Pillow): avatar, arma, vida, bolsa, progresso, nota e próximo monstro,
    com os botões "Próxima luta" e "Desistir da trial".
  - Derrota, desistência ou 24 h parado encerram a trial sem devolução (5 min de espera).
    Completar também dá os 5 min.
  - Completar: insígnia (primeira vez), CP (1,5× o preço na primeira vez, 0,5× depois), 2 materiais
    extras por monstro, bônus de XP de caçador e de perfil, anúncio no canal na primeira vez.
  - Nota de 0 a 5 por luta (dano recebido e turnos acima da referência da arma; itens não
    descontam) e da trial (média). Recorde: melhor nota, depois menos turnos.
- Insígnias na ficha de caçador e no `/perfil ver`. O `/hunt guide` ganhou a página Hunter Trials.
- Ícones novos: `badge_<cor>` (as 7 moedas) e `grade_full`, `grade_half`, `grade_empty`.
- `REGRAS_DA_CASA.txt` ganhou a regra M4 (referência de turnos da nota).
- Migração `021_hunter_trials.sql`.

### Monster Hunting — entrega MH5 (investigações)
- Vencer o mesmo monstro **2 vezes no mesmo tier** (e na mesma região) libera a investigação
  dele ali, para sempre. Vitórias de antes do MH5 contam; vitória em promoção também.
  Zoh Shia nunca tem investigação (só aparece na promoção).
- `/hunt investigacoes`: só para quem usou, mostra por região e tier o que está liberado e o
  que falta ("1/2 vitórias"), com o preço de cada tier.
- `/hunt investigar regiao monstro tier`: caça o monstro escolhido, sem sorteio. O
  autocompletar só oferece o que está liberado.
  - Custa 1/5 do preço de forja da arma rank 1 do tier, de 10 em 10: 170 CP no tier 1,
    250 no 5 e 370 no 10 (carteira, depois banco, depois os dois).
  - Estrelas sorteadas como no `/hunt` (o alívio de estrelas vale), mesmo nível, mesmo XP e
    mesmos drops de uma caçada comum. Uma caçada por vez, 5 min de espera na derrota, sem
    limite por dia. A derrota não devolve o CP.
- O resumo da caçada avisa quando a vitória libera uma investigação.
- Anúncios do canal de caçada passaram a usar os ícones desenhados (troféu e forja).
  Dois ícones novos: `ui_search` e `ui_trophy` (o bot cria os emojis ao ligar).

### Monster Hunting — entrega MH4 (progressão e fechamento da v1)
- `/hunt promotion regiao`: missão de promoção contra o chefe do seu tier, sem sorteio.
  - Precisa ter o nível mínimo do próximo tier. Custa o preço de forja da arma rank 1 do
    próximo tier (pago como na loja: carteira, depois banco, depois os dois).
  - Chefe sempre em ★★★, no nível do topo do tier. Tiers 5 e 10: Zoh Shia.
  - Vitória: libera o próximo tier, XP em dobro e drops em dobro.
  - Derrota: devolve metade do custo e aplica o tempo de espera normal (5 min);
    dá para tentar de novo pagando outra vez.
  - Tier 10 ainda não tem promoção (os Temperados não existem).
- Anúncios no canal de caçada: promoção conquistada (caçador, chefe, arma, turnos) e
  equipamento rank 3 forjado no `/camp`.
- `/hunt historico`: só para quem usou, com três abas: últimas 15 caçadas, vitórias e
  derrotas por monstro e por arma. O histórico guarda as 15 últimas de cada caçador;
  as contagens são permanentes.
- `/hunt guide`: guia em 5 páginas com botões (Combate, Armas, Status, Progressão,
  Forja e economia).
- `REGRAS_DA_CASA.txt` ganhou a regra M3 (alívio de estrelas).
- Constantes de reserva dos Temperados removidas. Migração `020_hunt_history_mh4.sql`.

### Monster Hunting — entrega MH3.5b e MH3.5c (oferta e demanda e histórico de preços)
- **Oferta e demanda:** cada item (material; arma e armadura por linha e rank) tem um fator
  que multiplica o preço base da venda ao bot, e com ele o anúncio do mercado (2×) e a Loja
  do bot (3× o que o bot pagou). Uma vez por dia, à 0h de Brasília, o fator anda até 5% na
  direção da procura dos últimos 7 dias e fica entre 0,70 e 1,30.
  - Demanda: compras no mercado e na Loja do bot. Oferta: vendas ao bot e anúncios
    (tirar o anúncio desfaz a oferta; vencer, não).
  - Cada caçador conta no máximo 20 unidades por item na semana, e um amortecedor faz
    pouca movimentação mexer pouco.
  - Anúncio já publicado e estoque da Loja do bot mantêm o preço do dia em que entraram.
- **Histórico de preço:** botão na tela do item do Mercado (comprar ou anunciar). Abre, só
  para quem clicou, um gráfico dos últimos 30 dias: a linha do preço de anúncio e as barras
  do que foi negociado por dia, com o ícone do monstro. Sem negociações, mostra o preço de
  hoje e o aviso.
- Dependência nova: **Pillow** (`requirements.txt`). Migração `019_prices.sql`.

### Monster Hunting — entrega MH3.5a (mercado entre caçadores)
- **Mercado** no `/camp` (o botão deixou de ser "em breve"), com três modos:
  - **Comprar:** abas Materiais e Armas e armaduras; o mesmo item de vários vendedores
    aparece numa linha só, com "À venda por: Ana (5), Beto (4)". Compra parcial, do anúncio
    mais antigo ao mais novo; ninguém compra de si mesmo.
  - **Anunciar:** as mesmas regras da venda ao bot (equipado e inicial não entram). O item
    sai do inventário. Preço fixo de 2× o que o bot pagaria (material 1 do tier 1: 34 CP).
    Até 10 anúncios ativos por caçador.
  - **Meus anúncios:** lista com quando cada um vence e o botão Tirar do mercado.
- **Dinheiro:** o comprador paga pelo plano da loja; cada vendedor recebe 90% da parte dele
  e os 10% vão para o Bisbo. No `/extrato`: Mercado (compra e venda) e Taxa do mercado.
- **Vencimento:** em 7 dias o item volta sozinho ao inventário (manutenção de minuto em
  minuto no cog do `/camp`).
- **Aviso por mensagem direta** ao vendedor quando vende ou vence (quem bloqueia mensagens
  do servidor só fica sem o aviso).
- Migração `018_market.sql`; apagar a ficha apaga os anúncios. Ícone novo `ui_market`
  (71 ícones no total).

### Monster Hunting — entrega MH3d (Loja do bot)
- **Loja do bot** no `/camp`: vende só o que os caçadores venderam ao bot nesta semana, por
  3× o que ele pagou (material 1 do tier 1: 17 → 51 CP). Abas Materiais e Armas e
  armaduras, quantidade com +1, +5, +10, Tudo e Zerar, total antes de comprar.
- O estoque zera toda segunda à 0h (Brasília); a tela mostra quando. O estoque velho é
  apagado na primeira abertura da semana. Sem migração nova (usa a tabela do MH3c).
- Paga pelo plano da loja; o CP vai para o Bisbo, com o tipo "Loja do bot" no `/extrato`.
  Se outra pessoa comprou antes, a compra não acontece e a tela mostra o que sobrou.
- Com isso o `/camp` fica completo para o MH3: Forja, Loja de itens, Vender e Loja do bot.

### Monster Hunting — ajustes depois do MH3c
- **Sem emojis do sistema** na ficha, no inventário, na bolsa, no guia das armas, no
  equipar, no resumo da caçada e no `/camp`: no lugar entram desenhos do bot (mochila,
  bolsa, livro, visto, x, aviso, forja, cesta, barraca; 8 ícones novos, 70 no total).
  Sem o emoji do bot, a tela fica sem desenho (Poder, vida e defesa usam ⚔️ ❤️ 🛡️ de reserva).
- **Emoji de ícone trocado é recriado sozinho:** o bot guarda o hash do PNG de cada emoji
  (migração `017_emoji_hashes.sql`). Ao ligar, PNG diferente = emoji apagado e criado de
  novo. Na primeira vez, recria os da Charge Blade e da Lançarma, que estavam trocados.

### Monster Hunting — entrega MH3c (loja de itens e venda ao bot)
- **Loja de itens** no `/camp`: lista com preço e quanto você tem; escolhe o item, ajusta
  com +1, +5, +10 e Zerar e vê o total antes de comprar (até 99 por vez). Vende sempre;
  o limite de cada item vale só para a bolsa. Paga pelo plano da loja, CP para o Bisbo.
- **Vender ao bot:** abas Materiais (2% do custo da arma do tier e rank do material) e
  Armas e armaduras (30% do custo de fabricar; equipado e inicial não aparecem). +1, +5,
  +10, Tudo e Zerar. O CP é criado na hora na carteira (tipo "Venda ao bot" no extrato).
- Tudo o que é vendido entra no estoque da Loja do bot (migração `016_camp_bot_stock.sql`),
  com o preço que o bot pagou. A Loja do bot, que revende por 3×, chega no MH3d.

### Monster Hunting — entrega MH3b (/camp e forja)
- **`/camp`** (canal de caçada, só quem usou vê): imagem do acampamento abaixo do título,
  saldo e a grade 2×3. Forja ligada; Loja de itens, Vender e Loja do bot aparecem
  "em breve" até as próximas partes; Mercado e Palicos ficam para depois.
- **Forja:** monstro (só os que você venceu ou de que tem material) → Armas ou Armadura
  (e Rank Baixo / Rank Alto, quando houver os dois) → item. ✅ marca o que dá para fazer
  agora. O cartão mostra o antes e depois (contra o que está equipado), o que você tem de
  cada material, o custo e de onde sai. Botões Rank 1, 2, 3 e Upgrade trocam a ação.
- **Upgrade no lugar:** o mesmo equipamento sobe de rank e continua equipado. O custo do
  upgrade agora é arredondado de 10 em 10 (rank 2 do tier 1: 1.150).
- **Pagamento:** plano da loja (carteira, senão banco, senão os dois); o CP vai para a
  carteira do Bisbo, com o tipo novo "Forja" no `/extrato`. CP, materiais e equipamento
  mudam numa transação só.
- Imagem em `bisbo/assets/camp/banner.jpg`. Sem migração nova.

### Monster Hunting — entrega MH3a (emojis nas outras telas)
- **Ficha:** barra de XP em segmentos azuis, ícone do tipo de arma, Poder, vida e
  defesa com espada, coração e escudo, elementos da armadura e itens da bolsa desenhados.
- **Inventário:** tipo de arma e monstro em ícone na frente do nome (o tipo sai do texto),
  Poder e elemento com ícone; materiais com o marcador de raridade (cinza, azul, dourado)
  e a legenda; itens desenhados. O menu Equipar mostra o ícone do tipo de arma.
- **Bolsa:** item desenhado e a quantidade em marcadores (3 de 4). **Resumo da caçada:**
  drops com monstro e raridade, barra de XP azul, itens gastos desenhados.
- **Guia e criação da ficha:** ícone do tipo de arma no título e nos menus.
- 9 ícones novos em `bisbo/assets/hud_icons/` (62 no total): `xp_blue`, `xp_blue_half`,
  `mat_1` a `mat_3`, `cp_coin` (para o `/camp`), `stat_hp`, `stat_def`, `stat_power`.
  Sem os emojis, as telas usam a reserva de `[icons]` em `hunting.toml` (⚔️ ❤️ 🛡️).

### Monster Hunting — entrega MH2.5 (HUD com emojis e ajustes)
- **HUD com emojis:** barras de vida em segmentos (verde, âmbar abaixo de 30%,
  vermelho no monstro), ícone do monstro e da arma, frascos, cartuchos, medidores,
  notas, status, elementos, itens e ícones nos botões. Os 53 ícones do HUD foram
  desenhados por `ferramentas/hud/draw_icons.py`; os 14 de arma vieram do jogo.
  Sem os emojis (Discord recusou), a tela volta ao texto de antes.
- **Modo compacto:** botão Compactar/Expandir no alto, ao lado do nome do monstro.
  Sem o render, a linha do caçador vira uma só e o histórico mostra só o último
  turno, resumido. O bot lembra a escolha (migração `015_hunt_compact.sql`).
- **Por região:** ícones e renders em `bisbo/assets/wilds/`; emojis
  `mh_wilds_<monstro>`. Os emojis antigos (`mh_<monstro>`) são apagados ao ligar.
- **Por um fio:** agora é uma chance, metade da vida que você já tirou do monstro;
  a Adrenalina caiu para +10% por 2 turnos.
- **Dual Blades:** o Especial não enche mais o próprio Arquidemônio.
- **Guias das armas:** crítico em chance real (+6% por nível da lâmina da Long
  Sword, +9% na Estocada etc.).
- **Ficha:** a linha do histórico mostra caçadas, vitórias e o monstro mais caçado.

### Monster Hunting — entrega MH2c (recompensas, banco e histórico)
- Migração `014_monster_hunts.sql`: caçada ativa, histórico, contagem por monstro e tier,
  fraquezas descobertas, threads a fechar; `hunters` ganha `recent_stars` e o cooldown.
- A luta fica no banco a cada turno. Se o bot reiniciar, ela continua de onde parou e o
  turno recomeça com 45 segundos cheios. Uma por caçador.
- Itens usados saem do estoque na hora, qualquer que seja o resultado.
- Vitória: 3 a 5 drops (40/40/20%; Rank Alto só materiais +; a raridade melhora com as
  estrelas), XP de caçador `80 × (1 + 0,3 × (tier − 1)) × estrelas × bônus de nível` com
  estrelas 1,00 · 1,19 · 1,38 · 1,56 · 1,75, e XP de perfil `25 + 3 por tier` (aviso de
  nível na thread).
- Derrota, desistência ou pausa de mais de 24 horas: nada de recompensa e 5 minutos de
  cooldown no `/hunt start`.
- No fim, um resumo novo na thread (resultado, drops, XP, itens gastos, cooldown) e,
  5 minutos depois, a thread é trancada e arquivada. **O bot precisa da permissão
  "Gerenciar tópicos" no canal de caçada para trancar**; sem ela, só arquiva.
- Histórico detalhado das últimas 15 caçadas (desde o MH4); a contagem por monstro, região e tier fica para sempre.
  Uma checagem a cada minuto cuida da expiração, das threads e da limpeza.

### Monster Hunting — entrega MH2b (a caçada no Discord)
- `/hunt start regiao tier`: sorteia o monstro do tier (e um mapa onde ele vive), o nível
  e as estrelas, abre uma thread no canal de caçada e começa a luta. Só os tiers liberados.
- A tela da luta é uma mensagem só, que se atualiza a cada turno: render do monstro, vida
  dos dois, recursos da arma e bolsa, os 3 últimos turnos e os botões Atacar, Bloqueio,
  Esquiva, Item, Pausar e Desistir. Atacar e Item trocam os botões na própria mensagem.
- Turno de 45 segundos: sem resposta, o bot usa a evasão do estilo da arma; 3 turnos
  seguidos sem resposta pausam a caçada. `/hunt continue` volta para ela.
- A fraqueza do monstro só aparece na tela depois que você acerta ele com ela.
- `/hunter test give-tier`: libera tiers para testar (a promoção chega no MH4).
- Renders dos 32 monstros em `bisbo/assets/wilds/monster_renders/` (vindos do Estúdio).
- Desde o MH2c a caçada fica no banco (veja a entrega MH2c).

### Monster Hunting — entrega MH2a (motor de turnos)
- `bisbo/hunting/engine/`: o motor da luta, sem Discord. Recebe o estado e a ação do
  caçador, sorteia a do monstro (kit do Estúdio, IA com leitura pelas estrelas, Fúria,
  Cansaço), resolve o turno e devolve os eventos. O estado vira JSON para o banco.
- As 14 armas com golpes, passivas, recursos e Especiais (`engine/weapons.py`).
- O catálogo agora traz o kit de cada monstro (`golpes.toml`), os mapas (`mapas.toml`)
  e fraquezas, resistências e mapas de cada monstro (do MHDB).
- Os números escondidos (vantagem dos tiers baixos, leitura da IA) estão no
  `REGRAS_DA_CASA.txt`.

### Monster Hunting — entrega MH1 (o caçador)
- Tudo funciona só no canal de caçada (`HUNT_CHANNEL_ID` no `.env`) e nas threads dele.
- `/hunter profile create`: tela de seleção da arma inicial (14 tipos); a ficha
  começa com a arma Hope do tipo escolhido e a armadura Hope (70% do tier 1 rank 1).
  Quem ainda não tem ficha e usa qualquer `/hunter` recebe o botão "Criar ficha agora".
- `/hunter profile view [membro]`: ficha pública com nível, tier por região, barra
  de XP e a próxima promoção; arma (Poder, estilo, elemento) e armadura (vida,
  defesa, resistências), cada uma com o ícone do monstro; vida total e defesa; e o
  histórico (vazio até existir caçada). Na sua ficha, também o resumo da bolsa e os
  botões 🎒 Inventário, 👜 Bolsa e 📖 Guia da arma (só você usa; o que abrem aparece
  só para você).
- `/weapon guide [arma]`: como cada um dos 14 tipos de arma funciona, em abas
  (Visão geral, Golpes, Especial), com um menu para trocar de arma. Vazio, abre o da
  arma que você usa. Textos em `bisbo/texts/weapon_guide.toml`.
- "Poder" é o dano de um golpe de 100% da arma: igual para todos os tipos no mesmo
  tier e rank. O que diferencia as armas é o fator de cada tipo e as potências dos
  golpes.
- `/hunter inventory`: abas com contagem (Armas, Armaduras, Materiais, Itens), 10 por
  página. Repetidos agrupados (×2), equipados primeiro, depois do mais forte para o
  mais fraco, cada um com dano ou vida e defesa. O menu "Equipar…" troca o equipamento
  e mostra o antes e depois.
- `/hunter equip`: o mesmo pelo comando, com sugestões enquanto digita.
- `/hunter bag view`: painel da bolsa (só o que está nela; menu + botões −1, +1,
  Máximo, Tirar). `/hunter bag add | remove` continuam para quem prefere digitar.
  Limites: 4 Potion, 1 Mega Potion, 2 Antidote, 2 Deodorant, 2 Wild Jerky.
- Armas de monstro mostram o monstro entre parênteses ("Red Wing II (Rathalos)");
  armaduras também, quando o nome não traz o monstro inteiro ("Conga (Congalala)").
- Emojis dos monstros: criados sozinhos como emojis do aplicativo do bot, ao ligar,
  a partir de `bisbo/assets/wilds/monster_icons/` (um PNG 128×128 por monstro).
- `/hunter test give-cp | give-item | remove-item | give-equipment | remove-equipment |
  give-level | reset`: só o dono do bot.
- Interface em Components V2 (discord.py 2.6+), com a cor de perfil da pessoa; telas
  com botões duram 5 minutos.
- Catálogos gerados em `bisbo/catalog/monster_hunting/` pelo app de dados
  (`python -m mhdados catalogo`, ver abaixo). A caçada (`/hunt`) vem na MH2.

### Criando mecânicas novas
Antes de criar qualquer sistema novo, siga o `REGRAS_DE_MECANICAS.md`: a lista
do que precisa ser decidido (de onde sai e para onde vai o CP, XP, tempo,
comandos, quem vê o quê, textos, banco de dados). Para o Monster Hunting, siga
também o `REGRAS_DO_MONSTER_HUNTING.md`.

## Catálogos do Monster Hunting

Os arquivos de `bisbo/catalog/monster_hunting/` são **gerados**: nunca edite à mão.
Para mudar um nome, um monstro ou um item:

```powershell
# 1. No Estúdio de monstros, revise e clique em "Exportar JSON"
# 2. Gere os catálogos (precisa da pasta mh_dados com o MHDB importado)
cd ferramentas
python -m mhdados catalogo --estudio C:\caminho\estudio_monstros.json --pasta mh_dados
cd ..
# 3. Confira
pytest
```

## Textos do bot

Todos os textos ficam em `bisbo/texts/`, um arquivo por módulo
(`common.toml`, `profile.toml`...). As regras de edição estão no começo
do `common.toml`. Resumo:

- Campos como `{membro}` são preenchidos pelo bot; cada texto só aceita
  os campos listados no comentário acima dele.
- Uma lista `["opção 1", "opção 2"]` faz o bot sortear uma das opções.
- Ao ligar, o bot confere todos os textos; se algo estiver errado, ele
  mostra o problema no terminal e não liga.
- Texto novo: acrescente a chave também em `bisbo/texts/spec.py`.

## Como rodar (Windows, PowerShell)

Na pasta do projeto:

```powershell
# 1. Criar e ativar o ambiente virtual (só na primeira vez cria)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar as dependências
pip install -r requirements-dev.txt

# 3. Criar o .env a partir do modelo e preencher
copy .env.example .env

# 4. Ligar o bot
python bot.py
```

Para desligar, use `Ctrl + C` no terminal.

> Se o PowerShell bloquear o `Activate.ps1`, rode uma vez:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Testes

```powershell
pytest
```

## Estrutura

```
bot.py                      ponto de entrada
bisbo/
  main.py                   lê o .env, liga os logs e roda o bot
  bot.py                    classe do bot e regras comuns a todos os comandos
  config.py                 leitura e validação do .env
  logging_setup.py          logs no terminal e em logs/bisbo.log
  database/
    pool.py                 conexão com o PostgreSQL
    migrations.py           aplica as migrações pendentes ao ligar
    migrations/             arquivos 001_nome.sql, 002_nome.sql...
  profiles/                 regras e dados do perfil (sem Discord)
    rules.py                quem tem perfil, o que conta como mensagem
    leveling.py             curva de nível e regras de XP
    voice_tracker.py        contagem do tempo em call
    repository.py           SQL da tabela profiles
    service.py              ponto de acesso usado pelos módulos
  admin/                    regras do pilar de administração (sem Discord)
    afk_watcher.py          quando mandar alguém para o AFK
  catalog/                  catálogos (titles.toml, colors.toml, jobs.toml) e leitor
    monster_hunting/        catálogos GERADOS do Monster Hunting (não editar)
  assets/
    wilds/monster_icons/    ícones dos monstros do Wilds (viram emojis mh_wilds_<monstro>)
    wilds/monster_renders/  renders dos monstros do Wilds (a imagem grande da caçada)
    weapon_icons/           ícones dos 14 tipos de arma (emojis mh_wpn_<tipo>)
    hud_icons/              os 62 ícones do HUD e das telas (emojis mh_hud_<nome>)
    camp/banner.jpg         a imagem do acampamento (menu do /camp)
  hunting/                  Monster Hunting (sem Discord)
    catalog.py              leitor e conferência dos catálogos gerados
    rules.py                tiers, XP do caçador, atributos, preços, bolsa
    repository.py           SQL da ficha, equipamentos, estoque e bolsa
    service.py              ponto de acesso usado pelo cog
    emojis.py               cria os emojis (monstros por região, armas, HUD) ao ligar
    camp.py                 o /camp: forja, loja de itens, venda ao bot e Loja do bot
    market.py               o mercado entre caçadores (anúncios, compra, vencimento)
    prices.py               oferta e demanda (fator diário) e histórico de preços
  titles/                   inventário de títulos, níveis, equipar, comprar
  colors/                   inventário de cores, cor livre, escolher, comprar
  jobs/                     empregos: salário, níveis, intervalo, contratos
  rewards/                  daily, weekly, monthly: sorteio, reset, bônus
  casino/                   cassino: regras da casa, jogos (games 7A, live 7B,
                            blackjack 7C, tables 7D), jackpot
  economy/                  regras e dados da economia (sem Discord)
    money.py                valores, taxa de 5%, formato "1.234,56 CP"
    repository.py           SQL de saldos e extrato
    service.py              depósito, saque, transferência, extrato
  cogs/
    profile.py              comandos e eventos do perfil
    afk.py                  envio automático ao canal AFK
    economy.py              /saldo, /depositar, /sacar, /transferir, /extrato
    jobs.py                 /trabalho ...
    rewards.py              /reward ...
    casino.py               /cassino ... e /jackpot ... (e o sorteio de segunda)
    admin_tools.py          /admin dar-cp (temporário) e /admin cassino
    hunting.py              /hunter ... (Monster Hunting)
    camp.py                 /camp (acampamento: forja, lojas, venda e mercado)
  texts/                    textos do bot (TOML) e a lista do que cada um aceita
  ui/                       embeds e formatação visual
tests/                      testes com pytest
```

## Regras do banco

- Nunca edite uma migração que já foi aplicada.
- Para mudar o banco, crie um arquivo novo com o próximo número
  (ex.: `002_message_xp.sql`).
