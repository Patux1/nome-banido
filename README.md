# Nome Banido

<img src="web/icon.png" alt="Leão sem pernas serpenteando em forma de N" width="128">

Coach pessoal de League of Legends que roda no seu PC. Ele:

- lê o seu perfil e o seu histórico direto do cliente do LoL, **sem chave da Riot**;
- busca a força dos campeões, builds, runas e confrontos no OP.GG, também sem chave;
- monta uma build **sob medida para a partida**, primeiro contra o seu rival da rota e depois contra o time inteiro, com o motivo de cada item;
- mostra os **melhores picks** entre os seus campeões ou entre todos, com o efeito de cada inimigo na escolha;
- traz a **tier list de cada rota**, atualizada junto com o meta;
- lista builds com taxa de vitória (estatísticas, pro players com o elo deles, monos) e importa a que você escolher: runas, itens e, se quiser, feitiços;
- deixa **escolher e confirmar o campeão** sem ir para o cliente;
- deixa **trocar qualquer campeão de rota** quando a detecção automática erra;
- resume a sua rota assim que você confirma o campeão: **como jogar, em que níveis você é mais forte** e o que respeitar, contando o suporte dos dois lados;
- no **ARAM: Desordem** e na **Arena**, mostra o **tier de cada carta para o seu campeão**, em cima dela, na hora de escolher. Na Arena, também o dos itens das bigornas, e uma build feita com os itens de lá;
- ajuda em **todos os modos**: ARAM, Arena, URF, Jogo Dinâmico, personalizadas e até no **treino**, com os combos do campeão em vídeo;
- **pisca o minimapa** de tempos em tempos, avisa quando você está **1/todos** e pede uma **pausa** no fim da partida;
- durante a partida, mostra painéis de farm, ouro, rota, próximo passo, objetivos e mais, que você move, tira e põe de volta segurando Tab, com o fundo transparente na medida que você quiser;
- **abre junto com o LoL**, se você deixar;
- tem um **coach que lê o mapa**: quem estava longe do Dragão, quem saiu da rota à toa e perdeu a torre, quem nunca ajudou, qual luta ganha não virou nada. Nas cinco posições, com cada erro pesado pelo **ouro que custou**, e você regula o quanto ele é minucioso;
- **filma as suas partidas sozinho**, em qualquer modo e com o som do jogo, e no fim corta em vídeo os highlights e, nas filas que o coach analisa, os seus erros. Você escolhe quais modos ele filma, e não precisa abrir o replay;
- monta um **quadro de highlights** com as suas melhores jogadas: sequência de abates, objetivo roubado, backdoor, um contra dois;
- desenha a **trajetória do seu elo**, partida por partida e temporada por temporada;
- abre com o **seu ano, dia por dia**, a hora em que você joga melhor e **com quem você ganha**;
- no fim da partida, dá a **nota dos dez**, desenha a **chance de vitória minuto a minuto** e mostra num mapa **onde você mais morre**. E tem os botões **Me xinga** e **Me elogia**;
- mede cada fase do seu jogo, de sete em sete minutos, compara com o seu elo e escolhe as três coisas que mais valem treino;
- guarda um **caderno de confrontos**: o seu histórico contra cada campeão e o que você anotou sobre ele, que reaparece na próxima seleção contra o mesmo rival.

Os seus dados ficam só na sua máquina, em `%LOCALAPPDATA%\Fita` (ou em `data/`, fora do Windows). O app já se chamou Fita, e essa pasta manteve o nome antigo para ninguém perder o histórico.

## Começar

1. Abra o `NomeBanido-Instalador-X.Y.Z.exe`. Ele instala só para o seu usuário, sem pedir administrador e **sem precisar de Python**: tudo o que o app usa vai dentro.
2. Deixe o cliente do LoL aberto e conectado. O app encontra a sua conta sozinho e busca as suas últimas 40 ranqueadas.
3. Para abrir depois: use o atalho da área de trabalho, ou aperte a tecla Windows e digite **nome banido**.

O instalador fica na página de [versões](../../releases/latest). Depois da primeira vez, você não precisa voltar lá.

O arquivo não tem assinatura digital paga, então na primeira vez o Windows pode dizer que não conhece o programa: clique em **Mais informações** e depois em **Executar assim mesmo**. Em PCs com o Controle Inteligente de Aplicativos ligado, ele pode nem oferecer esse botão.

Não quer instalar? O `NomeBanido-portatil-X.Y.Z.zip` é a mesma coisa em uma pasta: extraia tudo e abra o `NomeBanido.exe`. O botão **Criar atalho**, em Ajustes, coloca essa cópia na área de trabalho e na busca do Windows. Para ver o app funcionando com dados inventados, sem abrir o jogo: `NomeBanido.exe --demo`.

Ele abre em janela própria, sem navegador e sem janela preta. Por baixo usa o motor do Edge, que já vem no Windows, com perfil separado do seu. **Fechar a janela fecha o app**: para jogar com os painéis, é só minimizar. Se você fechar no meio da partida, ele termina de gravar antes de sair. Se algo der errado, as mensagens ficam em `%LOCALAPPDATA%\Fita\fita.log`. Se ele disser que o cliente está fechado com o cliente aberto, informe a pasta do LoL em **Ajustes**.

Com o cliente fechado, você ainda vê tudo o que já foi guardado. O cliente às vezes só libera as últimas 20 partidas, mas o app guarda tudo o que já viu, então o histórico cresce com o uso.

**Mais de uma conta.** Entrou com outra conta no cliente? O histórico, as análises, os clipes, as gravações, o elo e o treino de cada uma ficam separados. Os da que saiu ficam guardados e voltam inteiros quando ela volta, sem baixar de novo.

O meta se atualiza a cada 12 horas **enquanto o app estiver aberto**.

**Atualização.** Com o app aberto, ele procura versão nova a cada dez minutos, baixa e avisa no alto da janela. Você clica em **Atualizar agora** e ele troca e reabre em poucos segundos, na mesma janela. O histórico e os ajustes continuam. No meio de uma partida, ele espera ela acabar. Se a versão nova não abrir no seu PC, a anterior volta sozinha. Em **Ajustes** dá para deixar ele se atualizar sem perguntar, ou não procurar. Quem usa versão anterior à 1.1.0 instala por cima uma última vez.

**Abrir junto com o LoL.** O instalador pergunta na última tela, e o botão também está em Ajustes. Ligado, um vigia pequeno começa com o Windows e, a cada três segundos, olha se o cliente do LoL abriu. Abriu, ele abre o Nome Banido. É o próprio `NomeBanido.exe` com `--vigia`, sem Python carregado, e ele só lê a lista de programas abertos. Se você fechar o app com o LoL aberto, ele não volta até o LoL abrir de novo. Ele aparece como "Nome Banido" na aba de inicialização do Gerenciador de Tarefas, e desligar por lá também vale.

## Onde fica cada coisa

| Tela | O que tem |
|---|---|
| Início | a sua conta com ícone e elo, o seu resumo, a trajetória de elo, as últimas partidas e o que treinar primeiro |
| Ao vivo | bans, picks, rotas, feitiços, escolha de build, chance, vantagens, tipo de dano, sinergias e plano da partida; no jogo, os números dos painéis e o Raio-X dos jogadores |
| Simulador | qualquer draft montado à mão, sorteado ou copiado da seleção aberta, com a mesma conta da partida de verdade |
| Campeões | recomendação pelo seu estilo, busca de builds por campeão e rota, melhores picks, tier list, caderno de confrontos, montador de conjunto, tabela da rota, ARAM e Arena |
| Coach | nota por fase, três treinos, erros que se repetem e quanto custaram, o quanto a previsão do draft acerta, onde você estava em cada objetivo, o que mais pesa nos seus times e todas as estatísticas com tendência |
| Partidas | todas as suas partidas, com filtro por modo: Solo/duo, Flex, Normal, ARAM, ARAM: Desordem, Arena e os outros. As que o coach analisa abrem por dentro: clipes, parecer, erros, rota por rota, objetivos, lutas, números e perguntas. As outras abrem o placar |
| Highlights | as suas melhores jogadas de todas as partidas, em vídeo, com filtro por modo, tipo e campeão |
| Meu estilo | os seus traços comparados com a rota e o quiz que ajusta as suas preferências |

No modo demo, a tela **Ao vivo** tem um seletor de cena para ver banimento, escolha, partida, ARAM, Arena, URF e treino sem abrir o jogo.

## De onde vem cada coisa

| Dado | Fonte |
|---|---|
| Elo, maestria, partidas, linha do tempo | API local do cliente do LoL (`127.0.0.1`) |
| Vida, ouro e placar durante a partida | Live Client Data API, que o jogo abre em `127.0.0.1:2999` |
| Força, tier list, builds, runas, confrontos, combos, monos e o elo dos pro players | [Servidor MCP oficial do OP.GG](https://github.com/opgginc/opgg-mcp) |
| Como terminaram as suas temporadas passadas, o pico desta e, quando ele diz, o elo das últimas partidas antes do app | o seu perfil público no OP.GG, pelo mesmo servidor |
| Imagem da partida | a janela do LoL, pela captura de tela do próprio Windows |
| Builds dos pro players em partida oficial | [Leaguepedia](https://lol.fandom.com), texto sob [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| Tier das cartas do ARAM: Desordem, e o que cada campeão faz com cartas e itens, que é a base da Arena | [AramHex, de czgreat](https://github.com/czgreat/aramhex-data), sob [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): o app compara as cartas entre si e guarda só a letra |
| Nomes, atributos e ícones | Data Dragon, da Riot |
| Ícone de cada elo | CommunityDragon, que publica os arquivos do próprio cliente |

Por que não o tracker.gg: a API pública dele não lista o LoL, e os termos de uso proíbem extrair dados das páginas.

A Riot não dá suporte à API local do cliente e recomenda registrar o projeto no portal dela. Essa API pode mudar em um patch. Se isso acontecer, a parte das partidas para até alguém ajustar `fita/client.py`; o resto continua.

## Na seleção de campeões

A tela **Ao vivo** e um painel por cima do cliente acompanham a seleção:

- **Bans:** o quanto cada inimigo atrapalha os seus campeões, vezes a chance de ele aparecer contra você. O que o seu time já mostrou fica de fora.
- **Picks:** até cinco opções em duas listas, **Meus campeões** e **Qualquer campeão**. Veja abaixo como a nota é feita.
- **Chance da partida:** soma cada rota, as duplas e a sua experiência, e mostra quanto cada pedaço puxou e a margem de erro. Só aparece com campeões dos dois lados.
- **Vantagens:** uma barra por rota, que puxa para o lado de quem leva a melhor, mais as sinergias e a sua experiência com o campeão.
- **Tipo de dano:** quanto do dano de cada time é físico, mágico e verdadeiro. Já conta o campeão que você está mostrando.
- **Sinergias:** uma palavra para cada dupla que joga junto (atirador e suporte, caçador e meio, caçador e topo): forte, boa, normal ou fraca.
- **Plano:** com o campeão confirmado, quem leva vantagem na rota e no mano a mano, e qual time fica melhor conforme a partida dura.

Os três quadros aparecem também no **Simulador** e, depois que a partida abre, no **Ao vivo**, onde o tipo de dano passa a seguir os itens de cada um.

**De onde sai o tipo de dano.** Ninguém publica quanto cada campeão causa de cada tipo, mas o LoL informa isso no fim de cada partida, para os dez jogadores. O app usa a média das partidas que já leu e, em quem ainda não apareceu nelas, parte do kit e dos itens que o campeão costuma fazer. Conferido em 88 times de partidas de verdade, o erro médio foi de uns 5 pontos.

**Escolher e confirmar pelo app.** Na sua vez, uma barra no alto da tela mostra o tempo que falta. Escolha na lista de picks ou busque pelo nome: o seu time já vê o campeão no cliente. Depois clique em **Confirmar**. São sempre dois cliques seus: o app nunca escolhe, confirma, bane nem aceita partida sozinho. Antes da sua vez, dá para mostrar o campeão, mas não confirmar. Na hora do ban, cada sugestão tem um botão **Banir**, e no banco do ARAM, um **Pegar**. A cor da tela acompanha: avermelhada para banir, azulada para escolher, e mais forte quando é a sua vez.

Ao confirmar o campeão, a build padrão é enviada sozinha, e a lista para trocar aparece na tela e em um painel por cima do cliente. Enquanto você só mostra o campeão, o app já vai buscando os números dele, então na hora de confirmar a build costuma estar pronta. Se não estiver, a mais popular vai em um ou dois segundos, e a sob medida entra por cima assim que a conta fecha.

### Filtro de elo

O seletor **Elo** aparece no **Ao vivo**, em **Campeões** e no **Simulador**, e vale para o app inteiro. Dá para escolher um elo só (Ferro, Bronze, Prata, Ouro, Platina, Esmeralda ou Diamante) ou uma faixa, como Ouro+ ou Mestre+. O padrão é Esmeralda+, que é o do OP.GG. No começo de uma temporada o elo de todo mundo volta para trás e quase não há jogos nessa faixa: aí o app usa todos os elos até ela encher, e avisa ao lado do seletor.

- **Nos picks, nos bans, na tier list e na chance da partida,** a força de cada campeão passa a ser a daquele elo. Na primeira vez que você usa um elo, o app baixa a ficha de todos os campeões nele, o que leva uns 20 segundos.
- **O confronto direto** o OP.GG só divulga de Esmeralda para cima. O app usa esse confronto e ajusta pelo quanto cada um dos dois rende a mais ou a menos no elo escolhido.
- **Nas builds,** a mais popular daquele elo abre as estatísticas enquanto o rival não aparece. Com ele na mesa, as duas do confronto vêm antes. O OP.GG divulga uma por elo, então as outras opções continuam de Esmeralda para cima, com isso escrito na tela. A sob medida também não muda, porque depende dos confrontos.

### Trocar alguém de rota

O cliente informa as rotas do seu time. As dos inimigos são deduzidas na seleção, e isso às vezes erra: Ekko e Sylas no mesmo time, por exemplo, vão os dois ao meio e à selva. Quando a partida carrega, o app confere pelos feitiços que o jogo mostra: quem tem Golpear é o caçador, quem compra o item de suporte é o suporte. Se o palpite estava errado, rival, resumo, plano, chance, build e IA se refazem sozinhos. A partir do patch 27.1, o cliente também mostra a rota de cada inimigo nos últimos 15 segundos da seleção: o app lê, corrige o seu rival e refaz a build na hora. Até lá, o que falta é deduzido pelas rotas em que cada campeão costuma aparecer. Se a dedução errar, abra **Ao vivo**, clique em um campeão do quadro **Quem joga em cada rota** e depois em outro do mesmo time: os dois trocam. Vale para o seu time e para o deles, na seleção e na partida, e o rival, os picks, a build, a chance e os painéis passam a seguir a troca até o jogo acabar.

Quando o cliente não informa nem a sua rota, como na escolha às cegas, vale o campeão que você confirmou: com Golpear é a selva, e sem ele é a rota em que você costuma jogar com esse campeão ou, se você quase não joga com ele, a mais comum dele.

### Como a nota de um pick é feita

Antes da nota vem o filtro: **só entra campeão da rota**. O OP.GG lista em cada rota todo mundo que aparece em meio por cento das partidas dela, e aí cabe quem só vai às vezes, como Swain de atirador. O app fica com quem é comum na rota (3% das partidas) ou faz nela uma boa parte dos próprios jogos: um quarto, se a classe dele é a de costume ali, e pouco mais de um terço, se não é. Quem passa, mas joga mais em outra rota, perde até 11 pontos, e a tela diz quanto ele aparece ali. Quem você já jogou três vezes na rota ou pôs no seu conjunto entra sempre. Os outros continuam na aba **Tabela**.

1. **A rota:** a taxa do campeão contra o seu rival, no OP.GG. Enquanto ele não escolhe, vale a vitória esperada contra quem ainda pode cair ali: cada banimento e cada escolha tira gente dessa conta. Se quem bate no campeão já saiu da mesa, ele sobe. Se ainda está livre, a tela avisa e ele perde alguns pontos. Bater nele quer dizer vencer mais do que a força dos dois explica: o campeão forte da vez, que vence de todo mundo, não conta.
2. **Você:** o seu estilo e a sua experiência com ele. A experiência vale por rota: a maestria que você fez com Warwick na selva não conta no topo. Na lista **Qualquer campeão**, ela fica de fora: é o melhor pick mesmo que você nunca tenha jogado com ele.
3. **Cada outro inimigo:** se o campeão derrete o tanque deles, se é alvo fácil para quem pula na linha de trás, se atrapalha quem vive de ataque básico, se elimina o atirador em um combo. O OP.GG não mede isso, porque só cruza quem se enfrenta na rota, então são regras escritas à mão, com peso pequeno e teto. Cada um é lido pelos itens que costuma fazer na rota em que está: Malphite no topo é tanque, e no meio é mago. Na rota de baixo, o parceiro do seu rival conta uma vez e meia, porque você também joga contra ele.
4. **O que falta no seu time:** dano mágico ou físico, linha de frente, iniciação, controle, proteção. Quem aguenta na frente sai da vida e das resistências com três itens, e não da classe: Kayn e Yasuo não contam, e Thresh conta.

A lista rápida aparece na hora. A completa, que pergunta ao OP.GG quem ainda pode cair e relê os primeiros pela build de verdade, entra por cima alguns segundos depois.

Os pesos de estilo, força e experiência são seus, no Simulador. Os rostos embaixo de cada pick mostram a favor (+) ou contra (−) de quem ele joga; passe o mouse para ler o motivo.

### Escolher a build

**A build segue a rota.** O mesmo campeão muda de build conforme a rota, então tudo sai só de jogos dele naquela rota: runas, itens, feitiços, pro players, monos e a sob medida. Se quase ninguém joga com ele ali, o app procura os poucos jogos que existem e avisa quantos são. Com menos de 30 jogos na página de runas mais usada, ele não mostra nem envia build nenhuma, e oferece a da rota mais comum em um botão.

**Buscar uma build.** Em **Campeões**, a aba **Builds** tem a busca por nome e um botão por rota, com quanto o campeão aparece em cada uma. A tier list, a tabela e os melhores picks abrem a build por ali, já na rota certa.

| Grupo | O que é | De onde sai a taxa |
|---|---|---|
| Para esta partida | **Sob medida**: itens, bota e runas calculados contra o seu rival e o time deles, com o motivo de cada um. Com uma chave de IA, também a **Da IA** | OP.GG, no geral e contra o seu rival |
| Pelas estatísticas | com o rival na mesa, a mais jogada e a que mais vence **contra ele**. Depois a mais popular do elo do filtro, a da rota sem olhar o rival, outras runas principais, a do seu elo e a do Mestre para cima | OP.GG |
| Pro players | a última partida oficial de cada pro com o campeão: runas completas, itens, contra quem foi, o placar e o elo dele na solo/duo | Leaguepedia, sem taxa: é uma partida só |
| Monos | jogadores do Diamante para cima que mais jogam com ele no Brasil, na Coreia e na Europa | as últimas 20 partidas de cada um |

- **O que muda contra o seu rival** é o quadro que abre as builds quando ele é conhecido: as runas, a bota, os itens, o começo e os feitiços que as pessoas trocam nesse confronto, com a parcela que faz cada coisa contra ele e contra os outros rivais. Só aparece diferença que não cabe na sorte. Com menos de 100 jogos no confronto, o quadro some e a lista volta a abrir pela mais popular.
- **Pro players** e **Monos** ficam recolhidos, mostrando os três itens que mais se repetem entre eles. Clique para abrir a lista, com uma linha por jogador, e clique em um jogador para ver a build completa dele ao lado.
- **Importar para o jogo** envia o que estiver marcado: runas, itens, feitiços. Dá para misturar as runas de uma com os itens de outra.
- O que você importa na mão vale até o fim da seleção. O envio automático não passa por cima, a não ser que você tenha escolhido a sob medida ou a da IA, que se refazem conforme os inimigos aparecem.
- Qual build é enviada sozinha: em Ajustes, ou pelo botão **Enviar sempre esta** dentro dela. O padrão é a sob medida.
- **As taxas** somam os cinco confrontos mais comuns do campeão, de Esmeralda para cima, e a do seu rival aparece separada. O OP.GG não cruza runa com item, então são duas taxas. A de itens é sempre mais alta, porque só conta quem chegou a fechar os três.
- **Maior taxa de vitória** desconta a sorte: 40 vitórias em 60 jogos não passam na frente de 2.080 em 4.000.
- **Só item de ranqueada.** O Data Dragon marca como do Rift umas cópias que só existem em outros modos. O app barra todas.
- **O elo dos pro players** vem do OP.GG, que liga o jogador à conta de fila dele. O app procura no servidor da liga em que ele joga e no da região de onde ele é, e só aceita se o apelido e o nome de batismo forem os da Leaguepedia: procurar "Faker" na Coreia, por exemplo, devolve outra pessoa que usa esse nome na fila. Se o OP.GG não conhece o jogador, valem as contas que a Leaguepedia lista, e se a conta principal está abaixo de Mestre, vale a melhor entre as que ele tem. Sem conta confirmada ou sem elo na temporada, fica sem ícone.

### Como a sob medida pensa

Ela não copia a build mais usada. Para cada partida, o app:

1. **Começa pela rota:** runas, item inicial, bota e os primeiros itens partem do que as pessoas mudam contra o seu rival. A vitória de cada item quase não muda de um rival para outro, mas o que se compra muda muito: contra Sion, 49% dos Kayn fazem Cutelo Negro em segundo, e contra os outros, 27%.
2. **Lê os cinco inimigos:** a vida, a armadura e a resistência mágica que cada um costuma ter naquela altura, que tipo de dano causa, se vive de ataque básico, se elimina em um combo, se cura, se prende.
3. **Faz a conta de cada item:** quanto ele aumenta o seu dano nesses cinco e quanto aumenta o tempo que você fica de pé contra o dano deles. O peso de cada lado depende do seu campeão: atirador vive de dano, tanque vive de ficar de pé. O do rival depende da rota: no topo e no meio ele pesa seis vezes mais que os outros no primeiro item, na selva pouco mais que os outros, e embaixo contam os dois da rota. Do quarto item em diante vale o time inteiro por igual, e o peso de dano e de resistência acompanha o que as pessoas compram com aquele campeão: Shen abre com Hidra e Aurora e termina de tanque.
4. **Olha o seu time**, com quem já confirmou: se ninguém aguenta na frente, se vocês só causam um tipo de dano, se alguém já corta cura. Se o campeão tem mais de um jeito de itemizar, isso ajuda a escolher qual.
5. **Confere com a realidade:** o que o OP.GG mostra do item naquela posição e naquele campeão entra na conta, mais forte nos primeiros itens. Item que quase ninguém compra tão cedo perde pontos.
6. **Corta o que não serve:** contra um time que só causa dano físico, item que só dá resistência mágica nem entra na lista, e a tela explica por que o popular ficou de fora.

A tela mostra o motivo de cada item, um quadro **Inimigo por inimigo** com os itens que respondem a cada um e os **Populares que ficaram de fora**. No meio da partida, **Refazer com a partida atual** respeita o que está na sua mochila e pesa mais quem está forte.

É um modelo: usa atributos de verdade, mas não simula habilidade por habilidade. Conferido às cegas na versão 1.1.9, em 132 confrontos do OP.GG, com o confronto escondido da conta, os três primeiros itens dela venceram 0,3, 0,4 e 0,7 ponto acima da média da posição. Os da mais popular ficaram em 0,1. É ganho pequeno, de décimos: build ajuda, e quem decide a partida é você. A conta está em `fita/tailor.py`, a leitura dos inimigos em `fita/foes.py` e as listas de quem cura, prende ou elimina alguém em `fita/kits.py`.

### Respostas prontas

Com os dez campeões na mesa, o app deixa de duas a três respostas prontas para o caso de alguém disparar: "Se Zed ficar forte: Ampulheta de Zhonya". Para cada inimigo, a conta da sob medida é refeita com ele bem na frente dos outros, e fica o item que mais ganha valor com isso e que responde a ele.

Elas aparecem na seleção, no **Ao vivo** e no painel **Sua build**. Saem só da composição, antes do jogo, e não mudam com o que acontece na partida: quem vê que o Zed ficou forte e decide é você.

### Feitiços

**Trocar D e F** inverte os dois na seleção. Dá para usar os da build, e o Flash fica na tecla em que você já usa ele. Por padrão os feitiços não vão junto com o envio automático: ligue em Ajustes se quiser.

### O que ele escreve no cliente

Uma página de runas e um conjunto de itens com nome começando em **Nome Banido**, e os feitiços só quando você pede. As suas páginas e os seus conjuntos não são tocados, e a lista original de conjuntos fica guardada em `itens-antes-do-fita.json`, junto dos seus dados. No ARAM ele espera a troca de campeões assentar por 4 segundos.

Na Arena vai só o conjunto de itens, que aparece apenas na loja de lá: o modo não usa runas. Com a **Bravura**, o LoL só conta quem caiu quando a partida carrega. Até lá fica na loja uma lista por tipo de campeão, e a build do sorteado entra no lugar assim que ele aparece. O que vai em cada modo está em [Cada modo de jogo](#cada-modo-de-jogo).

No seu clique, ou no seu toque [pelo celular](#no-celular), ele também escolhe, bane, troca com o banco do ARAM, entra na fila e aceita a partida. Nunca por conta própria.

### Resumo da rota

Com o campeão confirmado e o rival na mesa, o primeiro quadro diz a postura (**Jogue avançado**, **Jogue recuado** ou **Rota parelha**), em que níveis você é mais forte e em que níveis é ele, o que fazer e o que respeitar em cada um. Embaixo, a conta é da dupla: quem entra e mata junto ganha o nível 2 e o 6, quem protege cresce com quem cresce, e cada tipo de suporte leva vantagem sobre outro. Na selva, em vez da onda, entra a rota mais fácil de visitar.

A faixa de 1 a 11 mostra quem é mais forte em cada nível: azul é você, coral é ele, e a cor cheia é vantagem grande. O mesmo resumo aparece por cima do jogo na tela de carregamento e fica, mais curto, até os 3 minutos.

**De onde sai.** Ninguém publica a força de cada campeão nível por nível. Ela parte de uma folha feita à mão, em `fita/matchup.py`, e é corrigida pelo que o OP.GG diz do confronto: quem ganha a rota, quem mata sozinho, a taxa de vitória, o estilo que mais funciona e quem cresce mais em partida longa. A folha foi acertada olhando 203 confrontos e, sozinha, concorda com o OP.GG sobre quem ganha a rota em 85% deles. É uma estimativa, e está escrito na tela.

## Tier list

Em **Campeões**, a aba **Tier list** traz as cinco rotas lado a lado, do S+ ao D, com taxa de vitória, escolha, banimento e quanto cada campeão subiu ou desceu no patch. A nota é a do OP.GG, de Esmeralda para cima, e se atualiza com o meta. Os seus campeões aparecem marcados. Quem só vai para a rota de vez em quando fica de fora e aparece na aba **Tabela**.

## Painéis na partida

| Painel | O que mostra | Como vem |
|---|---|---|
| Resumo | como jogar a rota e quem é mais forte em cada nível, com o seu nível marcado. Nos modos sem rota, é o resumo da luta. No treino, os combos do campeão | no carregamento e até os 3 minutos. No treino, sempre |
| Aviso de tilt | o seu placar e um conselho para a cabeça, quando você morreu demais e quase não participou de abate | enquanto você está morto |
| Tier das cartas | no ARAM: Desordem e na Arena, um selo de S+ a D em cima de cada carta ou item oferecido | na hora de escolher |
| Farm | quanto você está acima ou abaixo da meta, com a barra e o risco da meta. O til (~) é estimativa, porque o jogo só informa de 10 em 10 | só quando sai do normal |
| Ouro | a diferença em itens entre os times e contra o seu rival, com a barra | só quando sai do normal |
| Próximo passo | o próximo ponto de habilidade e quanto falta de ouro para o próximo item da build, os dois juntos | com Tab |
| Sua build | a build inteira na ordem, com o que você já comprou marcado, e as [respostas prontas](#respostas-prontas) | com Tab |
| Objetivos | dragão, vastilarvas, Arauto, Barão, inibidor e torre do nexus, e quantos ainda têm o bônus do Barão ou do Ancião. Os horários são os do modo | sempre |
| Sua rota | você contra o rival: farm, ouro em itens, nível e abates | com Tab |
| Rota por rota | a diferença de ouro em itens de cada dupla, num painel à parte | desligado, porque o placar do Tab já mostra |
| Seu ritmo | o seu farm, ouro, participação e visão do lado da média do seu elo nesta altura da partida | com Tab |
| Cura deles | quem se cura do lado de lá, os itens com roubo de vida que eles já têm, e se alguém do seu time tem corta-cura | com Tab |
| Dano deles | quanto é físico, mágico e verdadeiro, e quanto você reduz dos dois primeiros | com Tab |
| Feitiços deles | os dois feitiços e a ultimate de cada inimigo, com o tempo de recarga de tabela | com Tab |
| Seu treino | o que você escolheu treinar no Coach e a meta | com Tab |

### Encaixadas na tela do jogo

Quatro peças não são painel: ficam em cima do que o próprio LoL desenha, e o clique passa por elas.

| Peça | Onde fica | Quando aparece |
|---|---|---|
| Habilidade a subir | uma moldura no botão que a ordem manda subir, com o nome do lado | quando você tem ponto sobrando |
| Falta para o item | em cima do seu ouro: quanto falta e a barra do que você já tem | a partida inteira |
| Ouro no placar | dentro do placar do Tab, a diferença de cada rota na linha dela. A seta aponta para quem está na frente: uma, duas a partir de 400 e três a partir de 800 | com Tab |
| Raio-X | na carta de cada jogador, com os dois times no vão entre as fileiras | na tela de carregamento |

O lugar sai das medidas do próprio jogo: a altura da janela e a **Escala da interface** que você usa nas opções dele. Foi conferido em cima de uma partida de verdade em 1920 por 1080. Cada uma se desliga na lista **Painéis** ou em Ajustes.

**Seu ritmo.** A média é a dos outros jogadores da sua rota nas partidas que o app já leu, que o LoL juntou pelo nível, neste mesmo minuto de jogo. São números de partidas que já acabaram. O LoL não diz ao vivo quanto ouro você ganhou, então o app soma o que entra, e na conferência com partidas de verdade errou no máximo 7%. A média de visão é a menos exata: o LoL só conta a visão no fim, e o app deduz como ela cresce olhando partidas de tamanhos diferentes.

### Arrumar os painéis

**Segure Tab** para arrumar: os painéis se soltam, você arrasta para mover, passa o mouse e clica no × para tirar. O botão **Painéis**, que aparece no alto da tela, abre a lista para colocar de volta. Ele também sai do lugar, e fechado ocupa quase nada. A posição e a escolha ficam guardadas. Em Ajustes dá para dizer se cada um fica sempre na tela, só com Tab ou desligado, e para posicionar tudo fora da partida em **Escolher onde ficam**.

**Transparência.** O fundo dos painéis deixa ver o jogo por trás, e o texto continua firme, porque são duas camadas separadas. A régua fica em Ajustes, de 0% (tampa tudo) a 90% (praticamente só o texto, com sombra). Vem em 34%.

**Tamanho.** De 70% a 150%, na régua ao lado da transparência. Muda na hora, com a escala do Windows já descontada. Nenhum painel passa da beirada da tela quando cresce.

"Sair do normal" é estar 5 de farm acima ou abaixo da meta, ter mil de ouro de diferença entre os times ou 500 contra o seu rival. A meta é o seu ritmo ou o dos seus rivais de rota naquele minuto, o que for maior, ou a que você definir em Ajustes.

**Minimapa pisca.** Uma moldura dourada acende em volta do minimapa por um segundo e meio, a cada 30 segundos, ou no intervalo que você escolher em Ajustes. É só um relógio: ela não sabe nada do que está no mapa. O lugar sai da escala e do lado que você usa nas opções do próprio jogo. Se não cair certinho em cima, segure Tab, arraste e puxe pelo canto dourado. Fora do Summoner's Rift, não pisca.

**Aviso de tilt.** Aparece quando você morre com 5 mortes ou mais, pelo menos 4 a mais que abates, e menos participações do que mortes. Some quando você volta, e só repete se vierem mais 3 mortes sem melhorar. No ARAM, começa em 9.

O LoL precisa estar em **Sem borda** ou **Janela**. Os painéis são janelas comuns do Windows, sem injetar nada no jogo, e tudo sai do placar, da sua própria barra e dos avisos que o jogo dá para todo mundo. As duas exceções ele lê na tela, como você: o título das cartas do [ARAM: Desordem](#cartas-do-aram-desordem) e da [Arena](#arena), e o nome dos campeões nas cartas do carregamento, para saber em qual delas escrever.

**Por que não existe um cronômetro dos feitiços inimigos.** As regras da Riot proíbem ferramentas que acompanhem a recarga de feitiço ou ultimate do inimigo, inclusive quando é o jogador que clica. O que o app mostra é a tabela, igual para todo mundo antes da partida começar. O próprio jogo resolve o resto: segure Tab, clique no feitiço do inimigo logo depois que ele usar, e o chat avisa o time.

As mesmas regras proíbem um app que lê a partida e manda o jogador fazer algo. Aqui nada reage ao que o inimigo faz: o resumo da rota fica pronto antes de o jogo começar e não muda, o pisca do minimapa é um relógio, e o aviso de tilt só olha o seu placar. A Riot não publica uma lista do que é aprovado: se quiser ser mais conservador, deixe os painéis em "Só com Tab apertado".

### Cartas do ARAM: Desordem

Na hora de escolher, cada carta ganha um selo com o tier dela **para o seu campeão**, de S+ a D, e com a posição dela entre as da mesma cor: "3ª de 47". É a posição que desempata duas cartas com a mesma letra. A lista inteira, por cor, está em **Campeões**, na aba **ARAM**, e no **Ao vivo** durante a partida, com o nome em dourado nas cartas que rendem mais com aquele campeão do que com os outros.

- **De onde vem o tier.** Dos números do AramHex, que soma dezenas de milhões de partidas do modo no servidor chinês. A conta é do app e é feita campeão por campeão, para os 173. As suas escolhas não entram nela.
- **Como a conta é feita.** O ganho da carta é a vitória com ela menos a vitória de costume daquele campeão, separado por faixa de habilidade, para a carta não parecer boa só porque quem joga bem gosta dela. Os 5% melhores pesam mais. Com pouco jogo, a conta se apoia no que a carta faz em geral e no quanto quem joga com o campeão a escolhe. E o que a carta faz em qualquer um vale um pouco menos do que o que ela faz nele. Está tudo em `fita/grades.py`.
- **Como ela foi conferida.** Escondendo os jogos dos 5% melhores e deixando a conta escolher entre três cartas sorteadas da mesma cor. Ela pegou 95% do que daria para ganhar acertando sempre. Escolher pela mais popular pega menos de um terço. Com os números que o OP.GG publica dos outros servidores, a concordância é de 0,8, em uma escala em que 1 é igual.
- **O que a letra compara.** A carta com as outras da mesma cor naquele campeão, porque é entre elas que você escolhe. Uma prata S é a melhor entre as pratas, e não melhor que uma prismática B. Carta que quase nunca é oferecida ao campeão fica com ? na lista do app e sem selo no jogo.
- **Por que não tem a taxa de vitória.** A Riot não permite que apps mostrem a taxa de aprimoramento. Ela entra na conta e é descartada: não fica nem no banco.
- **Como ele sabe quais cartas apareceram.** O jogo não informa isso a programa nenhum. Então o app faz o que você faz, olha: fotografa a faixa da tela onde ficam os títulos e lê com o leitor de texto que já vem no Windows. Só nesse modo, só com o jogo na frente, em um processo separado e de prioridade baixa. A foto é descartada na hora e nada sai do PC.
- **Quando pode falhar.** Se o Windows não tiver leitor de texto instalado, se o LoL estiver em tela cheia exclusiva, ou se a Riot mudar o desenho da tela de cartas. Sem ter certeza do nome, ele não põe selo nenhum.

O desenho do selo também é seu: losango nas cartas e anel nas listas do app, ou um dos dois em tudo. Se preferir jogar sem isso, é só desligar em Ajustes. A escolha continua sua: o app não clica em carta nenhuma.

### Arena

O mesmo selo aparece em cima das cartas e, quando uma bigorna abre, em cima dos itens **prismáticos** e **lendários**: "3ª de 75" para carta, "3º de 49" para item. Em **Ao vivo**, e em **Campeões**, na aba **Arena**, ficam a build na ordem de compra, os prismáticos do melhor para o pior e a lista inteira de cartas daquele campeão. Quando você confirma o campeão, a build vai para a loja. Enquanto a partida carrega, Ao vivo mostra tudo isso do campeão que ficou com você.

- **As listas são as do próprio jogo.** As 250 cartas e os 49 prismáticos que a Arena oferece na versão 16.24 saíram dos arquivos do LoL. Os sete itens antigos que os convidados de honra dão, como a Navalha Sangrenta, são comparados só entre eles. Escolha que não depende do campeão, como trocar uma carta ou pegar ouro, fica sem selo.
- **É uma estimativa, e a tela diz isso.** Ninguém publica o tier da Arena por campeão de um jeito que outro app possa usar. A conta é daqui, campeão por campeão, e nenhuma escolha sua entra nela.
- **Carta que também existe no ARAM: Desordem** vale o que ela rende naquele campeão lá, na mesma conta de cima.
- **Carta que só a Arena tem** é prevista. Cada uma tem etiquetas do que ela premia, postas à mão: ataque básico, vida, prender inimigo, curar aliado. As cartas do Desordem ensinam quanto cada etiqueta vale para cada campeão, e a conta aplica isso na carta nova.
- **Item** segue o que o campeão mais faz no Desordem, na versão da Arena. A build parte dos três itens que os jogadores mais fazem juntos com ele e completa sem repetir família nem misturar jeitos de jogar. O prismático é previsto como as cartas, pelos atributos e pelo que ele faz.
- **Como ela foi conferida.** Com o que os jogadores de 60 campeões mais usam na Arena, segundo o ggez.gg. De cada dez cartas que eles preferem, oito estão nos 20% de cima da lista do app. Dos prismáticos, nove. Dos lendários, nove estão nos 10% de cima. No sorteio seriam duas, dois e um. A força geral de cada carta e de cada prismático, uma nota de -2 a 2 que entra com peso menor, foi posta à mão olhando a lista geral de lá. Por campeão, nada de lá entrou na conta.
- **O que fica de fora.** Ouro, objetivos, duelo de rota e aviso de tilt: são vários times, e o adversário muda a cada rodada.

A conta está em `fita/arena.py`, e as etiquetas em `fita/arena.json`.

### Cada modo de jogo

| Modo | O que o app faz |
|---|---|
| Ranqueada, normal e Clash | tudo |
| Jogo Dinâmico | tudo, com os horários de lá: Barão aos 12 minutos e Ancião aos 15. Como não há seleção de campeões, a build dos dois que você deixou no saguão vai para a loja enquanto você espera |
| Personalizada | tudo. No um contra um, quem está do outro lado é o seu rival, seja qual for a rota dele |
| Modo de Treino | build, runas, ordem das habilidades, meta de farm, objetivos e os **combos do campeão**, com o vídeo de cada um. Sem aviso de tilt, sem pausa e sem gastar a sua chave de IA |
| ARAM, ARAM: Desordem e Rei Poro | build e runas do ARAM, tier das cartas no Desordem, **resumo da luta**, sob medida contra os cinco e respostas prontas |
| Arena | [veja acima](#arena) |
| URF, Todos por Um, Lua Sangrenta e Blitz do Nexus | a build do Rift na rota em que o campeão mais joga, resumo da luta, sob medida contra o time inteiro, ouro e tipo de dano. Não há estatística pública desses modos |
| Treta, Clássico e ARAM: Desordem Raiz | nada. A Riot não aprova que aplicativo junte ou mostre dado da Treta nem do Clássico, e o Desordem Raiz é feito dele. O app fica quieto: sem build, painel, placar nem highlight. O que uma versão anterior guardou segue no seu PC, e só não aparece |
| TFT e Enxame | nada: é outro jogo |

Modo novo é reconhecido pelo mapa, então o app já abre com o que dá para saber dele. A tabela está em `fita/modes.py`.

**O resumo da luta** troca o resumo da rota onde não há rota. Ele olha os dez campeões e diz quem quer entrar e quem quer ficar longe, onde é o seu lugar na luta, o que respeitar em cada um deles, de que tipo é o dano deles e se vale cortar cura. Sai só da composição, com uma folha feita à mão (`fita/kits.py` e `fita/matchup.py`). Fica pronto no carregamento e não muda com o que acontece na partida.

**A sob medida do ARAM** começa pelos três itens que mais se jogam com o campeão no modo. O resto é a mesma conta do Rift, inimigo por inimigo.

## Partidas

A lista traz tudo o que o histórico do seu cliente do LoL guarda, de qualquer modo, com um filtro no alto e a contagem de cada um. Só aparecem os modos que você já jogou. Em cima da lista fica o resumo do filtro: vitórias, KDA, tempo de jogo e os campeões que você mais joga nele. Partida refeita aparece na lista e fica fora da conta.

- **As que o coach analisa** (Solo/duo e Flex, ou as filas que você marcar em Ajustes) abrem na análise de sempre.
- **As outras** abrem o placar, com todos os jogadores: nota, abates, dano, ouro, farm e itens. A nota ali sai só do próprio placar. No ARAM: Desordem, também as cartas de cada um, com o tier. Na Arena, os times pela colocação. Os nomes e os números dos outros jogadores o app busca aos poucos, com o cliente aberto. Se você abrir uma partida antes disso, ele busca na hora.
- **Uma coisa não se mistura com a outra.** ARAM, normal e os demais modos não entram nas suas médias, no estilo, no gráfico de elo nem na conferência da previsão. O Jogo Dinâmico também fica de fora do coach, porque ouro, ondas e objetivos têm outro ritmo.

Na primeira vez, o app lê em segundo plano tudo o que o cliente soltar, até pelo menos o começo do ano passado. Dali em diante, cada partida entra sozinha, um ou dois minutos depois do fim.

## Início

No alto fica a arte do campeão que você mais joga, com o seu elo, a nota média, a taxa de vitória e o KDA das partidas que o coach analisou. Embaixo:

- **Últimas partidas,** com a nota e o lugar entre os dez em cada uma.
- **Seu ano, dia por dia.** Um quadrado para cada dia das últimas 26 semanas: azul é dia com mais vitórias, vermelho é dia com mais derrotas, e a cor fica mais forte até três de diferença. Passe o mouse para ver o placar do dia.
- **A hora em que você joga melhor.** Quem procura o melhor horário entre dezenas sempre acha um, mesmo que os resultados sejam sorteados. Por isso o app embaralha os seus resultados 400 vezes e refaz a busca: um horário só aparece se o acaso chega tão longe em no máximo 5% delas. Sem isso, a tela diz que a diferença cabe na sorte e mostra só as partes do dia. Precisa de umas 40 partidas.
- **Com quem você ganha:** quem apareceu do seu lado em quatro partidas ou mais, com a taxa de vitória e as rotas dos dois. Quem apareceu uma ou duas vezes é coincidência da fila, e a partida conta como sozinho. Na Arena, só vale a dupla.

O calendário, a hora e as duplas contam todos os modos, menos contra bots, treino, personalizada e partida refeita. Para saber quem jogou com você, o app pede ao cliente do LoL o placar inteiro de cada partida dos últimos seis meses, uma por segundo, só com você fora da fila e da partida. Acontece uma vez, e de quebra o placar passa a abrir com o cliente fechado. Fica tudo no seu PC. Quem escondeu o nome fica de fora.

## Raio-X dos jogadores

Quando a partida abre, o app lê no seu cliente o elo, a maestria e as últimas 20 partidas de cada jogador e resume em palavras: "especialista", "vem de 4 derrotas seguidas", "raramente vai de selva". Quem escondeu o nome no jogo fica de fora, porque a Riot não permite analisar esses jogadores. Dá para desligar em Ajustes.

## Coach

### Uma partida por dentro

Um ou dois minutos depois do fim da partida, a análise abre sozinha. O app busca a partida pelo número dela, porque a lista do cliente às vezes só se atualiza quando a seguinte termina. Se ele fechar nesse meio tempo, continua de onde parou na próxima vez que abrir. Se você já estiver na fila, na seleção, em outra partida ou mexendo no app, ela só avisa. A janela aparece por cima, sem tomar o teclado. Dá para desligar em Ajustes.

O coach mostra:

- **Como foi:** a chance de vitória minuto a minuto, a nota dos dez e onde você mais morre. Veja abaixo de onde sai cada um.
- **O parecer:** o que decidiu, a fase de rotas, os objetivos e a luta que mais pesou.
- **O vídeo,** com todos os clipes daquela partida. Ele anda junto com a linha do tempo: arraste a linha e o vídeo vai para aquele minuto, toque o vídeo e a linha acompanha. Em **Mapa** você vê onde os dez estavam. Partida que não foi filmada só tem o mapa.
- **Seus erros,** do mais caro para o mais barato, cada um com o clipe: passe o mouse para tocar, clique para abrir grande, com os lances na ordem.
- **Rota por rota:** o que cada posição do seu time deixou passar e o que fez bem. Erro de colega vem com o que dava para **você** fazer a respeito, porque é só isso que está na sua mão.
- **Objetivos e lutas:** em cada Dragão, Barão, Arauto e Vastilarvas, quem estava lá, quem estava longe e quem estava morto, se dava para disputar e se houve troca. Em cada luta, quantos eram de cada lado e o que veio depois.

#### Como foi

- **Chance de vitória, minuto a minuto.** Leva em conta quanto do ouro do jogo está com cada time, os dragões de cada um, o Barão e os inibidores no chão. Os trechos em que ela mais mudou ficam marcados, com o que cada lado fez ali. Clique no gráfico para ver aquele minuto no mapa.
- **A nota dos dez,** de 0 a 10. Cada número é comparado com o costume da própria rota, então suporte concorre com suporte. Pesam o ouro contra o rival (22%), abates e assistências (18%), mortes (18%), dano no time (14%), dano em objetivos e torres (10%), visão (8%), participação nos abates (5%), controle (3%) e o quanto você aguenta (2%). 5,5 é o jogador médio. Quem fica em primeiro é o melhor em campo, e o melhor do outro time também leva a marca dele.
- **Onde você morre:** as mortes das últimas 20 partidas naquela rota, juntas num mapa só, e a frase que elas contam. A comparação é com os outros jogadores da sua rota, nas mesmas partidas.
- **Me xinga e Me elogia,** no alto da análise. O texto usa só o que aconteceu na partida. Com chave de IA, quem escreve é ela. Sem chave, ou se ela demorar mais de 25 segundos, sai o do app. Clique de novo para outro texto. A zoeira é com a partida: o que passar disso é descartado antes de aparecer.

As duas contas são estimativas, e só aparecem depois que a partida acaba.

- **A da chance** foi ajustada em 7.620 partidas profissionais públicas, minuto a minuto, e acertada para a fila comum com 9.879 partidas públicas de Diamante e 72 de elos mais baixos. As profissionais são de 2014 a 2018, e por isso a conferência foi feita nas 72, que são recentes, sem que os pesos as tivessem visto. Quando a conta disse perto de 10%, o time venceu 5% das vezes. Perto de 30%, 26%. Perto de 50%, 49%. Perto de 70%, 72%. Perto de 90%, 88%. A conta está em `fita/odds.py`.
- **A da nota** usa o costume de cada rota nessas mesmas 72 partidas. A maior parte dos pesos partiu do que mais separa quem vence de quem perde nelas. Dano no time, controle e o quanto você aguenta foram postos à mão. O melhor em campo sai do time que venceu em 93% das vezes. A conta está em `fita/tens.py`.

Ele cobra as cinco posições pelas mesmas perguntas, cada uma com a sua régua: quem faltou quando o objetivo caiu, e o que fazia; quem saiu da rota e voltou sem nada; quem nunca saiu dela enquanto o rival rodava o mapa; qual luta foi perdida porque faltava gente; qual foi ganha e não virou torre nem objetivo; quem ficou tempo demais depois de uma jogada boa; qual rota o caçador esqueceu; que objetivo ficou minutos em campo com o time na frente; qual torre caiu sem defesa e sem troca; quando a vantagem escapou. Objetivo entregue em troca de algo do mesmo valor não conta como erro.

**Quão minucioso** ele é você escolhe na própria partida ou em Ajustes:

| Nível | O que aparece |
|---|---|
| Só o que decidiu | o que mudou o resultado, e nada mais |
| Equilibrado | o que mais pesou em cada posição |
| Detalhado | também o que custou pouco, mas se repete |
| Não perdoa nada | tudo o que foi registrado, até a luta de um abate só |

O nível também vale para o tamanho e a profundidade do que a IA escreve.

**O quanto dá para confiar.** Abate, torre e objetivo têm hora, lugar e autor exatos. A posição de cada jogador o LoL grava uma vez por minuto, e o app completa com os abates e objetivos em que a pessoa apareceu. Entre um ponto e outro, o caminho é estimado. Por isso "estava longe" só é dito quando nem correndo a pessoa chegaria, ou quando a estimativa passa muito do limite; na dúvida, a tela diz "podia estar a caminho" e o achado pesa menos.

**O preço de cada erro.** A ordem dos erros é o ouro que cada um custou:

- **Uma morte** tem três pedaços: o que ela pagou a eles (abate, assistência e o extra por sequência), o que você deixou de ganhar fora do jogo e o que eles levaram logo depois.
- **Farm** vale 21 de ouro por ponto. **Luta perdida** vale a diferença de ouro que ela abriu, e quem faltou ou entrou em menor número responde por cerca de um terço.
- **Objetivo** entra pelo que paga mais uma estimativa do bônus, que o LoL não paga em ouro: Vastilarva 100, torre 500, Arauto 600, Dragão 700, o terceiro 900, a Alma e o Barão 2.000, o Ancião 2.500. Se faltou mais de um, a conta se divide.
- **O mesmo ouro entra uma vez só.** Se uma morte aparece em dois erros, quem fica com ela é o que explica melhor, e o outro sai como "já contado".
- **O que não dá para contar em ouro,** como visão, fica com um peso fixo e sem preço na tela.

É estimativa: o cliente não informa quanto cada abate pagou. A conta está em `fita/ledger.py`.

### Depois de uma sequência ruim

Três derrotas seguidas na mesma sessão, com menos de duas horas entre uma e outra, acendem um aviso no Início e na análise. Ele diz há quanto tempo você está nisso e o que aconteceu das outras vezes em que você jogou mais uma. Só avisa: não bloqueia nada, e some quando você clica em **Entendi** ou depois de três horas parado.

### Pausa entre partidas

Quando a partida acaba, um cronômetro aparece no alto do app e por cima do cliente do LoL, perto do botão de jogar de novo: 5 minutos em uma partida normal, 15 se você perdeu ou saiu 1/todos. Se entrar na fila antes, ele lembra quanto falta. Só avisa: não trava a fila, não recusa partida e some no ×. Em Ajustes dá para deixar só depois de partida ruim, ou desligar. Partida refeita não conta.

### Caderno de confrontos

Em **Campeões**, a aba **Confrontos** tem uma página para cada rival de rota que você já enfrentou: vitórias e derrotas, o ouro aos 14 minutos em média, as últimas partidas e um campo para anotar. Na próxima seleção contra ele, a página aparece no **Ao vivo**. Dá para anotar também no fim da análise de uma partida, e sobre quem você ainda não enfrentou. Fica só no seu PC.

### A previsão acerta?

A chance que o app dá em cada draft fica guardada quando a partida abre, com os dez campeões na mesa, e é comparada com o resultado. A seção fica no **Coach** e mostra o que o app dizia, o que aconteceu e quanto disso a sorte explica. Com menos de dez partidas, ela avisa que ainda é pouco para julgar.

### Fase a fase

A aba **Fase a fase** do Coach corta a partida de sete em sete minutos e dá uma nota de 0 a 100 para cada pedaço. 50 é a média do seu elo: os outros jogadores da sua rota nas suas partidas, que o LoL junta pelo nível.

1. **Escolha** a rota, a fila e se quer ver o que melhorar ou os seus pontos fortes. A fase mais fraca, ou a mais forte, vem marcada.
2. **Três abas** mostram os números que mais pesam naquela fase, com a sua média, a do elo e o "melhor que". "Melhor que 40%" quer dizer que, pegando uma partida sua e uma deles ao acaso, a sua sai melhor em 40 de cada 100 vezes.
3. **A média móvel** mostra se você está melhorando, com a linha do elo ao lado. Dá para trocar entre 5, 10 e 20 partidas. Se você começou um treino, uma linha tracejada marca o dia.
4. **Partidas recentes** traz o valor daquele número em cada jogo. Clique para abrir a análise.

O ouro entregue nas mortes e o que os abates renderam usam a mesma conta dos erros, com uma estimativa para os objetivos. Visão e dano o LoL só informa no total da partida, então ficam no Resumo.

### A temporada

Cada partida guardada vira até 39 medidas por jogador, separadas em início, meio, fim e jogo inteiro. A prioridade de treino é a distância entre você e o seu rival de rota, vezes o quanto aquele número anda junto com a vitória nas suas partidas. O que você já faz melhor que eles só entra se despenca quando você perde. **Treinar isso** guarda a meta, que aparece na seleção, no **Ao vivo** e no painel **Seu treino**, e cada partida nova mostra se você bateu.

Com poucas partidas a conta é instável. Abaixo de 10, trate como pista.

## Highlights

O quadro junta as suas melhores jogadas de todas as partidas guardadas: abate duplo a penta kill, sequência sem morrer, abate solo, luta ganha com menos gente, um contra dois ou mais, ace, fim da sequência de alguém, objetivo roubado ou ganho na disputa, torre sozinho, backdoor e a luta que virou ou decidiu a partida. Quem joga de suporte entra pelas lutas em que esteve em todos os abates. A letra vai de C a S, e lances da mesma jogada viram um highlight só.

Roubo de objetivo é certeza quando o app acompanhou a partida ao vivo, porque o jogo avisa. Nas outras, ele deduz por quem estava no lugar, e o texto diz isso.

**Nos modos que o coach não analisa** (ARAM, Desordem, Arena, URF, Jogo Dinâmico, treino, personalizadas e contra bots), o histórico não traz a partida minuto a minuto. Lá as jogadas saem do que o próprio jogo conta ao vivo: a hora de cada abate, torre e objetivo e, a cada dois segundos, a sua vida e quantos de cada lado estão de pé. Por isso elas só existem para partida filmada, e nenhuma diz em que lugar do mapa foi. Cada modo tem as suas:

- **ARAM e Desordem:** de abate triplo para cima, último de pé contra vários, luta ganha com menos gente viva, estar em todos os abates da luta. Abate duplo sozinho não entra, porque lá sai toda hora.
- **Arena:** virada depois de perder a dupla, a dupla inimiga inteira na sua conta e o lance do título.
- **Qualquer um:** abate no mano a mano com a vida no fim, sequência sem morrer, fim da sequência de alguém e objetivo roubado. Contra bots vale metade.

Ficam no máximo oito por partida. A conta está em `fita/moments.py`.

## Clipes em vídeo

**Sozinhos.** Com o app aberto, ele filma cada partida enquanto você joga, em qualquer modo. Um ou dois minutos depois do fim ele corta os highlights e, nas filas que o coach analisa, também os momentos dos seus erros e os lances que o parecer cita. O resto é apagado. Os vídeos ficam em `Vídeos\Nome Banido`, nas pastas `Highlights`, `Erros` e `Lances`, em `.mp4`, e tocam dentro do app.

- **Quais modos:** todos, até você desmarcar algum em **Ajustes**, em **Clipes**. Modo que a Riot lançar depois já entra, em Outros modos.
- **O que é filmado:** só a janela do LoL. É a mesma porta do Windows que o OBS e o Discord usam. Nada é injetado no jogo e nada sai do seu PC.
- **O som** é só o do jogo: Discord, música e navegador ficam de fora, e o microfone nunca é gravado. Em **Ajustes**, dá para trocar para tudo que toca no PC, ou para nada. Separar o som de um programa é coisa do Windows 11 e de boa parte dos Windows 10 atualizados. Onde não dá, o clipe leva tudo que toca no PC, e **Ajustes** avisa.
- **No Windows 10,** gravar uma janela pinta uma borda amarela em volta dela, então lá o app grava o pedaço da tela onde o jogo está, e só enquanto ele está na frente. Se você der Alt+Tab, a gravação para e volta quando você voltar.
- **O peso:** quem comprime é a placa de vídeo (NVIDIA, AMD ou Intel). O app testa os jeitos de gravar e fica com o mais leve que funciona no seu PC. Se nenhum funcionar com a placa, ele usa o processador, em 720p. Se o jogo perder quadros, troque a qualidade em Ajustes ou desligue a gravação.
- **O espaço:** uma partida ocupa por volta de 2 GB enquanto é gravada e volta a zero depois dos cortes. Os clipes têm um limite, de 10 GB no começo. Passou dele, saem primeiro os lances e os erros mais antigos e depois os highlights mais fracos.
- **Testar a gravação,** em Ajustes, grava quatro segundos e mostra o resultado na hora. Vale fazer uma vez antes da primeira partida.
- Se o app fechar no meio da partida, ele continua a mesma gravação quando abrir de novo.

**De partida que não foi filmada.** Abra a jogada e clique em **Gravar em vídeo**: o app pede o replay ao cliente do LoL, abre, leva a câmera até o lance e usa o gravador do próprio jogo. **Assistir no replay** só abre e pula para o lance.

- Precisa do cliente aberto e de nenhuma partida em andamento. Enquanto grava, não passe o mouse por cima do replay: isso solta a câmera.
- Na primeira vez, o app pede para ligar o `EnableReplayApi=1` no `game.cfg` do LoL. É a opção da Riot que deixa um programa controlar o replay. Não vale para partida, e o arquivo original fica guardado como `game-antes-do-app.cfg`, junto dos seus dados.
- **O LoL só abre replay do patch atual.** De partida de patch antigo dá para ver no mapa, não em vídeo.
- O cliente aceita uns dez downloads de replay por hora.
- O que você gravar à mão com o gravador do LoL também aparece no quadro, no filtro **Só com vídeo**.

## Trajetória de elo

O gráfico é um cartão pequeno no **Início**, ao lado das últimas partidas. Ele tem três vistas:

- **Saldo:** vitórias menos derrotas, partida a partida, na temporada inteira. O pico de elo da temporada aparece marcado na data dele.
- **PDL:** o elo oficial depois de cada partida.
- **Passadas:** como cada temporada terminou e até onde você chegou nela.

Passe o mouse, ou use as setas do teclado, para ver cada ponto: dia e hora, saldo, campeão, placar e, quando o app sabe, o elo e o PDL. Clique para abrir a partida. Embaixo fica o período: 7 dias, 30 dias, a temporada ou tudo. Só aparece o período que muda alguma coisa no gráfico.

**De onde sai o saldo.** Do próprio cliente do LoL, que guarda o resultado das partidas antigas. Na primeira vez que você abre o LoL com o app ligado, ele lê as ranqueadas desde 1º de janeiro, até onde o cliente guardar. A conta é a oficial: parte das vitórias e derrotas que o cliente mostra agora e desconta um resultado de cada vez, então está certa mesmo quando as primeiras partidas não estão mais na lista. Se faltar alguma, o cartão diz quantas. Remake não entra, porque a Riot também não conta.

**De onde sai o PDL.** O LoL só mostra o PDL na hora, e não guarda o das partidas antigas. Por isso a linha começa quando você instala o app e ganha um ponto a cada ranqueada com ele aberto. Para as últimas partidas de antes, até 20, o app pergunta o elo ao servidor do OP.GG. Se ele não disser, elas ficam sem ponto. O app não estima nada, e a anotação que contradiz o resultado da partida fica de fora. Se um ponto junta mais de uma partida, o detalhe mostra quantas.

Quando a temporada vira, a linha quebra e a conta recomeça, porque voltar para o Ferro em janeiro não é queda sua.

**De onde saem as passadas.** Do seu perfil público no OP.GG. Se ele ainda não conhece a sua conta, o app mostra o endereço do seu perfil: abra uma vez e a vista aparece.

O app só mostra o elo e o PDL oficiais. Ele não calcula MMR.

## Durante a partida

Deixe o app aberto e jogue. Além de filmar, ele guarda a cada 2 segundos vida, ouro, nível, farm e quem está vivo, sem ler a memória do jogo. Quando a partida acaba, ele busca a linha do tempo (abates, posições, torres, objetivos), cruza tudo e só então mostra os erros.

## No celular

O Nome Banido abre também no navegador do celular, iPhone ou Android, sem loja e sem instalar nada. Serve para aceitar a partida longe do PC, banir e escolher com o dedo e deixar as anotações da rota do lado do teclado enquanto você joga.

**Ligar.** Em **Ajustes**, em **No celular**, clique em **Ligar** e aponte a câmera do celular para o código. Se preferir digitar, abra no navegador dele o endereço que aparece ao lado e use os seis números. O celular precisa estar na mesma rede do PC, e o Nome Banido, aberto: minimizado também serve. Depois, adicione a página à tela de início, e ela vira um ícone.

| Quando | O que dá para fazer |
|---|---|
| Na fila | entrar, sair, aceitar e recusar. A partida encontrada passa por cima de qualquer tela e apita |
| Na seleção, avermelhada no ban e azulada na escolha | banir, mostrar e confirmar o campeão, trocar os feitiços, corrigir as rotas e mandar outra build. No ARAM, escolher entre as cartas de campeão, pegar do banco e sortear |
| Carregando e em partida | o resumo da rota e as suas anotações, abertas para ler e escrever, do seu rival ou de qualquer um dos cinco. Junto vêm o próximo item, a próxima habilidade e os objetivos |
| Depois | a análise inteira, com nota, chance, erros e clipes. Caderno, Coach, Partidas, Campeões, Simulador e Highlights também abrem nele |

As anotações são as mesmas do **Caderno** do PC. Elas se guardam sozinhas, e o que você escreve em um aparece no outro.

**Quem entra.** Só o celular que você autorizou com o PC na sua frente. O convite vale uma vez, por cinco minutos, e a lista de aparelhos em **Ajustes** tem um **Tirar** ao lado de cada um. Só é atendido quem está na rede de casa, e nada passa por servidor de fora. O celular não muda ajuste nenhum do PC nem vê as suas chaves de IA. A conversa entre os dois não é cifrada, então use na sua rede, e não em Wi-Fi público. Vem desligado.

**Quem clica é você.** Aceitar, banir e escolher só acontecem no seu toque. A Riot não aprova aplicativo que faz isso sozinho, e este não faz.

**Se a página não abrir.** Na primeira vez, o Windows pergunta se o Nome Banido pode usar a rede: responda que sim. Mesmo assim ele costuma barrar o celular quando a sua rede está marcada como pública, então clique em **Liberar no firewall**, ali mesmo em **Ajustes**. É uma vez só, e vale só para quem está na sua rede. Rede de visitantes costuma separar um aparelho do outro, e aí não há o que fazer. Quem usa VPN pode ver mais de um endereço para tentar. Se o roteador trocar o endereço do PC, o ícone do celular para de abrir: é só ler o código de novo.

**O que o navegador não deixa.** Com o celular bloqueado, ou em outro aplicativo, a página para e não apita. Por isso ela segura a tela acesa da fila até o fim da partida, e no iPhone isso pausa a música que estiver tocando nele. Dá para desligar em **Mais**.

## O que ele não vê

- Mira, habilidade errada, combo e posicionamento fino dentro da luta. Nenhuma dessas informações existe nas fontes.
- Posição exata o tempo todo. A de abate é precisa; a dos jogadores vem só uma vez por minuto, e o caminho entre elas é estimado.
- Sentinelas e habilidades uma a uma. O cliente só dá o total de visão, então ele não sabe onde estava a visão de ninguém.
- Compras de item minuto a minuto. O cliente só entrega o inventário final, então não dá para julgar a ordem das compras.
- Rota oficial no histórico. O cliente não informa, então ela é deduzida por Golpear, posição e farm. Troca de rota no começo pode confundir.
- Intenção. "Pego longe do time" quer dizer que nenhum aliado matou nem morreu por perto em 12 segundos. Se você estava de isca, a regra não sabe.
- Acampamentos da selva, ultimate dos aliados e vantagem nível a nível. O jogo não entrega esses dados para apps assim, e os dois primeiros ele mesmo já mostra na tela.
- Confronto por elo. O OP.GG separa por elo a força dos campeões e a build mais popular, e o filtro usa as duas coisas, mas os confrontos vêm só de Esmeralda para cima.
- As runas completas dos monos. O OP.GG só abre a principal e a segunda árvore, então o resto da página é o mais usado com essa combinação, e a tela avisa.

## Como a recomendação por estilo é feita

| Parte | De onde vem |
|---|---|
| Seu estilo | nove traços seus, comparados com quem joga na mesma rota nas suas partidas, contra o estilo do campeão. O estilo do campeão parte da classe dele e se ajusta com quem jogou com ele contra você ou ao seu lado |
| Força | taxa de vitória no OP.GG, de Esmeralda para cima ou no elo que você filtrou. Com rival escolhido, usa o confronto direto |
| Sua experiência | a maestria e o seu próprio resultado com o campeão. A curva de maestria vem de [um estudo de 1 milhão de partidas](https://www.itero.gg/articles/mastery-a-statistical-summary), e as suas partidas só pesam de verdade depois de umas dezenas |

Pesos por prioridade: `MODES`, em `fita/stats.py`. No draft valem os seus, ajustados no Simulador. Ponto de partida de cada classe: `CLASS_STYLE`, em `fita/stats.py`. Regras de erro e limites: `fita/review.py` e `fita/reader.py`.

## IA (opcional)

A sob medida, os picks e a análise das partidas já pensam sozinhos, sem chave. Com uma chave sua em Ajustes, entra também um modelo de linguagem, e ele trabalha sem você pedir:

- **opina sobre o campeão** na seleção: até três opções tiradas da lista de picks, quem ela evitaria e como o time ganha. Espera três confirmados, ou um só na sua vez, e fala até quatro vezes por seleção, com a última guardada para a hora de você escolher. O botão **Pedir a opinião da IA** também está em **Melhores picks**, para uma mesa montada na mão;
- monta a build **Da IA** quando você confirma o campeão e refaz quando o time deles fecha ou o rival muda, até três vezes por partida;
- escreve um **plano de jogo** para a rota, o meio da partida e as lutas, com o inimigo mais perigoso para você e itens de reserva;
- comenta a partida assim que ela entra no histórico, no nível de detalhe que você escolheu;
- escreve o **Me xinga** e o **Me elogia**, quando você pede;
- **responde perguntas**: sobre uma partida, na aba **Pergunte ao coach**, ou sobre as últimas vinte, na tela **Coach**.

Para isso ela recebe o dossiê inteiro: placar, objetivos com a posição de cada um do seu time, lutas, leitura rota por rota, os seus erros e os números. E tem uma cartilha de macro para cada posição, com a ordem de separar o que é fato do que é hipótese.

Para a build, ele recebe os dois times, o que as pessoas mudam contra o seu rival, a leitura de cada inimigo, as suas partidas com o campeão, o texto dos itens e das runas e a conta da sob medida, e pode discordar dela. A escolha sai de uma lista fechada de runas e itens usados de verdade, e o app confere a resposta antes de mostrar.

- **Gemini:** a chave sai em [aistudio.google.com/apikey](https://aistudio.google.com/apikey) e tem cota gratuita. No plano gratuito, o Google pode usar o que recebe para melhorar os produtos dele. O modelo mais novo vive lotado: quando ele recusa, ou não responde a tempo, o app passa sozinho para os outros do Gemini, e a tela diz qual respondeu.
- **Claude:** chave da API, cobrada por uso, à parte da assinatura do app. Com as duas chaves, quem responde é o Claude. Como ele é pago, só entra sozinho se você marcar essa opção em Ajustes.

Daqui saem só campeões, itens e números. **Copiar o dossiê** serve para colar a partida em qualquer conversa, sem chave.

## Opções

No executável, as mesmas opções valem para `NomeBanido.exe`.

```
python app.py                abre a janela, com as mensagens no terminal
python app.py --demo         dados inventados
python app.py --browser      abre no navegador em vez da janela
python app.py --port 9000    outra porta
python app.py --quit         fecha a cópia que estiver aberta
python -m unittest discover tests
```

## Rodar pelo código

Precisa de [Python](https://www.python.org/downloads/) 3.9 ou mais novo e de mais nada: o app não usa biblioteca de fora. Para filmar, precisa também do FFmpeg 8 ou mais novo no PATH. No Windows, `iniciar.bat` abre o app e `iniciar-demo.bat` abre com dados inventados. 

**Publicar uma versão.** Mude o número em `fita/__init__.py`, escreva o que mudou em `NOVIDADES.md` e suba na `main`. O GitHub testa, monta e publica sozinho (`.github/workflows/publicar.yml`), e o app de todo mundo avisa em até dez minutos. Se um teste falhar, nada é publicado. Para montar no seu PC, no Linux: `bash windows/montar.sh`.

## Estrutura

```
NomeBanido.pyw      abre sem janela preta (é o que o executável e o atalho usam)
windows/            executável, instalador e versão portátil
Fita.pyw            nome antigo, só para o atalho velho continuar funcionando
app.py              servidor local e rotas
fita/window.py      janela própria e atalho
fita/together.py    abrir junto com o LoL
fita/client.py      cliente do LoL: perfil, histórico, linha do tempo
fita/opgg.py        meta, builds, confrontos e elo dos pro players
fita/static.py      campeões, itens, runas e habilidades (Data Dragon)
fita/extract.py     partida bruta -> números por jogador
fita/stats.py       estilo e recomendação
fita/seats.py       quem joga em cada rota, e as trocas feitas na mão
fita/foes.py        leitura de cada inimigo: vida, resistências, tipo de dano
fita/tailor.py      build sob medida contra o time deles
fita/picks.py       melhores picks contra cada inimigo e para o seu time
fita/builds.py      opções de build com taxa de vitória
fita/pros.py        builds dos pro players e dos monos
fita/ai.py          build, plano e texto feitos por IA, com chave sua
fita/review.py      análise pós-jogo: os seus erros e os números
fita/reader.py      leitura do mapa: as cinco posições, objetivos, lutas e parecer
fita/ledger.py      quanto cada erro custou, em ouro
fita/diary.py       sequência de derrotas, caderno de confrontos e conferência da previsão
fita/tracks.py      onde cada um dos dez estava, e o quanto dá para confiar
fita/highlights.py  acha e pontua as melhores jogadas
fita/moments.py     o mesmo nos modos que o coach não analisa, pelo que o jogo conta ao vivo
fita/stage.py       recorta o trecho que o mapa anima
fita/film.py        filma a partida e corta os clipes
fita/sound.py       grava o som do jogo, em um processo à parte
fita/update.py      procura, confere e prepara a versão nova
fita/clips.py       lista os vídeos e grava a partir do replay
fita/ladder.py      trajetória do elo
fita/board.py       todas as partidas, de qualquer modo, e o placar de cada uma
fita/lab.py         chance da partida, bans, plano, conjunto, tier list e itens de resposta
fita/kits.py        o que cada campeão traz: cura, escudo, entrada, combo, controle, tipo de dano
fita/macro.py       coach: medidas por fase, prioridade de treino e metas
fita/sevens.py      coach fase a fase: a partida de sete em sete minutos, comparada com o seu elo
fita/matchup.py     resumo da rota: postura, força por nível e o que respeitar
fita/radar.py       onde fica o minimapa na tela, para o pisca
fita/rest.py        pausa entre partidas e a conta de quem está 1/todos
fita/teams.py       os dois times lado a lado: tipo de dano e sinergias
fita/draft.py       seleção de campeões, ban, feitiços e envio da build
fita/lobby.py       a fila: saguão, procura e partida encontrada
fita/phone.py       o celular: a porta separada, quem entra e o que ele pode pedir
fita/aram.py        builds de ARAM
fita/cards.py       cartas do ARAM: Desordem e da Arena: a tabela, os nomes e o que foi lido na tela
fita/grades.py      a conta do tier das cartas, campeão por campeão
fita/modes.py       os modos de jogo: o que existe em cada um
fita/fight.py       modos sem rota: o resumo da luta e a sob medida contra os cinco
fita/drill.py       Modo de Treino: os combos, do nome em inglês para as teclas
fita/arena.py       a Arena: tier das cartas e dos itens de lá e a build. As etiquetas estão em arena.json
fita/seal.py        monta o selo de tier que vai em cima da carta
fita/eye.py         lê o título das cartas e dos itens na tela, em um processo à parte
fita/game.py        prepara plano e build quando a partida abre
fita/scout.py       Raio-X dos jogadores
fita/hud.py         números dos painéis
fita/panels.py      o que cada painel recebe
fita/overlay.py     janelas por cima do jogo
fita/pix.py         ícones dos painéis
fita/live.py        leitura da partida ao vivo
fita/coach.py       dossiê da partida e instruções da IA
fita/odds.py        chance de vitória minuto a minuto, depois da partida
fita/tens.py        a nota dos dez e o melhor em campo
fita/graves.py      o mapa de onde você morre
fita/roast.py       Me xinga e Me elogia
fita/year.py        o Início: calendário, melhor horário e com quem você ganha
fita/service.py     sincronização e agendamento
fita/config.py      ajustes e onde ficam os dados
fita/db.py          banco local (SQLite)
fita/demo.py        gerador de dados inventados
web/                interface (a do celular em celular.html, celular.js e celular.css, logo em logo.svg, escolha do campeão em lock.js, busca de builds em seek.js, minimapa e clipes em stage.js, gráfico do elo em elo.js, coach fase a fase em phases.js, comparação dos times em teams.js, opinião da IA e o que muda contra o rival em advice.js, resumo da rota em brief.js, cartas do ARAM e da Arena em cards.js, a tela da Arena em arena.js, o que muda em cada modo em modes.js, desenho dos tiers em tier.js, lista de partidas e placar em board.js, caderno e avisos em diary.js)
arte/               quem desenha os selos de tier. O app não usa: o resultado já vai pronto
```

## O que vai junto

O executável leva o [Python](https://www.python.org/) e o [FFmpeg](https://ffmpeg.org/), que filma a partida e corta os clipes. O FFmpeg é a compilação "essentials" do [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), sem mudança nenhuma, sob a licença GPL versão 3. As licenças dos dois ficam na pasta `runtime`. As letras são Marcellus e Source Sans 3, sob a SIL Open Font License.

Nome Banido isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.

Em português: o Nome Banido não é endossado pela Riot Games, nem pelo OP.GG ou pela Leaguepedia, e não reflete as opiniões deles. É um projeto de uso pessoal: antes de abrir para outras pessoas, precisa de registro e aprovação no portal da Riot.
