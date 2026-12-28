# Estado do projeto — Gerador de Escala 5x2

Leia este arquivo antes de alterar o código. Ele descreve o que o sistema faz hoje, onde cada regra mora e o que ainda não existe. Ao terminar uma mudança, atualize este arquivo no mesmo trabalho.

Atualizado em 28/12/2026.

## Onde cada versão fica

A branch `main` é a versão de teste do solver. Ela não recebe esta migração. Continua no Streamlit local e no SQLite, para testar o solver.

Esta branch `vps` é a versão da VPS e do MySQL. O que for feito daqui para a frente nesta versão fica nela.

## O que é

Gerador de escala das filiais da DrogaClara, jornada 5x2. A pessoa trabalha 5 dias e folga 2. O intervalo de 1 hora fica dentro do turno e o solver não posiciona o intervalo: a janela inteira é o turno.

A presença do turno depende do cargo. Balconista, fiscal, líder, operador, faxineira e repositor têm 42 horas de trabalho na semana. Farmacêutico tem 40. O intervalo não entra nessas horas e só existe nos 5 dias trabalhados, então a presença somada de cinco turnos longos é 47 horas (42 + 5) ou 45 horas (40 + 5). Não é 49 nem 47 no farmacêutico: isso somaria intervalo também nos dois dias de folga. Cada turno longo de 42 horas é 9h24 (8h24 de trabalho + 1 h). O de 40 horas é 9h. Se a loja abre menos que essa presença, o turno vai da abertura ao fechamento e a semana fica abaixo das 47 h ou 45 h.

A entrada é um cartão no centro da tela e pede email e senha. O email só entra todo em minúsculas, sem espaço, como está gravado. Na faixa do usuário, à direita do nome, ficam Trocar senha e Sair. Sair limpa a escala da sessão e a edição do Histórico. Trocar senha abre um cartão com a senha atual, a nova e a confirmação. Vale para quem está logado, inclusive quem não é ADMIN. A senha atual precisa conferir. A nova tem pelo menos 6 caracteres, não pode repetir a atual e passa a valer no próximo acesso. Isso não altera email, tipo, status nem filiais. Três senhas erradas seguidas bloqueiam o usuário: o status passa a INATIVO. Email inexistente e senha errada nas duas primeiras falhas mostram a mesma frase. Usuário inativo não entra. O ADMIN reativa na aba Usuários, colocando o status em ATIVO, e pode definir uma senha nova. Reativar zera as tentativas. Depois do login, a navegação tem Escala mensal, Referência de vendas e Histórico. A aba Usuários só aparece para ADMIN. Cada pessoa cria e salva escala só nas filiais do próprio `filial_acesso`. O histórico também só lista essas filiais. A semanal continua no código (`app_pages/semanal.py`) e não entra na navegação. Não apague a semanal ao mexer na mensal. A semanal segue só o balconista, já com a presença de 9h24.

O solver ainda usa `Balconista_1` … por dentro, em qualquer cargo. Na tela, a lista começa em Balconista 1, Fiscal 1, Gerente 1, Farmacêutico 1, Líder 1, Subgerente 1, Operador 1, Faxineira 1 ou Repositor 1, e a pessoa troca pelo nome. Nome vazio volta ao padrão. Não há matrícula nem ETL. Feriado existe e está em `feriados.py`.

## Como rodar

- Poetry, Python `>= 3.13`. Não instale pacote novo sem pedir.
- Venv que já tem Streamlit e OR-Tools: `C:\Users\Higor Rodrigues\AppData\Local\pypoetry\Cache\virtualenvs\escala-9qGyQUL_-py3.13`. Não crie outra venv. `poetry run` no sandbox cria um ambiente vazio. Nessa venv também estão PyMySQL 1.2, SQLAlchemy 2.1, sshtunnel 0.4 e Paramiko 4.
- App: a partir de `escala/`,

```text
python -m streamlit run escala/teste.streamlit.py
```

- URL local usada nos testes: http://127.0.0.1:8765
- O processo do Streamlit guarda `modelo.py` importado. Depois de mudar o solver, mate o processo da porta e suba de novo. Só salvar o arquivo não basta.
- Skill de Streamlit, sob demanda: `escala/escala/.agents/skills/developing-with-streamlit`.

Na VPS Ubuntu, a pasta copiada é `escala/`. O PM2 lê `escala/ecosystem.config.js` e sobe dois Streamlit, `escala-8510` e `escala-8511`, os dois só em `127.0.0.1`. O Python é o do Poetry, em `escala/.venv`. Esse config não roda na máquina de teste.

Dentro de `escala/` na VPS, uma vez:

```text
poetry env use python3.13
poetry config virtualenvs.in-project true --local
poetry install
pm2 start ecosystem.config.js
pm2 save
```

O `--local` grava `poetry.toml` só nessa cópia. O `.env` fica nessa pasta. Na VPS, `SERVIDOR_VPS=127.0.0.1`, porque o MySQL está na mesma máquina e o app liga direto na porta 3306. Se o `poetry install` parar no `pyodbc`, instale `unixodbc-dev` e rode de novo. O `pyodbc` só serve ao `BASE_HORA.py`.

O arquivo `escala/deploy/escala.nginx.conf` é o modelo do repositório, com `server_name TROCAR_PELO_DOMINIO` e o cookie `escala_instancia`. Na VPS, o site publicado é `escaladc.duckdns.org`, em `/etc/nginx/sites-enabled/escala_dc`: HTTPS na 443 com certificado Let’s Encrypt, HTTP redireciona para HTTPS, e o upstream `escala_cluster` reparte 8510 e 8511 com `ip_hash`.

## Mapa dos arquivos

O app está em `escala/escala/`. O PM2 e o Nginx ficam na pasta `escala/`.

| Arquivo | Função |
|---|---|
| `teste.streamlit.py` | Entrada. Login e, depois, `st.navigation`: Escala mensal, Referência de vendas, Histórico e, para ADMIN, Usuários. Na faixa do usuário, Trocar senha e Sair. |
| `acesso.py` | Usuário da sessão e as filiais que ele pode usar. Sem banco. |
| `app_pages/semanal.py` | Tela da semana. Fora da navegação. |
| `app_pages/mensal.py` | Tela do mês. Gera a grade e grava no banco. |
| `app_pages/historico.py` | Lista as escalas gravadas, com filtro, reabre a grade e deixa editar a escala salva. |
| `app_pages/usuarios.py` | Cria e edita usuários. Sem a sidebar da loja. |
| `app_pages/referencia.py` | Curva de vendas: um gráfico de dias úteis e outro de fim de semana. |
| `banco.py` | MySQL da escala gravada, banco `escala` na VPS. Sem Streamlit. Na máquina local abre túnel SSH. Na própria VPS, se a porta 3306 responde, liga direto. |
| `grade.py` | Tabela HTML do mês, na geração e no histórico. Todo turno na cor do T1. DSR em verde, FER no laranja `#D0261E` e FB no amarelo `#FFF0DB`. A última linha, Trabalhando, conta quem não está em uma dessas ausências no dia, inclusive lacuna. |
| `planilha.py` | Excel da escala: capa e grade colorida, pronta para imprimir em paisagem. Sem Streamlit. |
| `datalake.py` | Lê o `DATALAKE_PROVISORIO` e calcula dia de pico, hora de pico e turno de pico. Sem Streamlit. |
| `painel.py` | Sidebar compartilhada: logo da Droga Clara no topo, filial, mínimos, pico, feriados do mês, legendas. No mês também pede ano e mês. |
| `feriados.py` | Feriados nacionais e de Belo Horizonte. Sem Streamlit. |
| `modelo.py` | Tabelas de horário, cálculo dos turnos e os dois solvers CP-SAT. Sem Streamlit. |
| `escala/ecosystem.config.js` | PM2 da VPS: `escala-8510` e `escala-8511`, em `127.0.0.1`. Não roda na máquina de teste. |
| `escala/deploy/escala.nginx.conf` | Nginx que reparte as pessoas entre as duas portas pelo cookie `escala_instancia`. |

Dependências locais em `escala/pyproject.toml`: Streamlit 1.67, pandas 3, numpy 2, OR-Tools 9 (`ortools.sat.python.cp_model`), openpyxl, pyodbc, dotenv, PyMySQL, SQLAlchemy, sshtunnel, Paramiko e bcrypt. O `pyodbc` só serve ao `BASE_HORA.py`. O `dotenv` lê o `.env` do datalake e o da escala. O `bcrypt` grava a senha do usuário. O deploy na nuvem usa `escala/escala/requirements.txt`, com as bibliotecas do MySQL e sem `pyodbc`.

Tema em `escala/.streamlit/config.toml` e uma cópia em `.streamlit/config.toml` na raiz, para o Streamlit Cloud achar o arquivo. Paleta da Droga Clara, visual claro: azul `#173989`, fundo `#F4F7FC`, vermelho `#D0261E`. Na grade colorida, todo turno usa o azul claro do T1, `#E6F4FB`. DSR usa o verde `#1F9D55`. FER usa o laranja `#D0261E`. FB usa o amarelo `#FFF0DB` do 5º dia útil, com texto `#5C3000`. A barra de cima e a barra Gerar/Salvar/Exportar são azul com botão claro. Claro e escuro do sistema usam a mesma paleta, para a tela não voltar ao tema escuro.

A logo `assets/logo_completo.png` fica no topo da sidebar e na linha do corpo, ao lado de “DrogaClara · Escala da loja · jornada 5x2”. O título da aba é “Escala 5x2 · DrogaClara”.

## Repositório

GitHub: https://github.com/RmtRafix/PONTO_MENSAL_OTIMO. Esta versão é a branch `vps`. A `main` continua o teste do solver, no Streamlit local e no SQLite. O `.env` não entra no git: tem senha do SQL Server, do MySQL e do túnel SSH.

O `origin` está em HTTPS. O deploy no Streamlit Community Cloud não foi feito. Na VPS, o app sobe pelo PM2 de `escala/ecosystem.config.js`, nas portas 8510 e 8511, e o Nginx reparte as pessoas. A escala gravada desta versão vai para o MySQL da VPS. Os parquets do datalake continuam no repositório.

## Classificação da filial

Código de 3 letras. A primeira vale de segunda a sexta, a segunda é sábado, a terceira é domingo. Cada letra aponta para abertura e fechamento nas tabelas `TABELA_SEG_SEX`, `TABELA_SABADO` e `TABELA_DOMINGO` em `modelo.py`. Domingo `A` é loja fechada (`None`).

Exemplo real, loja 12, `ADJ`:

- A: segunda a sexta, 05:50–21:10
- D: sábado, 06:50–19:10
- J: domingo, 07:50–16:10

Além das letras que já existiam, segunda a sexta tem `K` 05:20–21:10 e `L` 06:50–20:40. Sábado tem `I` 05:20–19:10 e `J` 06:50–18:40. Domingo `I` é 06:50–21:10, e também existem `M` 07:50–19:10, `N` 06:50–16:10 e `O` 06:50–14:10.

O mapa de filial fica em `painel.py` (`ID_LOJA_CLASS`). A filial 9 está no mapa, com `IGL`. Faltam os ids 10 e 20. A classificação ainda é manual.

## Turnos

`calcular_horarios_turnos` monta as janelas do expediente. A referência de vendas e o pico usam a presença do balconista, 9h24. O primeiro turno começa na abertura e tem a presença do cargo. Cada turno seguinte começa 1 hora depois. A sequência para no primeiro desses horários em que o turno alcança o fechamento: esse último termina no fechamento. Se essa hora cheia passaria do expediente, o último turno fica mais curto que a presença. Se a loja abre menos que a presença, só existe o T1, da abertura ao fechamento. Ninguém começa antes de abrir nem fica depois de fechar.

Na loja 12, `ADJ`, com a presença de 9h24, segunda a sexta (05:50–21:10) tem 7 turnos: T1 05:50–15:14, T2 06:50–16:14, T3 07:50–17:14, T4 08:50–18:14, T5 09:50–19:14, T6 10:50–20:14 e T7 11:50–21:10. Sábado tem 4: T1 06:50–16:14, T2 07:50–17:14, T3 08:50–18:14 e T4 09:50–19:10. Domingo 07:50–16:10 cabe em um turno só, da abertura ao fechamento. O farmacêutico, com presença de 9h, tem 8 turnos na segunda a sexta; o T1 vai de 05:50 às 14:50 e o último, T8, vai de 12:50 às 21:10.

De segunda a sexta o horário é o mesmo. Sábado e domingo mudam. A abertura é o número de pessoas no T1. O fechamento é o número no último turno do dia. Os do meio não têm piso. No dia que só tem T1, vale a abertura. O simultâneo é o número de pessoas ao mesmo tempo no meio do expediente, de segunda a sábado. Domingo tem o próprio simultâneo, sem passar do de segunda a sábado. A grade cobre esse número. Se a equipe não chega nele sem quebrar a 5x2, entram linhas Lacuna até fechar. A preferência de início empurra quem sobra para os turnos da manhã e segura o fechamento no número pedido.

## Dia e turno de pico

Vêm do `DATALAKE_PROVISORIO` e ficam travados na sidebar. A filial, o ano e o mês continuam editáveis. Os números de cada cargo ficam na aba da escala mensal. O pico entra na geração dos balconistas.

`escala/BASE_HORA.py` lê o SQL Server e regrava os três parquets em `escala/escala/DATALAKE_PROVISORIO`. A consulta vai de três meses antes do dia 1 do mês atual até o início do mês seguinte. A gravação troca o arquivo inteiro, para a tela não ler um parquet pela metade. Pode rodar todo dia, de qualquer pasta.

- `base_geral.parquet` — venda por filial, hora e dia da semana.
- `base_grafico_hora.parquet` — dias úteis, percentil 80 de vendas e moda de colaboradores por hora.
- `base_grafico_hora_fim_de_semana.parquet` — o mesmo, sábado e domingo juntos.

A tela guarda essa leitura em cache. A chave é o instante e o tamanho de cada parquet. Quando o `BASE_HORA.py` troca os arquivos, o próximo acesso daquele processo lê a venda nova. Atualizar a venda não pede `pm2 restart`. Mudança em `modelo.py` continua pedindo, porque o processo guarda o solver importado.

Dia de pico: maior média de vendas por dia da semana, só entre os dias em que a filial abre. O 5º dia útil de cada mês fica de fora dessa média, porque o pagamento puxa o pico para a data em que ele cai. Turno de pico: turno cujo meio fica mais perto da hora de maior venda na curva desse período (dias úteis ou fim de semana), no horário do dia de pico. Dia curto continua só com T1. A referência pinta o dia de pico em vermelho e, no gráfico do período, a faixa do turno e a hora.

Filial, ano, mês, o cargo aberto e os números de cada cargo usam `persist_state="session"`. Trocar de aba da navegação não devolve esses filtros ao padrão. Trocar o cargo da escala mostra a grade daquele cargo.

## Escala gravada

O botão Salvar escala, na tela do mês, grava a grade que está na tela no MySQL da VPS, banco `escala`, tabela `escalas`. As credenciais saem do `.env`: `DB_USER`, `DB_PASSWORD`, `SERVIDOR_VPS` e `BASE_DADOS_VPS`. O túnel usa `SSH_HOST`, `SSH_USER` e `SSH_PASSWORD`. Se `SERVIDOR_VPS` porta 3306 responde, a conexão é direta. Se não responde, `banco.py` abre o túnel e entra no MySQL por `127.0.0.1` na VPS. O processo guarda o túnel e o engine até reiniciar.

O login do app entra como `rafa@127.0.0.1` pelo túnel. No servidor, o `root` do MySQL continua `auth_socket` só em `localhost` e o app não usa essa conta.

O banco `escala` tem duas tabelas. `escalas` segue o SQLite do teste: código, data, filial, classificação, competência, cargo, equipe, mínimos, pico e `grade_json`. A linha do teste já está nela, loja 1, novembro de 2026, balconista, código `22112026-41816785`. `usuarios` guarda quem acessa o sistema: `email` único, `nome_usuario`, `filial_acesso`, `senha_hash`, `tipo`, `status` e `tentativas_falhas`, com `id` automático. `filial_acesso` é uma lista JSON, com uma filial ou várias: `[12]` ou `[12, 34]`. Lista vazia e número solto não entram. O tipo só aceita GERENTE, SUPERVISOR e ADMIN. O status só aceita ATIVO e INATIVO. A senha nova vira hash bcrypt; na edição, senha em branco mantém a atual. Quem está logado troca a própria senha na faixa do usuário: a atual precisa conferir, a nova tem pelo menos 6 caracteres e não pode ser igual à atual. O ADMIN continua podendo definir a senha de outra pessoa na aba Usuários, sem informar a senha atual. A aba Usuários cria e edita esses campos, mostra as tentativas falhas e só abre para ADMIN. O ADMIN reativa quem foi bloqueado e troca a senha dessa pessoa. Quando o cadastro novo entra, a tela mostra a confirmação e o formulário volta vazio, em Novo usuário. Na edição, a confirmação aparece e os dados do usuário continuam na tela. O login compara a senha com o hash. Quem não é ADMIN não vê essa aba. A filial da sidebar, a geração, o salvamento e o histórico ficam nas filiais do usuário logado. Cada filial do mapa, da 1 à 44, tem um gerente ativo com email `lojaNN@drogaclara.com`, nome `Loja_NN` e acesso só à própria filial. A filial 9 está no mapa, com `IGL`, e tem gerente ativo com email `loja09@drogaclara.com`, nome `Loja_09` e acesso só à própria filial. Os usuários ADMIN também têm a 9 em `filial_acesso`. As filiais 10 e 20 continuam fora do mapa e não têm essa conta. A lista da tela só mostra a filial que está no mapa e no `filial_acesso` de quem está logado. A sessão lê essa lista no login: incluir uma filial no cadastro só aparece depois que a pessoa sai e entra de novo.

O SQLite `escala/escala/dados/escalas.sqlite` não recebe gravação nova. Se a tabela MySQL estiver vazia na primeira conexão do app, as linhas desse arquivo são copiadas. Como a de teste já foi copiada, essa cópia não repete.

Cada gravação tem um código `ddmmaaaa-` mais 8 dígitos. A data é a da gravação. A tabela `escalas` guarda a filial, a classificação, a competência, o cargo, a equipe, os mínimos, o pico e os disponíveis no domingo em colunas, porque são os filtros do histórico. Escala antiga, sem cargo, conta como balconista. A grade vai numa coluna `grade_json` do tipo `JSON`: uma lista de dicionários, uma linha por pessoa. Não é uma tabela de células, porque a escala é sempre lida inteira. Em Liderança e Farma, cada linha também grava `Funcao` (Gerente, Farmacêutico, Líder ou Subgerente). Lacuna fica com função vazia. Escala antiga, sem essa chave, continua abrindo.

Há uma escala vigente por filial, cargo e mês. Salvar de novo a mesma loja, o mesmo cargo e o mesmo mês apaga a anterior e fica com a nova, com código novo. Cargo diferente na mesma loja e no mesmo mês convive. Balconista também substitui gravação antiga que ainda não tinha a coluna de cargo.

O Histórico filtra por código, filial, ano, mês, cargo e data de gravação, e reabre a mesma grade. Escala antiga com `F` aparece como `DSR` na leitura e na edição. O botão Editar escala abre essa grade no editor colorido. Dá para salvar, exportar e excluir linha. O Histórico não tem Validar. Salvar grava a grade da tela, sem conferir as regras. O gênero não fica gravado: na edição, a tabela marca Masculino ou Feminino, e o padrão é Masculino. A função de Liderança e Farma, quando foi gravada, volta com a escala. Salvar substitui só a escala vigente daquela filial, cargo e mês, com código novo. As outras gravações do histórico continuam. Na geração, a coluna começa como Balconista 1, Fiscal 1, Gerente 1, Farmacêutico 1, Líder 1, Subgerente 1, Operador 1, Faxineira 1 ou Repositor 1 e aceita o nome da pessoa. Gerar, Salvar e Exportar ficam na mesma barra, na aba do cargo. O Excel tem a capa com a filial, o cargo e a competência, e a aba da grade com as cores da grade colorida: turno azul, DSR verde, FER laranja, FB amarelo, e o cabeçalho no tom do sábado, do domingo, do feriado ou do 5º útil. A aba cabe numa folha paisagem, para imprimir e colar na loja. O histórico exporta a mesma planilha.

## Regras da escala semanal

Função `gerar_escala_filial`. Uma semana genérica, sem data.

Duras:

- Cada pessoa soma exatamente 5 turnos.
- No máximo 1 turno por dia.
- Loja fechada: ninguém trabalha. A folga gravada é `DSR`.
- Dia longo: T1 tem pelo menos a abertura e o último turno tem pelo menos o fechamento. Os do meio não têm piso.
- Dia curto: só T1 tem a abertura.
- Domingo aberto tem abertura e fechamento próprios. Nenhum dos dois passa do número de segunda a sábado.
- O dia de pico tem pelo menos o dobro da abertura daquele dia e não fica com menos gente que nenhum outro dia. Folga no pico é permitida. Não é obrigatório escalar todo mundo.

Objetivo, em `Minimize`:

- Cabeça do dia de pico, peso 1000. Empurra o pico para o menor tamanho que ainda seja o dia mais cheio.
- Empate com outro dia, peso 10. Prefere o pico estritamente mais cheio.
- Pessoas no turno de pico, peso −1. Desempate fraco. Nos outros dias o primeiro e o último turno bastam para a cobertura.

A semanal não tem descanso de 11 horas, não reveza fim de semana e não fixa o turno de segunda a sexta.

## Regras da escala mensal

Função `gerar_escala_mensal`. Recebe ano e mês. A semana da 5x2 vai de segunda a domingo. Nela a pessoa faz exatamente 5 turnos, então exatamente 2 folgas. Dia de loja fechada conta como folga. A semana que começa no mês anterior entra quando a escala salva cobre esses dias. A semana que termina no mês seguinte fica para ele completar: até lá, os dias deste mês cabem no que ainda falta para fechar os 5. A janela de qualquer 7 dias corridos não entra mais: as duas folgas são as da semana de segunda a domingo. A folga extra de feriado não cria uma terceira folga na semana.

À parte dessa conta, nenhum cargo trabalha mais de cinco dias seguidos. A folga entra no máximo no sexto dia.

O que a semanal já faz, vale em cada semana do mês: 5x2, abertura, fechamento, dia de pico, piso de domingo, turno único no dia curto. Abertura e fechamento são pisos duros nos cargos que têm esses números: a grade não fica abaixo. No dia de um turno só, só a abertura entra, porque abertura e fechamento são o mesmo turno. Liderança e Farma não tem abertura nem fechamento.

Só no mês:

1. Descanso de 11 horas, duro. Entre o fim de um turno e o início do próximo dia têm de sobrar 11 horas. Quem sai às 22:00 não entra às 06:00. Na letra A, quem fecha às 21:10 não entra no T1 das 05:50 no dia seguinte. Os pares saem de `pares_sem_descanso`.
2. No máximo duas folgas seguidas, duro. Vale cada balconista no mês inteiro, inclusive na virada da semana. Três folgas em dias corridos é proibido. Semana cortada entra nessa conta.
3. Domingo, duro, e não desliga. Homem: no máximo dois domingos seguidos. Se trabalha dois, o seguinte é folga. Mulher: não trabalha dois domingos seguidos. Não é obrigada a trabalhar no domingo e pode folgar vários seguidos. Se o turno dela não existe no domingo, essa regra não entra. O gênero vem da tabela da equipe. Sem marcação, conta como homem. Lacuna segue o homem, porque não está na tabela. Vale para todo cargo, com a loja aberta no domingo, inclusive na virada do mês para quem tem o mesmo nome. Na geração, domingo de loja fechada fica em `DSR` e não conta como trabalho. Na edição, `T1` a `T9` nesse dia conta como trabalho.
4. Duas folgas seguidas, preferência. O solver reduz a quantidade desses pares ao mínimo que as regras duras permitem. Não zera se a cobertura impedir. Sábado com domingo entra nessa conta.
5. Fim de semana, preferência. Evita a mesma pessoa de folga em dois fins de semana seguidos e tenta revezar. Não trava a escala. Loja fechada no domingo: domingo é folga de todo mundo e a troca fica no sábado. Loja aberta: folga de fim de semana significa sábado e domingo sem trabalho.
6. 5º dia útil do mês, preferência. Conta só segunda a sexta e pula feriado. O solver reduz a folga nesse dia ao mínimo que as regras duras permitem. Pode zerar se couber. Não é restrição dura.
7. Mesmo turno de segunda a sexta, preferência, quando o travamento está em semanal. Dentro de cada semana, a pessoa repete o mesmo turno nos dias úteis em que trabalha. Folga no meio não conta como troca. Sábado e domingo ficam de fora. Se a cobertura, as 11 horas ou a fila da manhã impedirem, a troca continua possível. A tela não entra nesse modo: a tabela da equipe escolhe o turno de cada pessoa.
8. Turno travado no mês, duro, quando o travamento está em mensal. A pessoa usa um turno só em todos os dias que trabalha, inclusive sábado e domingo. O solver escolhe qual turno. Dia curto só tem T1: quem ficou em outro turno folga nesse dia. A preferência semanal não entra nesse modo, porque o mês já segura o turno. Em todo cargo a tabela da equipe substitui essa escolha do solver: cada pessoa marca um turno, Variável, Variável abertura ou Variável fechamento. Turno marcado é duro e vale o mês inteiro; no dia em que esse turno não existe, a pessoa folga. Variável pode mudar de turno para fechar a cobertura. Variável abertura só muda entre os três primeiros turnos daquele dia. Variável fechamento só muda entre os dois últimos. No dia de um turno só, as duas faixas cabem nesse turno. Lacuna continua com um turno só, escolhido pelo solver, porque não está na tabela.
9. Feriado, duro na abertura e no fechamento. A base está em `feriados.py`: nacionais e, em Belo Horizonte, Corpus Christi, 15 de agosto e 8 de dezembro. Carnaval, cinzas e vésperas não entram. O feriado fica aberto no horário do dia da semana e usa a abertura e o fechamento de domingo; se a loja não abre domingo, usa os de segunda a sábado. A semana não ganha uma terceira folga. O dia de pico que cai no feriado não puxa gente além dessa cobertura. A flag começa desmarcada.

Pesos do `Minimize` mensal, para não inverter a prioridade sem querer:

| Termo | Peso |
|---|---|
| Pessoas no dia de pico | +1000 |
| Empate do pico com outro dia | +10 |
| Pessoas no turno de pico | −1 |
| Cada par de duas folgas seguidas | +500 |
| Dois fins de semana seguidos de folga | +100 |
| Cada folga de fim de semana | −30 |
| Teto de folgas de fim de semana por pessoa | +5 |
| Pessoas no 5º dia útil | −1500 |
| Cada turno diferente usado de segunda a sexta | +20, só no travamento semanal |
| Cada passo de turno depois do T1 | +1, na preferência de início |
| Maior fila num turno da manhã, por dia | +25, na preferência de início |
| Cada pessoa no turno que fecha a loja | +40, na preferência de início |
| Cada pessoa no meio do dia, até o simultâneo pedido | −80 |

O peso do turno repetido na semana ficou em 20 para a fila da manhã conseguir se espalhar. Com 400, a pessoa ficava no T1 e os turnos novos não entravam.

O solver mensal tem limite de 30 segundos. Se estourar, a tela pede para gerar de novo.

Se a equipe não fecha as regras duras ou o simultâneo pedido, a geração não mostra erro. Isso vale para todos os cargos. A grade da equipe sai inteira e ganha linhas Lacuna: pessoas que faltam, cada uma sob as mesmas regras duras. O solver usa o menor número dessas linhas que ainda fecha abertura, fechamento e o meio do expediente. A primeira conta pode ficar curta quando o turno de cada pessoa está marcado. Se essa tentativa não fecha, a geração abre o teto de 16 lacunas e fica com o menor número que ainda resolve. O teto de disponíveis no domingo não conta a lacuna, porque ela está fora da equipe. A tela avisa quantas entraram, e a grade colorida marca o nome em rosa. Se nem com as 16 o mês fecha, o erro continua. Em geral é a continuidade do mês anterior.

A geração continua a escala salva do mês anterior da mesma filial e do mesmo cargo. O vínculo é o nome, até existir o cadastro de colaborador. Nome igual, ignorando maiúscula e espaço sobrando, é a mesma pessoa. Nome novo começa do zero. Sem escala salva no mês anterior, o mês gera como antes.

Para quem casou o nome, o mês anterior entra assim:

- Semana de segunda a domingo que atravessa a virada: os turnos já feitos no mês anterior contam nos 5 da semana.
- Descanso de 11 horas entre o último dia do mês anterior e o dia 1.
- No máximo duas folgas seguidas, atravessando a virada.
- No máximo dois domingos seguidos para o homem, e no máximo um domingo seguido para a mulher, atravessando a virada. Se o turno da mulher não existe no domingo, essa conta não entra.
- As preferências de reduzir duas folgas seguidas, de revezar fim de semana e de repetir o turno de segunda a sexta também olham essa virada, quando estão ligadas para o cargo.

O turno travado no mês continua valendo só dentro do mês gerado. Não prende o turno escolhido no mês anterior.

## Cargos

A escala mensal tem seis abas: Balconistas, Fiscais de loja, Liderança e Farma, Operadores de loja, Faxineiras e Repositores. Gerar, Validar, Salvar e Exportar valem para a aba aberta. Cada cargo tem a própria grade, os próprios números e o próprio travamento. A gravação leva o cargo. Escala antiga de Líder de loja e de Farmacêuticos continua no histórico, com o cargo de quando foi gravada. Essas duas abas não entram mais na geração.

Regras gerais, na barra lateral, para qualquer cargo:

- Loja fechada sem trabalho na geração. O domingo fechado sai em `DSR`. A edição desse dia aceita `T1` a `T9`, `DSR`, `FER` e `FB`.
- Exatamente cinco turnos na semana de segunda a domingo, então exatamente duas folgas. Dia de loja fechada conta. A semana que termina no mês seguinte fica para ele completar.
- Domingo: homem no máximo dois seguidos; mulher não trabalha dois seguidos e não é obrigada a trabalhar. Se o turno dela não existe no domingo, a regra não entra. Não desliga. Sem gênero marcado, conta como homem.
- No máximo cinco dias de trabalho seguidos. Não é de segunda a sexta. A virada da semana não abre exceção.
- Descanso de 11 horas.
- No máximo duas folgas seguidas.
- Menos folga no 5º dia útil.
- Reduzir duas folgas seguidas.
- Feriado com folga extra.

Um turno por dia continua fixo: a célula só guarda um valor.

O que cada cargo pede além disso:

| Cargo | Equipe, abertura, fechamento e simultâneos | Domingo próprio | Travamento | Turnos do início | Horas |
|---|---|---|---|---|---|
| Balconistas | sim | sim, e um teto de disponíveis no domingo | mensal, select travado; turno por pessoa na tabela | sim | 42 h, presença 9h24 |
| Fiscais de loja | sim | sim, e um teto de disponíveis no domingo | mensal, select travado; turno por pessoa na tabela | não | 42 h, presença 9h24 |
| Liderança e Farma | quatro contagens: gerentes, farmacêuticos, líderes de loja e subgerentes. Sem abertura, fechamento e simultâneos | não trabalha sábado nem domingo | mensal, select travado; turno por pessoa na tabela | não | gerente, líder e subgerente 42 h, presença 9h24; farmacêutico 40 h, presença 9h |
| Operadores de loja | sim | sim, e um teto de disponíveis no domingo | mensal, select travado; turno por pessoa na tabela | sim | 42 h, presença 9h24 |
| Faxineiras | sim | usa os mesmos números do resto da semana | mensal, select travado; turno por pessoa na tabela | não | 42 h, presença 9h24 |
| Repositores | sim | usa os mesmos números do resto da semana | mensal, select travado; turno por pessoa na tabela | não | 42 h, presença 9h24 |

Domingo próprio de balconistas, fiscais de loja e operadores de loja: abertura, fechamento e simultâneos não passam dos de segunda a sábado. Disponíveis aos domingos é um teto: no máximo esse tanto trabalha em cada domingo. O padrão é a equipe inteira, então o teto só aperta quando o número baixa. Feriado continua com a cobertura de domingo que o cargo já usa. Cargo sem domingo próprio repete no domingo aberto os números da semana. Liderança e Farma não repete: sábado e domingo ficam em `DSR`.

Em todo cargo, a tabela da equipe tem o nome, o gênero e o turno. O gênero é Masculino ou Feminino. O padrão é Masculino. As opções de turno são Variável, Variável abertura, Variável fechamento e os turnos da filial; o horário ao lado do código é o de segunda a sexta, na presença daquele cargo. O padrão do turno é Variável. Quem marca um turno fica nele o mês inteiro. Quem fica em Variável pode trocar de turno para completar abertura, fechamento e o meio. Variável abertura fica nos três primeiros turnos do dia. Variável fechamento fica nos dois últimos. A flag Turno travado no mês não aparece: a tabela é a regra. O farmacêutico, dentro de Liderança e Farma, usa a presença de 9h. Os outros cargos usam 9h24.

Liderança e Farma junta gerente, farmacêutico, líder de loja e subgerente numa grade só. A aba pede quantos de cada, de zero a vinte, e o padrão é um de cada. A tabela mostra a função, o nome, o gênero e o turno. A função não se edita. Não pede abertura, fechamento nem simultâneos. Todos trabalham só de segunda a sexta: sábado e domingo saem em `DSR`, mesmo com a loja aberta. No editor da geração e no do Histórico, sábado e domingo oferecem só `DSR`, `FER` e `FB`. Feriado que cai de segunda a sexta continua dia de trabalho. A sigla do turno não traz o horário na lista, porque a presença muda: a legenda mostra 9h24 para gerente, líder e subgerente e 9h para o farmacêutico. Turno marcado que não existe na presença da função não gera. Variável, Variável abertura e Variável fechamento preferem um turno só no mês, o mais cedo da faixa, porque esta aba não tem cobertura para completar.

Balconistas continuam com dia de pico, encolher o pico e revezar fim de semana. Os outros cargos não usam essas três. Elas não foram pedidas para sair dos balconistas.

## Flags e grade editável

A barra lateral da escala mensal não mostra as regras gerais. Elas continuam no solver, no padrão: feriado com folga extra desmarcado, em qualquer cargo e filial, e as outras regras gerais ligadas. As regras do cargo também não aparecem na aba. O estado delas permanece: dia de pico mais cheio desmarcado, e as outras do cargo ligadas. Se a sessão já guardou outra marcação, essa marcação continua. A abertura, o fechamento, o simultâneo e os disponíveis não são flag: são os números da aba. A célula da grade continua com um turno só: essa trava não desliga, porque a coluna só guarda um valor.

A grade gerada é a tabela colorida, e ela mesma é o editor. Cada dia aberto oferece os turnos daquele expediente, DSR, FER e FB. Escolher um turno pinta a célula e atualiza a linha Trabalhando na própria tela, sem recarregar a página. A lista segue a filial que está na tela, a mesma da legenda de horários. No domingo em que a loja abre, entram todos os turnos daquele domingo, não só o T1. DSR é o descanso que o solver grava. FER é férias e FB é folga banco de horas: as duas só entram pela edição. As três contam como dia sem trabalho na validação e na linha Trabalhando. Domingo de loja fechada sai em DSR na geração. A célula continua editável e aceita T1 a T9, DSR, FER e FB, para quem trabalha mesmo com a loja fechada. A primeira coluna é Excluir. O botão Excluir marcados tira a pessoa ou a lacuna da grade antes de salvar. Escala antiga com F aparece como DSR. O nome gravado é o da tabela de cima.

O botão Validar da geração confere a grade que está na tela com as regras que continuam valendo, no estado em que estão. Em Liderança e Farma, a validação usa a função da tabela da equipe, não o nome da linha. Regra dura quebrada aparece em erro. Dia abaixo do simultâneo também aparece em erro. Preferência fora do combinado aparece em aviso. Salvar grava mesmo assim. Gerar fica na barra de cima. Validar, Salvar, Exportar e Excluir marcados ficam na grade e enviam a edição que está na tela. Exportar baixa a planilha. Se o navegador não iniciar o download, aparece o botão Baixar planilha. Trocar a filial, o ano ou o mês na barra lateral some com a grade gerada e pede para gerar de novo.

## Tela do mês

Uma grade por cargo. A aba escolhe o cargo e permanece depois de gerar. Linha = pessoa. Coluna = dia 1…N. A célula é um turno daquele dia, `DSR`, `FER` ou `FB`, numa lista fixa. O solver grava `DSR`. `FER` e `FB` ficam para a edição. Acima da grade, a tabela da equipe tem o nome, o gênero e o turno. Em Liderança e Farma a tabela também mostra a função. A sidebar lista a filial, o pico e os feriados do mês. As regras gerais não aparecem. O pico continua travado no datalake e entra na geração dos balconistas. O travamento fica na aba e está travado em escala mensal: o select mostra a opção semanal, mas não deixa escolher. A regra semanal continua no solver. Mensal prende o turno o mês inteiro para quem tem turno marcado na tabela. Variável não prende.

Na grade da geração, o cabeçalho tem o dia da semana em cima e o número embaixo. Sábado, domingo, feriado e o 5º dia útil usam as cores da tabela mensal. Acima da grade, uma legenda em três colunas mostra o horário de cada turno: segunda a sexta, sábado e domingo. Em Liderança e Farma a legenda mostra a presença de 9h24, a de 9h e a folga de sábado e domingo. O horário do turno continua na ajuda da coluna. A geração mostra só essa grade colorida editável. O histórico abre a tabela colorida para leitura e, em Editar escala, usa o mesmo editor, sem o botão Validar. A última linha da grade, Trabalhando, conta quantas pessoas não estão de folga naquele dia. Lacuna entra nessa conta.

Todo turno usa a cor do T1, azul claro `#E6F4FB`. DSR fica em verde `#1F9D55`. FER fica no laranja `#D0261E`, com texto branco. FB fica no amarelo `#FFF0DB`, com texto `#5C3000`.

## O que não fazer sem combinar

- Não instalar stack nova.
- Não transformar a preferência de fim de semana, do 5º dia útil, do turno repetido na semana ou de zerar o par de duas folgas seguidas em restrição dura. Foram pedidas como “quando der”. O teto de duas folgas seguidas é que é duro. O teto de cinco dias de trabalho seguidos também é duro, e não depende da semana de segunda a domingo. O teto de dois domingos seguidos também é duro e não desliga. Abertura e fechamento continuam pisos duros nos cargos que têm esses números. A 5x2 é a semana de segunda a domingo, com exatamente 5 turnos e exatamente 2 folgas. Não voltar essa semana para sábado a sexta. Não recolocar a janela de 2 a 3 folgas em qualquer 7 dias corridos: essa conta saiu, e as duas folgas ficam na semana de segunda a domingo. Sábado com domingo entra na conta de reduzir duas folgas seguidas. A flag de feriado começa desmarcada e não cria uma terceira folga na semana. Dia de pico mais cheio também começa desmarcado. O turno do mês inteiro só é duro quando o parâmetro está em travar escala mensal. A tela deixa esse parâmetro travado em mensal: não reabilitar a escolha semanal sem o usuário pedir. A opção e a regra semanal continuam no código. Não levar pico nem revezamento de fim de semana para fiscal, liderança e farma, operador, faxineira ou repositor. Não voltar a separar líder de loja e farmacêutico em duas abas. Não recolocar abertura, fechamento ou simultâneos em Liderança e Farma. Não escalar gerente, farmacêutico, líder de loja ou subgerente no sábado ou no domingo. Não voltar a tratar a escala inviável como erro de tela: a grade sai com lacuna. Não parar na primeira estimativa de lacuna: se ela não fecha, a geração sobe até o teto de 16 antes do erro. O simultâneo pedido também se completa com lacuna, em vez de a grade ficar abaixo desse número.
- Não somar o intervalo nos dois dias de folga. 42 h de trabalho fecham em 47 h de presença; 40 h fecham em 45 h. Não usar 49 h para quem trabalha 42 h, nem 47 h para o farmacêutico. Não obrigar a soma quando o dia é mais curto que o turno: ninguém fica depois do fechamento.
- Não tirar a escolha de turno por pessoa da tabela. Ela vale para todo cargo: turno marcado fica o mês inteiro, Variável pode mudar. Não transformar Variável em turno único nem soltar quem marcou um turno. Variável abertura e Variável fechamento são duros: a primeira só nos três primeiros turnos do dia, a segunda só nos dois últimos. Não transformar essa faixa em preferência. Não obrigar a mulher a trabalhar no domingo. O duro dela é não trabalhar dois domingos seguidos. Não aplicar isso ao homem. O homem continua no teto de dois domingos seguidos. Se o turno marcado da mulher não existe no domingo, a regra dela não entra. Lacuna continua na regra do homem.
- Não exigir os turnos do meio em todo dia. Eles não cobrem a abertura nem o fechamento, e no dia curto ficam desligados de propósito.
- Não tratar carnaval, quarta de cinzas nem véspera de Natal ou Ano Novo como feriado. Não dar uma folga extra por feriado: o mês dá uma, para quem trabalhou pelo menos um. Não modelar o intervalo dentro do turno. O nome na grade é só rótulo: o solver continua em `Balconista_1` ….
- Não apontar a abertura nem o fechamento de domingo acima dos de segunda a sábado. A tela e o `validar_parametros` bloqueiam.
- Não soltar o dia de pico nem o turno de pico. Os dois vêm do datalake e a tela deixa travado.
- Não voltar a mostrar na barra lateral as regras gerais. Elas seguem no padrão: feriado com folga extra desmarcado e as outras ligadas. Não mudar esse padrão ao esconder a lista.
- Não voltar a mostrar as regras do cargo na aba. Dia de pico mais cheio segue desmarcado e as outras do cargo seguem ligadas, salvo marcação que a sessão já tenha guardado. Não inverter esse estado ao esconder a lista.
- Não voltar a gravar folga como `F`. O solver grava `DSR`. `FER` e `FB` continuam só na edição e contam como dia sem trabalho. Não travar de novo o domingo de loja fechada só em `DSR`: a geração deixa `DSR`, e a célula aceita `T1` a `T9`, `DSR`, `FER` e `FB`.
