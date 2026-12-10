# Econolista

**Onde a sua compra sai mais barata?** A Econolista compara a sua lista de compras em quatro supermercados com compra online e entrega em Belo Horizonte e região metropolitana: **Atacadão, Supernosso, Super ABC e Apoio Entrega**.

**Site:** <https://econolista.com.br/> · [![Testes](https://github.com/rafaelhsl/supermatch-api/actions/workflows/testes.yml/badge.svg)](https://github.com/rafaelhsl/supermatch-api/actions/workflows/testes.yml)

A pessoa informa o CEP, busca os produtos, monta a lista e vê **o total em cada mercado**, quais itens cada um não tem e onde a compra fica mais barata.

## O que o site faz

- **Lista de compras com cupom por mercado:** o total em cada barraca, o mais barato destacado e o que falta em cada uma.
- **Produto exato ou equivalente:** o mesmo produto em mercados diferentes (pelo código de barras) ou "qualquer marca" do mesmo tipo e tamanho (65 famílias, como arroz, leite, óleo, fralda, banana), sempre na dúvida **não junta**.
- **Filtros da busca:** marcar "Hortifrúti" (ou Mercearia, Limpeza...) deixa só os produtos daquela categoria, e "Vendido em" deixa só o que o mercado marcado vende, com o preço dos outros ao lado ([`docs/site.md`](docs/site.md#filtros-da-busca-categoria-e-mercado)).
- **Hortifrúti por quilo:** frutas, verduras e legumes com o preço do quilo ("R$ 3,79/kg") e a lista em quilos.
- **Selo "caiu X% em 7 dias"** a partir do histórico de preços, e **aviso de preço velho** quando uma coleta não veio.
- **"Encontrou um erro?"**: um link no rodapé e uma bandeirinha em cada produto. A bandeirinha mostra os detalhes do produto (preços e data que a pessoa viu; nunca o CEP) para copiar e mandar por e-mail. Sem formulário, sem caixa de texto e sem servidor: [`docs/site.md`](docs/site.md#encontrou-um-erro-o-canal-para-avisar-de-um-preço-ou-de-um-erro).
- **Só os mercados que entregam na cidade** da pessoa; avisa quando entregam só em parte dela.
- **Privacidade:** sem cadastro, anúncios nem rastreadores; as fontes são hospedadas no próprio site. O uso é medido só em somas por dia, sem identificar ninguém ([`docs/uso_do_site.md`](docs/uso_do_site.md)). Veja [`docs/privacidade.md`](docs/privacidade.md).
- **Segurança do site:** cabeçalhos que fazem o navegador cumprir a promessa de privacidade (o site só fala com a nossa API, a BrasilAPI e o ViaCEP; nada de fora roda): [`docs/seguranca.md`](docs/seguranca.md). A API limita os pedidos por visitante e o custo de cada busca ([`docs/seguranca_da_api.md`](docs/seguranca_da_api.md)).
- **Conferência da carga:** antes de gravar cada mercado, a carga compara a coleta com a de ontem e **não grava** o mercado cujos preços ou itens mudaram de forma absurda (como o erro de unidade do Atacadão em 25/11/2026); limites medidos no histórico real: [`docs/carga_diaria.md`](docs/carga_diaria.md#conferência-de-sanidade-a-coleta-veio-mas-veio-certa).
- **Backup do histórico de preços:** toda semana o GitHub guarda uma cópia de `catalogo`, `precos` e `coletas` (o Supabase gratuito não faz backup), conferida linha a linha, e a restauração foi ensaiada num Postgres de verdade: [`docs/backup.md`](docs/backup.md).
- **Nome e domínio:** Econolista, `econolista.com.br` (registrado em 27/11/2026). Veja [`docs/nome_e_dominio.md`](docs/nome_e_dominio.md).

## Como funciona

```
Apoio, Atacadão, Supernosso (API pública de catálogo)  ─┐
                                                         ├─►  carga diária  ─►  Supabase  ─►  API (FastAPI)  ─►  site
Super ABC (API pública da loja, VIP Commerce)          ─┘   (GitHub Actions,   (produtos +    (Render)         (Netlify,
                                                             07:30 de Brasília)  histórico)                      1 arquivo HTML)
```

- **Coleta** ([`coletor_vtex.py`](coletor_vtex.py) e [`coletor_vip.py`](coletor_vip.py), o do Super ABC): 138 termos (100 de prateleira, 28 de hortifrúti e 10 de carnes e queijos a peso), até 100 produtos por termo e mercado, cerca de 9,5 mil produtos por dia (9.591 na carga de 26/11/2026, a primeira com os 138 termos). Falha de um mercado não apaga os dados dele: ficam os do dia anterior ([`docs/carga_diaria.md`](docs/carga_diaria.md), [`docs/robos.md`](docs/robos.md)).
- **Banco** (Supabase): a foto do dia (`produtos`), o histórico de preços desde 04/11/2026 e as somas diárias da medição de uso (`uso_diario`) ([`docs/banco_de_dados.md`](docs/banco_de_dados.md), [`docs/historico_de_precos.md`](docs/historico_de_precos.md), [`docs/uso_do_site.md`](docs/uso_do_site.md)).
- **API** ([`api_supabase.py`](api_supabase.py)): busca no catálogo em memória, agrupa o mesmo produto de mercados diferentes ([`Comparador_inteligente.py`](Comparador_inteligente.py)) e calcula as famílias de equivalência ([`equivalencia.py`](equivalencia.py)). `GET /comparar?cep=&item=`, `GET /historico?chaves=` e `GET /saude`.
- **Site** ([`site/index.html`](site/index.html)): um arquivo só, sem biblioteca e sem etapa de montagem. As regras do navegador estão em blocos puros, testados em Node ([`docs/site.md`](docs/site.md)). A publicação no Netlify gasta créditos a cada mudança no site: [`docs/netlify.md`](docs/netlify.md). Licença do código (decidido: sem licença) e domínio próprio: [`docs/licenca_e_dominio.md`](docs/licenca_e_dominio.md); nome e domínio: [`docs/nome_e_dominio.md`](docs/nome_e_dominio.md).

## Rodando os testes

Os testes não usam rede, banco nem segredo: as APIs e os bancos são de mentira.

```
pip install -r requirements.txt
python tests/test_carga.py                 # um arquivo por vez (cada um se roda sozinho)
node tests/test_queda.js
playwright install chromium                # só para os testes de navegador
python tests/navegador/test_site_hortifruti.py
```

Todos de uma vez, o que o CI faz em cada PR, e como escrever um teste novo: [`docs/testes.md`](docs/testes.md). A `main` só recebe PR com as quatro verificações verdes (Python 3.11, Python do Render, Node 24 e Navegador).

## Pastas

| Pasta | O que tem |
|---|---|
| `site/` | o site publicado (`index.html`, `fonts/`, `og.png`) |
| `dados/` | as listas de produtos da carga, a tabela de entrega por cidade e os lembretes |
| `docs/` | a documentação de cada parte (comece por [`docs/site.md`](docs/site.md) e [`docs/carga_diaria.md`](docs/carga_diaria.md)) |
| `docs/sql/` | os scripts SQL do Supabase (só aditivos e que podem repetir; tabela nova com RLS e função nova fechada à chave pública) |
| `tests/` | os testes: Python, Node e `navegador/` (Playwright) |
| `.github/workflows/` | a carga diária, os testes e os lembretes por data |

## Mantido por

Rafael Lima. Dúvidas sobre os dados de quem usa o site: o contato está no aviso de privacidade, no rodapé do próprio site.
