# Segurança da API: limite de pedidos, custo de cada busca, log e CORS

A API (`api_supabase.py`, no Render) é pública: aceita pedidos de qualquer endereço (CORS aberto, só para ler: veja "Quem pode chamar a API"), porque o site é só um dos clientes possíveis. O servidor gratuito do Render é pequeno. Um visitante, ou um robô, disparando centenas de buscas por segundo o deixaria lento para todos. Desde 07/12/2026 cada visitante tem uma **cota de pedidos por minuto**; passou dela, recebe `429 Muitos pedidos` e, no cabeçalho `Retry-After`, quantos segundos esperar. (Os cabeçalhos de segurança do site estão em [`seguranca.md`](seguranca.md).)

## A cota

| Endereço | Cota por visitante | Observação |
|---|---|---|
| `GET /comparar` | **240 por minuto** | a busca e a renovação dos preços da lista |
| `GET /historico` | **120 por minuto** | o gráfico de preços |
| `GET /saude` | sem limite | o monitor que mantém o servidor acordado e a abertura do site não podem ser barrados |

**A cota é larga de propósito.** Uma pessoa usando o site (buscas, a lista que se renova sozinha, os gráficos) fica muito abaixo: uma lista de 100 itens se renova com 100 pedidos de uma vez. O que o limite barra é o **jorro**: um laço de pedidos de um endereço só. Uma rede em que muita gente divide o mesmo endereço (uma empresa, uma escola) tem a mesma cota para todos; 240 por minuto é 4 por segundo, e esse caso é raro.

**O que não é:** não é uma defesa contra um ataque de verdade (para isso é preciso uma camada na frente do servidor, como um CDN com proteção), e quem consegue trocar de endereço a cada pedido passa por ele. É o cinto de segurança contra o acidente comum.

## Como funciona

[`limite_de_pedidos.py`](../limite_de_pedidos.py): uma **janela deslizante** em memória. Cada visitante guarda os instantes dos pedidos do último minuto; com 240 deles na janela, o seguinte é barrado até o mais antigo sair. Detalhes que contam:

- **Quem é o visitante.** Atrás do proxy do Render o endereço direto é o do proxy; o do visitante vem no cabeçalho `cf-connecting-ip` (o Cloudflare, que o Render usa na frente, o escreve), e, sem ele, no primeiro item de `x-forwarded-for`. Quem escrever esses cabeçalhos por conta própria só troca a própria identificação, o que o limite já não impede.
- **Privacidade.** O IP **nunca é gravado, nem vai para o log**. Na memória fica só um **código embaralhado** (`blake2b` com um sal aleatório que muda a cada reinício), por no máximo 1 minuto. O Render, por conta própria, já guarda o IP nos registros dele por 7 dias (o aviso de privacidade diz isso). Veja [`privacidade.md`](privacidade.md).
- **A memória tem um fim.** A tabela de visitantes tem teto (20.000): ao entrar um novo com a tabela cheia, saem primeiro os que já não têm pedido na janela e, depois, os mais antigos (que ganham a cota de volta se reaparecerem).
- **Pedido barrado não gasta nada:** não consulta o catálogo, não entra na medição de uso e **não vai para o log** um a um (uma linha por minuto no máximo: "⛔ Limite de pedidos: N pedido(s) barrado(s)...", sem dizer quem).
- **Pedido inválido também gasta cota** (um `/historico` com chave errada, por exemplo): senão o limite não protegeria dos pedidos-lixo.
- **A recusa chega ao navegador:** a resposta 429 passa pelo CORS, então o site a lê. Ele mostra "Muitas buscas em pouco tempo. Espere um minuto e busque de novo." (e não "confira a conexão").

## Mudar a cota sem mexer no código

No painel do Render, em **Environment** do serviço, crie (ou mude) as variáveis `LIMITE_DE_BUSCAS_POR_MINUTO` e `LIMITE_DE_HISTORICOS_POR_MINUTO`. **`0` desliga** o limite daquele endereço; um valor que não é número vale o padrão. O serviço reinicia sozinho ao salvar.

**Quando mexer:** se, depois do lançamento, aparecer a mensagem "⛔ Limite de pedidos" no log do Render **sem** haver abuso (uma rede grande dividindo um endereço), suba a cota. Se um robô estiver derrubando o servidor e a cota atual não bastar, desça.

## O custo de cada busca (o teto de palavras)

**A cota conta pedidos, não o custo de cada um.** Em 08/12/2026, numa revisão de segurança, uma única busca de 8 mil caracteres (`item=a a a a ...`, 4 mil vezes) levou **13 s** no servidor, contra 0,6 s de uma busca normal, e devolveu 294 KB. A conta da busca passa pelo catálogo inteiro uma vez **por palavra** (cerca de 13.500 produtos), e de novo em cada produto achado: com milhares de palavras, são dezenas de milhões de comparações. Como o Python executa uma coisa de cada vez dentro do servidor (o plano gratuito do Render é pequeno), poucos pedidos assim, **muito abaixo da cota de 240 por minuto**, deixariam a API lenta para todo mundo.

O conserto está em `palavras_da_busca` (`busca.py`), e não muda nenhuma busca de verdade:

- **palavra repetida sai** ("arroz arroz" busca "arroz"): a conta é "o produto tem todas as palavras", então repetir não muda o resultado (`tests/test_seguranca_da_api.py` confere que os resultados são os mesmos);
- **no máximo 10 palavras** (`MAXIMO_DE_PALAVRAS_DA_BUSCA`; uma busca de verdade tem de 1 a 6) e **no máximo 200 caracteres** (`MAXIMO_DE_CARACTERES_DA_BUSCA`): o que passa disso é ignorado. A repetição é tirada **antes** do teto, para 30 "x" não gastarem o teto.

Depois do conserto, a **busca** em si (`buscar_detalhado`) leva centésimos de segundo com 8 mil caracteres (o teste exige menos de 0,5 s num catálogo de 13.500 produtos; antes dava 2,6 s no computador de desenvolvimento). **Medido no Render depois da publicação (08/12/2026):** o pedido de 8 mil caracteres foi de **13,2 s para 1,6 s**, e 1,6 s é o custo de uma busca de uma letra só (`item=a`: de 1,7 a 1,8 s; `item=e`, 1,5 s; `arroz`, 0,6 s), porque o repetido virou a busca de "a". O teto de 400 produtos por resposta (`LIMITE_DE_RESULTADOS`) é de antes e cuida do custo do agrupamento.

**O que sobrava:** a busca de 1 ou 2 letras é a mais pesada que existe: casa com milhares de produtos, a resposta traz 400 grupos (cerca de 290 KB) e leva uns 1,7 s no Render, contra 0,6 s de uma busca normal. A cota de 240 por minuto por visitante **não limita esse custo**: um visitante poderia mandar dezenas dessas buscas por minuto e deixar a API lenta para os outros. O caminho escolhido (08/12/2026) foi **guardar a conta de cada busca por 5 minutos**, descrito a seguir; o outro caminho considerado, cobrar mais da cota pelas buscas pesadas, não foi feito.

## O cache das buscas (a busca repetida sai de graça)

[`cache_das_buscas.py`](../cache_das_buscas.py), usado por `/comparar` em `api_supabase.py`. Os preços só mudam uma vez por dia e o total de buscas pesadas diferentes é pequeno, então a mesma busca, repetida, não precisa ser calculada de novo.

- **O que fica guardado:** só a **conta** (a busca no catálogo e o agrupamento: os grupos de produtos, os mercados, quantos ficaram de fora). O **CEP, a UF e o texto digitado**, que a resposta devolve no começo, **nunca entram**: são escritos de novo a cada pedido (`tests/test_seguranca_da_api.py` confere que o CEP de uma pessoa nunca chega a outra e que não há CEP no que fica na memória). A chave é a busca já limpa: as palavras que valem (sem acento, sem repetidas), a UF e o `todos`. "Arroz", " arroz " e "arroz arroz" são a mesma busca; "arroz integral" e "integral arroz" não são (a primeira palavra conta). Na memória ficam só essas palavras (que já vão para o log por 7 dias): sem CEP, sem IP, sem nada de quem pediu.
- **Quando deixa de valer:** passados **5 minutos** (`VALIDADE_SEGUNDOS`; usar a resposta guardada não renova o prazo) ou quando a API baixa um **catálogo novo** (a comparação é pelo próprio objeto do catálogo na memória, então um preço novo aparece na hora, não 5 minutos depois). A tabela tem teto de **100 buscas** (`LIMITE_DE_BUSCAS`): ao passar, sai a que está há mais tempo sem uso. Cada resposta pesada tem cerca de 300 KB, então o pior caso são uns 30 MB. Quem varrer palavras diferentes para encher o cache só faz o servidor calcular cada busca nova como sempre: não fica pior do que antes.
- **O que continua valendo a cada pedido:** a **cota de pedidos** (a resposta que vem da memória gasta cota como qualquer outra: o cache não é um jeito de passar pelo limite), a **medição de uso** (conta como busca de alguém) e o **log** (uma linha por pedido; quando a conta veio da memória, a linha "🔍" termina com `[resposta guardada]`, o que permite ver no log do Render quantas buscas o cache poupou).
- **Vários pedidos iguais ao mesmo tempo:** um calcula e os outros esperam e usam o resultado dele. Buscas diferentes **não esperam** umas pelas outras (uma busca pesada não segura uma leve que chega durante ela). Se a conta falha, nada fica guardado e o erro sobe como antes.
- **A resposta é a mesma de antes**, palavra por palavra (`tests/test_seguranca_da_api.py` compara com o código antigo para sete buscas, com e sem `todos`, nas duas formas: direto e pelo aplicativo).
- **Medido no Render depois da publicação (08/12/2026, `GET /comparar` com um CEP do centro de BH):** a **primeira** busca de uma ou duas letras levou de 1,2 a 1,7 s (`i`, `o` e `ar`; antes do cache, `a` levava de 1,7 a 1,8 s) e as **repetidas**, **0,73 s de mediana** (20 repetições de `i`; a menor, 0,64 s). Uma busca leve (`arroz`) leva 0,59 s com ou sem cache, e esse é o piso do pedido: a ida e volta até o Render e a consulta ao ViaCEP, que a API faz a cada busca (cerca de 0,3 s), e não a conta. A busca de 8 mil caracteres, que sem o teto levava 13,2 s, leva de 0,7 a 0,8 s quando repetida. Nenhuma busca normal ficou mais lenta na primeira vez (`arroz` 0,57 s, `leite condensado` 0,65 s, `sabão em pó` 0,56 s). Dois de cada vinte pedidos repetidos de uma busca pesada levaram cerca de 1,35 s; a causa não foi investigada (o servidor gratuito é pequeno e o ViaCEP oscila). O mesmo pedido com dois CEPs diferentes, e com o texto escrito de outro jeito, devolveu a mesma conta, cada um com o CEP e o texto que mandou e nenhum com os do outro; `todos=true` devolveu outra resposta (tomate: 103 grupos e 22 ocultos, contra 121 e 0).
- **Ideia em aberto (não feita):** o piso de 0,6 s inclui a consulta ao ViaCEP em toda busca. Uma tabela do prefixo do CEP para a UF a dispensaria, sem consulta externa. Guardar o CEP inteiro para a UF na memória não serve: colocaria CEPs na memória da API, o que o cache das buscas evita de propósito.
- **Para desligar** (se algum dia atrapalhar): `VALIDADE_SEGUNDOS = 0` em `cache_das_buscas.py`; cada pedido volta a refazer a conta, como antes. O teste que confere os dois números (5 minutos e 100 buscas) falha de propósito para pedir que a mudança seja decisão, e não acidente.

## O que o log do servidor recebe (o termo buscado)

O parâmetro `item` é livre: qualquer um chama a API. Se ele fosse escrito como veio, quem chamasse poderia **forjar linhas no log do Render** (um `\n` seguido de "⛔ Limite de pedidos: ..." ou de "🔍 ...") ou mandar um texto de milhares de caracteres para ele. `termo_para_o_log` (em `api_supabase.py`, irmã de `cep_para_o_log`) escreve o termo **numa linha só**, sem caracteres de controle (como o ESC, que mexe no terminal) e com **no máximo 80 caracteres** (79 e "…"). As duas linhas que citam o termo ("📡 API Recebeu pedido..." e "🔍 '...': N produtos encontrados") o usam, e `tests/test_seguranca_da_api.py` falha se um `print` novo escrever `{item}` cru. O aviso de privacidade segue valendo: o termo buscado fica no log por 7 dias, agora truncado. O log de acesso do uvicorn escreve o endereço **codificado** (um `\n` aparece como `%0A`), então ele não permite forjar linhas.

## Quem pode chamar a API (CORS)

A API não tem login nem cookie, e é aberta de propósito a qualquer site que queira **ler** (`Access-Control-Allow-Origin: *`, sem credenciais). Desde 08/12/2026 o CORS autoriza só **GET, HEAD e OPTIONS**: a API não tem POST, PUT nem DELETE (respondem 405), então não há por que autorizar um site de fora a tentá-los. Antes, a resposta ao "posso?" do navegador listava todos os métodos.

## Revisão de segurança de 08/12/2026: o que foi conferido

Conferido no ar (somente leitura) e **sem problema**: cabeçalhos do site e a política de conteúdo (iguais ao `netlify.toml`), `robots.txt`, `sitemap.xml`, página 404 (status 404), `www` e `http` redirecionando para `https://econolista.com.br/`; `Strict-Transport-Security` do Netlify; o banco responde 401 a quem não manda chave (RLS ligado e sem políticas nas tabelas: [`banco_de_dados.md`](banco_de_dados.md)); GitHub com **varredura de segredos e bloqueio de envio de segredos ligados** (0 alertas), `main` protegida (os 4 testes são obrigatórios, vale para administradores, sem `force push`), permissão padrão do token das Actions só de leitura, nenhum `pull_request_target`; **nenhuma chave** (formato JWT, `sb_secret_`, `sb_publishable_`) em nenhum dos 259 commits do histórico; sem vulnerabilidades conhecidas nas bibliotecas da API (`pip-audit`).

**Aceito de propósito:**

- as páginas `/docs`, `/redoc` e `/openapi.json` da API estão abertas (padrão do FastAPI). Listam só `/comparar`, `/historico` e `/saude`, que já estão neste repositório público; não dão acesso a nada que um `curl` não dê;
- a API não manda os cabeçalhos `X-Content-Type-Options` etc.: ela só devolve JSON e quem a consome é o `fetch` do site;
- `'unsafe-inline'` na política de conteúdo do site (explicado em [`seguranca.md`](seguranca.md));
- (as bibliotecas da API, que não tinham versão fixa, foram **fixadas** no mesmo dia: veja "Bibliotecas com versão fixa", abaixo.)

## Bibliotecas com versão fixa

Desde 08/12/2026 o [`requirements-api.txt`](../requirements-api.txt) fixa as **38 bibliotecas** da API (as 4 que ela importa e as que elas trazem), uma a uma, com `==`. Antes, o Render instalava a versão mais nova de cada uma a cada publicação: uma versão nova **comprometida** de qualquer uma delas (o ataque à cadeia de publicação de pacotes populares existe) ou só com mudança incompatível entrava na API sem ninguém abrir um PR. Agora uma versão nova só entra quando alguém a escreve no arquivo, passa pelo CI (Python 3.11 e 3.14) e é aprovada. Isso **não** protege de uma versão já fixada que descubram ser vulnerável: `pip-audit -r requirements-api.txt --no-deps --disable-pip` não achou nenhuma em 08/12/2026, e é o que se repete ao atualizar. O Playwright (só dos robôs) não está fixado. O passo a passo para atualizar está em [`render.md`](render.md), "Versões das bibliotecas".

Não há `--require-hashes`: o `pip` confere a versão, não o conteúdo do arquivo baixado. Isso exigiria listar o hash de cada arquivo de cada biblioteca, em cada sistema; é um passo a mais, decidido contra por ora.

## Testes

- `tests/test_limite_de_pedidos.py` (16 testes): a cota e a janela deslizante (com um relógio de teste), a tabela com teto, a trava entre linhas de execução (as 8 linhas juntas nunca passam da cota), quem é o visitante (e que o IP não aparece no código), a variável de ambiente e, na API de verdade (pedidos HTTP simulados, sem servidor): o 429 com `Retry-After` e CORS, outro visitante não afetado, `/saude` sem limite, o pedido barrado fora da medição de uso e o IP fora do log. Nele um erro real foi achado e corrigido (a poda da tabela cheia apagava o visitante novo antes de ele gastar o primeiro pedido).
- 17 mutações do módulo (tirar a trava, errar `>=`, derrubar o visitante errado, não embaralhar o IP...) foram feitas à mão; todas reprovaram.
- `tests/navegador/test_site_limite.py`: a mensagem do site no 429 (e que ela não aparece no 500).
- `tests/test_requirements.py` (13 verificações): o `requirements-api.txt` cobre o que a API importa e não traz o Playwright; **toda linha é `pacote==versão`** (sem `>=`, sem `~=`, sem curinga, sem repetida); as bibliotecas da API estão fixas, e a lista inclui o que elas trazem. Com as bibliotecas instaladas (no GitHub sempre estão), o teste anda pelos `Requires-Dist` de cada uma, inclusive os extras (`httpx[http2]`), e falha se alguma dependência não está na lista. 14 mutações (tirar uma dependência, uma só pelo extra, trocar `==` por `>=`, `~=` e `==1.*`, linha repetida, deixar só as quatro diretas, voltar ao formato antigo, rodar no GitHub sem as bibliotecas instaladas...) foram feitas numa cópia; todas reprovam.
- `tests/test_seguranca_da_api.py` (16 testes): palavra repetida e teto de palavras e de caracteres (e que os resultados das buscas normais não mudam), a busca de 8 mil caracteres em menos de 0,5 s num catálogo de 13.500 produtos, o termo do log (uma linha, sem controle, 80 caracteres; uma tentativa de forjar a linha do limite de pedidos não aparece no log), o CORS (GET e HEAD liberados; POST, PUT, DELETE e PATCH recusados no "posso?"; sem credenciais) e o cache das buscas (a resposta igual à de antes do cache; a busca repetida e as escritas de outro jeito não refazem a conta; o CEP de uma pessoa não chega a outra nem fica guardado; o catálogo novo e os 5 minutos invalidam; o que está guardado não é alterado por quem o usa; a medição de uso e a cota valem para a resposta da memória; a busca de uma letra repetida custa uma fração da primeira num catálogo de 13.500 produtos). As mutações do `busca.py` e do `api_supabase.py` (tirar o teto, a repetição, o filtro de controle, voltar o `allow_methods=["*"]`...) foram feitas numa cópia; todas reprovam.
- `tests/test_cache_das_buscas.py` (12 testes, sem a API): a chave (o que dá a mesma busca e o que separa), acerto e erro, a validade com um relógio de teste, o catálogo novo (por identidade, não por semelhança), o teto de entradas, o vencido que sai da memória junto com o catálogo antigo, a conta que falha, oito linhas de execução pedindo a mesma busca (a conta roda uma vez) e a busca leve que não espera pela pesada. 34 mutações do cache e do uso dele na API (a validade e o seu limite exato, o catálogo por identidade, a ordem de uso, o teto, a fila de quem calcula, cada parte da chave, o CEP entrando na chave, a resposta de quem pediu escrita no que está guardado, a medição, o log...) foram feitas numa cópia; duas sobreviveram na primeira rodada (o `todos` só aparece numa busca com 3 ou mais "principais", e o limite exato da validade na limpeza) e ganharam teste; agora todas reprovam.
