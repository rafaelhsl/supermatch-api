# Testes

Os testes ficam em [`tests/`](../tests). Todos são locais: usam bancos e APIs de mentira e não precisam de segredo nem de rede. Só os de `tests/navegador/` abrem um navegador de verdade (também com respostas de mentira).

| Arquivos | O que conferem | Precisa de |
|---|---|---|
| `tests/test_*.py` | a API, a busca, o agrupamento, as categorias do filtro (`secoes.py`, `test_secoes.py`), a equivalência (`equivalencia.py`, com `test_equivalencia_hortifruti.py`, `test_equivalencia_carnes.py` e `test_equivalencia_frios.py` para as famílias que leem a unidade), a carga, o histórico, o selo de queda de preço (`quedas.py`), o limite de pedidos da API (`test_limite_de_pedidos.py`), o custo de cada busca, o termo no log, o CORS e o cache das buscas da API (`test_seguranca_da_api.py`, e `test_cache_das_buscas.py` para a classe do cache), a conferência de sanidade da carga (`test_conferencia_da_carga.py`: os limites exatos, a leitura do banco e o gancho na gravação), o backup do histórico (`test_backup_do_banco.py`: leitura em páginas, conferência das contagens, arquivos que voltam iguais), os cabeçalhos de segurança do `netlify.toml`, o `robots.txt`, o `sitemap.xml` e a 404 (`test_cabecalhos.py`), os scripts SQL de `docs/sql/` (só aditivos e que podem repetir, com RLS em toda tabela nova e função nova fechada para a chave pública), os coletores por API (`test_coletor_vtex.py`, e `test_coletor_vip.py` para o Super ABC), o disjuntor e a segunda rodada da carga, os lembretes por data (`test_lembretes.py`), o que a API escreve no log sobre o CEP (`test_privacidade.py`), a série de preços do gráfico (`test_serie_de_precos.py`), a medição de uso sem rastrear (`test_medidor_de_uso.py`), as tags de pré-visualização do link e a imagem (`test_og.py`), as fontes hospedadas no site (`test_fontes.py`), o Super ABC, a entrega por cidade e os arquivos de bibliotecas | Python e as bibliotecas do `requirements.txt` |
| `tests/test_*.js` | trechos de `site/index.html`: os filtros de categoria e de mercado (`test_filtros.js`), agrupamento por equivalência, lista de compras, identificador dos itens, aviso dos ocultados, selo de queda de preço, preço por quilo, aviso de preço velho, as contas do gráfico do histórico de preços (`test_historico_grafico.js`), os detalhes do "Encontrou um erro?" (`test_erro.js`: as linhas, o assunto, a codificação do link, o CEP que não vaza), entrega por cidade e os endereços externos do site contra o aviso de privacidade | Node |
| `tests/navegador/test_site_*.py` | o site inteiro numa tela de verdade (celular e computador): os filtros de categoria e de mercado (`test_site_filtros.py`), a mensagem do limite de pedidos (`test_site_limite.py`), a política de conteúdo (`test_site_cabecalhos.py`: o navegador barra o que é de fora; os outros testes de navegador **servem o site com os cabeçalhos do `netlify.toml`**), entrega por cidade, equivalência, identificador dos itens, lista com preços do dia, aviso dos ocultados, selo de queda de preço, preço por quilo (hortifrúti), o gráfico do histórico de preços (`test_site_historico.py`), o "Encontrou um erro?" (`test_site_erro.py`: o link do rodapé e a bandeirinha de cada produto, os detalhes e o que é copiado, sem o CEP, o foco), aviso de privacidade, aviso de preço velho e as fontes hospedadas aqui | Python, Playwright e o Chromium (veja abaixo) |
| `tests/postgres_de_verdade/testa_uso_do_site.mjs` | **à mão, o CI não roda:** o script SQL da medição de uso num Postgres de verdade (PGlite), nos dois padrões de permissão do Supabase | Node e `npm install` dentro da pasta |
| `tests/postgres_de_verdade/testa_restauracao_do_backup.mjs` | **à mão, o CI não roda:** gera um backup de exemplo (com `gera_backup_de_exemplo.py`) e o **restaura** num Postgres de verdade (PGlite), do jeito de [`backup.md`](backup.md); confere linhas, `id`, vazios, tipos e a numeração depois do `setval` | Node, `npm install` dentro da pasta e Python |

Dentro de `tests/` há também arquivos de apoio que **não são testes** (o CI só roda `test_*.py`, `test_*.js` e `navegador/test_*.py`): `sql_util.py` (ler os scripts de `docs/sql/`), `sem_rede.py` (faz qualquer chamada de rede de verdade falhar; importado por `test_medidor_de_uso.py`) e `backtest_da_conferencia.py` (a régua para mexer nos limites da conferência da carga: roda a conferência sobre um backup do histórico, veja [`carga_diaria.md`](carga_diaria.md#conferência-de-sanidade-a-coleta-veio-mas-veio-certa)).

## Rodar na sua máquina

Um arquivo de cada vez (o nome diz o assunto):

```
python tests/test_equivalencia.py
node tests/test_lista.js
```

Todos de uma vez, no PowerShell:

```
Get-ChildItem tests/test_*.py | ForEach-Object { python $_.FullName }
Get-ChildItem tests/test_*.js | ForEach-Object { node $_.FullName }
```

Cada arquivo termina com `ok: N …` ou `N verificações passaram` quando tudo passa; se algo falha, mostra onde e sai com erro.

### Testes de navegador

Eles servem a pasta `site/` num endereço local (`http://127.0.0.1:porta`, como o Netlify a serve; `_comum.py`) e a abrem num Chromium sem janela, simulam o que a pessoa faz (digitar o CEP, buscar, adicionar à lista, abrir o cupom) no celular e no computador, e conferem o que aparece. A API da Econolista e a de CEP são de mentira: o próprio teste responde no lugar delas, então nada sai para a rede e o resultado é sempre o mesmo.

Na primeira vez, instale o Chromium do Playwright (o `pip install -r requirements.txt` já traz o Playwright):

```
python -m playwright install chromium
```

e rode um arquivo (cada um leva de 30 segundos a 2 minutos):

```
python tests/navegador/test_site_lista.py
```

Todos de uma vez, no PowerShell: `Get-ChildItem tests/navegador/test_*.py | ForEach-Object { python $_.FullName }`.

Cada verificação aparece como `OK` ou `FALHA`, e o final traz `RESUMO: N ok, M falhas` (sai com erro se houver alguma falha). As fotos da tela tiradas pelos testes vão para `tests/navegador/capturas/` (fora do Git), para você olhar o que o navegador viu; a variável `SM_CAPTURAS` troca a pasta.

## Rodar no GitHub

O workflow [`testes.yml`](../.github/workflows/testes.yml) roda a suíte inteira **em cada PR e a cada merge na `main`**, e aparece no PR como "Testes". São quatro rodadas em paralelo:

- **Python 3.11**, a versão da carga diária (`main.yml`);
- **Python do Render**: lê a série do arquivo `.python-version` (hoje 3.14.3, então a série 3.14) e roda na correção mais nova que o GitHub oferece (hoje a 3.14.10, porque ele não tem mais a 3.14.3). Assim o teste acompanha a série de produção quando ela muda, e só difere na correção, não na versão;
- **Node 24**, para os testes do site;
- **Navegador (Chromium)**, para os testes de `tests/navegador/`: instala o Playwright e o Chromium (uns 2 minutos) e roda cada arquivo. Se algo falha, as fotos da tela ficam guardadas por 7 dias na execução (seção "Artifacts", com o nome `capturas-de-tela`).

Uma rodada vermelha mostra, na aba do PR, qual arquivo falhou (o log de cada um fica numa seção que se abre). Cada uma é independente: se a 3.11 falhar, a do Render continua e mostra se também falha nela. Um commit novo no mesmo PR cancela a rodada anterior.

## Regras da `main`

Desde 12/11/2026 a `main` tem uma regra de proteção (Settings → Branches), e ela vale **também para o dono do repositório** (em 23/11/2026 ela ganhou a quarta verificação, a do navegador):

- **Só entra por PR.** Não dá para fazer `git push` direto na `main` (nem editar um arquivo e gravar direto nela pelo site do GitHub), nem forçar o histórico, nem apagá-la.
- **Os quatro "Testes" precisam estar verdes** (`Python (3.11, a da carga diária)`, `Python (a do Render, lida do .python-version)`, `Node (24)` e, desde 23/11/2026, `Navegador (Chromium)`). Enquanto algum estiver vermelho ou ainda rodando, o botão de merge fica bloqueado. O de navegador entrou depois dos outros porque primeiro foi preciso vê-lo estável: passou em todas as rodadas dos PRs de 16 a 23/11/2026, e é ele que confere o site de verdade (celular e computador), então um defeito de tela que passaria pelos testes de Node não chega mais à `main`.
- **Não exige aprovação de outra pessoa** (o repositório tem um só dono) **nem que o PR esteja atualizado com a `main`**. Isso último é de propósito: com vários PRs abertos ao mesmo tempo, exigir a atualização obrigaria a refazer a rodada a cada merge. Para pegar o problema de juntar tudo, o workflow também roda a cada merge na própria `main`.
- As verificações do Netlify e do Supabase Preview **não** são exigidas: não testam o código.

Duas consequências práticas:

- **Mudou o nome de um job em `testes.yml`?** Atualize também a regra (Settings → Branches → editar a regra da `main` → "Require status checks"). Com o nome antigo ela espera uma verificação que nunca chega, e todo PR fica travado.
- **Emergência** (por exemplo, um teste vermelho que não tem a ver com o que você quer publicar): em Settings → Branches, edite a regra e desmarque "Do not allow bypassing the above settings"; faça o que precisa e **volte a marcar**. Apagar a regra inteira também funciona, mas perde a configuração.

## O que os testes não cobrem

- **O site com a API de verdade.** Os testes de navegador cobrem a tela (digitar o CEP, buscar, adicionar à lista, o cupom, celular e computador), mas com respostas de mentira, então não pegam um problema que só existe com os dados reais do dia. Isso, e o visual (cores, espaçamento, se algo "ficou feio"), continuam sendo conferidos à mão: as fotos da tela dos testes ajudam, mas não são comparadas automaticamente.
- **As APIs e o banco de verdade.** Tudo é simulado. Quem prova que a carga funciona é a própria carga diária (e o modo de teste do `main.yml`, que não grava: `gravar=nao`).
- **Os robôs de navegador** (`Scraper_*.py`).

## Acrescentar um teste

Crie `tests/test_alguma_coisa.py` (ou `.js`) seguindo o modelo dos vizinhos: um cabeçalho que diz o que confere e como rodar, e um final que imprime o resultado e sai com erro se algo falhar. O workflow encontra o arquivo sozinho pelo nome (`test_*.py` ou `test_*.js`); não precisa mexer nele.
