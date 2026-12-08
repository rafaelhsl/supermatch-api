# A API no Render

A API (`api_supabase.py`) roda no Render, no plano gratuito, em https://supermatch-api.onrender.com. Quase tudo se configura no painel do Render (o serviço `supermatch-api`); esta página guarda o que está lá, para não depender da memória de ninguém.

| Ajuste | Valor | Onde |
|---|---|---|
| Repositório e branch | `rafaelhsl/supermatch-api`, branch `main`. Cada merge na `main` publica sozinho | Settings → Build & Deploy |
| Build command | `pip install -r requirements-api.txt` | Settings → Build & Deploy |
| Start command | `uvicorn api_supabase:app --host 0.0.0.0 --port $PORT` | Settings → Build & Deploy |
| `SUPABASE_KEY` | a chave secreta do Supabase (a mesma do segredo `SUPABASE_KEY` do GitHub) | Environment |
| `LIMITE_DE_BUSCAS_POR_MINUTO` e `LIMITE_DE_HISTORICOS_POR_MINUTO` | **opcionais**: a cota de pedidos por visitante (padrão 240 e 120; `0` desliga). Só se mexe se o limite barrar gente de verdade ou não bastar contra um robô: [`seguranca_da_api.md`](seguranca_da_api.md) | Environment |
| Versão do Python | `3.14.3`, fixada pelo arquivo `.python-version` do repositório | no repositório |
| Versões das bibliotecas | fixas, uma a uma, no `requirements-api.txt` (veja "Versões das bibliotecas", abaixo) | no repositório |
| Health Check Path | `/saude` | Settings (procure o campo "Health Check Path"; o nome do menu pode mudar) |
| Plano | gratuito: dorme após 15 minutos sem uso (veja `banco_de_dados.md`, "Manter o servidor acordado") | |

## Por que dois arquivos de bibliotecas

- `requirements-api.txt`: só o que a API importa (FastAPI, Uvicorn, Supabase, TheFuzz) e o que elas trazem, tudo com a versão exata. É o que o Render instala.
- `requirements.txt`: tudo, ou seja, o da API mais o Playwright dos robôs. É o que a carga diária do GitHub instala.

Antes de separar, o Render instalava o Playwright (53 MB) e ainda baixava o Node.js 26 só por causa dele, sem a API usar nenhum dos dois. `tests/test_requirements.py` falha se alguém passar a importar na API um pacote que falta no `requirements-api.txt` (o deploy quebraria só no Render) ou se o Playwright entrar na API.

## Versão do Python

Sem o `.python-version`, o Render usa a versão mais nova que ele oferece, e ela muda sozinha (já era a 3.14.3 quando fixamos). O arquivo congela a que foi testada em produção. Para atualizar: troque o número no arquivo, abra um PR e confira o deploy. A carga do GitHub usa a 3.11 (`.github/workflows/main.yml`), que é outra coisa.

## Versões das bibliotecas

Desde 08/12/2026 o `requirements-api.txt` lista **todas as bibliotecas com versão exata** (`fastapi==0.165.2`...): as quatro que a API importa e as 34 que elas trazem. Antes, cada publicação do Render instalava "a versão mais nova do dia": uma biblioteca que lançasse uma versão com mudança incompatível podia quebrar o build (a versão anterior fica no ar) ou, pior, mudar o comportamento da API sem ninguém ter mexido no código. Agora o que o Render instala é o que o CI testou. A carga diária e o backup do histórico instalam o mesmo arquivo, então usam as mesmas versões.

As versões são as que o `pip` escolhia em 08/12/2026, e funcionam em **Python 3.11 (a carga) e 3.14 (o Render)**: as duas resolviam para as mesmas 38. Rodar toda a suíte com elas, num ambiente limpo, passou. O `pip-audit` não achou vulnerabilidade conhecida em nenhuma. O Playwright, dos robôs, **não** está fixado (fica só no `requirements.txt`).

**O custo:** nenhuma correção de segurança chega sozinha; alguém precisa atualizar a lista. Vale fazer de vez em quando e sempre que o aviso de uma biblioteca aparecer. Para atualizar:

1. Num ambiente limpo (`python -m venv novo`), instale só as quatro: `pip install fastapi uvicorn supabase thefuzz`.
2. Rode `pip freeze` e passe as versões para o `requirements-api.txt`, no mesmo formato `pacote==versão` (as quatro em cima, o resto embaixo). Tire o `pip` da lista, e o `colorama` se aparecer (só o Windows traz).
3. Abra um PR. O CI instala o arquivo em Python 3.11 e 3.14 e roda todos os testes; `tests/test_requirements.py` falha se alguma linha ficou sem `==` ou se uma dependência foi esquecida (o `pip` instalaria essa na versão mais nova, e a fixação teria um furo).
4. Depois do merge, confira o deploy do Render (aba Logs) e a API (`/saude` e uma busca).

Para ver se alguma versão fixada tem vulnerabilidade conhecida: `pip install pip-audit` e `pip-audit -r requirements-api.txt --no-deps --disable-pip`.

## Se o deploy falhar

O Render mantém a versão anterior no ar até a nova subir, então um build quebrado não derruba a API. Abra a aba Logs do deploy: erro de `pip` quase sempre é uma biblioteca nova que faltou no `requirements-api.txt`.
