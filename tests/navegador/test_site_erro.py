"""O "Encontrou um erro?": o link do rodapé e a bandeirinha de cada produto abrem uma janela. A do produto mostra os "Detalhes do produto" (produto, preço de cada mercado e a data
dos preços) para a pessoa copiar e colar no e-mail dela; a do rodapé traz só a frase "Conte o que viu de errado..." e o e-mail. Não há caixa de texto, o site não envia nada
e o CEP e a cidade nunca entram.

Rodar com:  python tests/navegador/test_site_erro.py   (precisa do Playwright e do Chromium: veja docs/testes.md)

O que se confere, no celular e no desktop, com a API de mentira (o próprio teste responde a /comparar):
- o rodapé tem a frase de independência e o link; o link abre a janela do rodapé (só a frase e o e-mail, sem detalhes, sem botão de copiar) e o foco volta ao link ao fechar;
- cada produto tem a sua bandeirinha (44 px, dentro do cartão, junto do botão do gráfico quando ele existe), com o nome do produto no rótulo;
- a bandeirinha abre os "Detalhes do produto" com o preço de cada mercado, "não vende" e a data dos preços, e NUNCA o CEP nem a cidade; a janela não fala de CEP, cidade nem aparelho;
- "Copiar detalhes" leva à área de transferência exatamente o que a janela mostra (com e sem permissão), e o aviso aparece e some;
- o e-mail é um link comum (mailto:) com o assunto; Esc e "Fechar" fecham e o foco volta ao botão de origem, inclusive se o cartão foi redesenhado;
- nada de rolagem horizontal, a janela cabe na tela, nenhum pedido para fora da API e nenhum erro no console.
"""
import asyncio
import json
import sys
from urllib.parse import parse_qs, unquote, urlparse

from playwright.async_api import async_playwright

from _comum import SAIDA, URL  # noqa: E402  (tests/navegador/_comum.py)

falhas, ok = [], 0
CEP, CIDADE = "30130010", "Belo Horizonte/MG"
FRASE = "Conte o que viu de errado: um preço diferente do site do mercado, produtos misturados, uma tela que não funciona."
DETALHES_1 = "Produto: Arroz Branco Tipo 1 Camil 5kg\nApoio Entrega: R$ 26,10\nAtacadão: R$ 24,90\nSupernosso: R$ 27,50\nSuper ABC: não vende\nPreços de 07/12 às 08:00"
DETALHES_2 = "Produto: Feijão Carioca Kicaldo 1kg\nApoio Entrega: R$ 7,40\nAtacadão: não vende\nSupernosso: R$ 7,90\nSuper ABC: não vende\nPreços de 07/12 às 08:00"


def confere(cond, texto):
    global ok
    if cond:
        ok += 1
    else:
        falhas.append(texto)
    print(("OK    " if cond else "FALHA ") + texto, flush=True)


def opcao(mercado, nome, preco, chave=None):
    o = {"supermercado": mercado, "nome": nome, "preco_varejo": preco, "preco_atacado": preco, "quantidade_atacado": 1, "atualizado_em": "2026-12-07T11:00:00+00:00", "id": f"{mercado}-{nome}", "secao": "Mercearia"}
    if chave:
        o["chave_historico"] = chave
    return o


GRUPOS = [
    # 1º: com o gráfico (chave_historico) em três mercados; o Super ABC não vende
    {"produto_base": "Arroz Branco Tipo 1 Camil 5kg", "vencedor_preco_baixo": "Atacadao", "opcoes_de_compra": [
        opcao("Atacadao", "Arroz Branco Tipo 1 Camil 5kg", 24.9, "v:111"), opcao("Apoio Entrega", "Arroz Branco Tipo 1 Camil 5kg", 26.1, "v:222"), opcao("Supernosso", "Arroz Branco Tipo 1 Camil 5kg", 27.5, "v:333")]},
    # 2º: sem gráfico
    {"produto_base": "Feijão Carioca Kicaldo 1kg", "vencedor_preco_baixo": "Apoio Entrega", "opcoes_de_compra": [opcao("Apoio Entrega", "Feijão Carioca Kicaldo 1kg", 7.4), opcao("Supernosso", "Feijão Carioca Kicaldo 1kg", 7.9)]},
]


def decodificar(href):
    """Do link mailto: devolve (endereço, assunto, corpo) como o programa de e-mail os mostra."""
    u = urlparse(href)
    q = parse_qs(u.query, keep_blank_values=True)
    return unquote(u.path), q.get("subject", [""])[0], q.get("body", [None])[0]


def limpo(texto):
    return " ".join(texto.split())


async def rodar():
    async with async_playwright() as p:
        nav = await p.chromium.launch(headless=True)
        for rotulo, vp, mobile in (("celular", {"width": 390, "height": 800}, True), ("desktop", {"width": 1280, "height": 900}, False)):
            print(f"\n===== {rotulo} =====")
            ctx = await nav.new_context(viewport=vp, locale="pt-BR", timezone_id="America/Sao_Paulo", has_touch=mobile, is_mobile=mobile)
            pg = await ctx.new_page()
            pg.on("pageerror", lambda e: falhas.append(f"pageerror: {e}"))
            pg.on("console", lambda m: falhas.append(f"console.{m.type}: {m.text}") if m.type == "error" and "Failed to load resource" not in m.text else None)
            saidas = []                                                   # tudo o que o site pediu para fora do próprio endereço
            base = URL.rsplit("/", 1)[0]
            pg.on("request", lambda r: saidas.append(r.url) if not r.url.startswith(base) and not r.url.startswith("data:") and not r.url.startswith("blob:") else None)

            async def api(rota):
                u = urlparse(rota.request.url)
                cab = {"access-control-allow-origin": "*"}
                if u.path.endswith("/saude"):
                    return await rota.fulfill(status=200, content_type="application/json", headers=cab, body="{}")
                if u.path.endswith("/historico"):
                    return await rota.fulfill(status=200, content_type="application/json", headers=cab, body=json.dumps({"status": "sucesso", "series": []}))
                await rota.fulfill(status=200, content_type="application/json", headers=cab, body=json.dumps({"status": "sucesso", "cep": "x", "uf": "MG", "item": "arroz", "carrinho_comparativo": GRUPOS}))

            await pg.route("https://supermatch-api.onrender.com/**", api)
            await pg.goto(URL)
            await pg.evaluate("(kv) => { for (const [k, v] of Object.entries(kv)) localStorage.setItem(k, v); }", {"sm_cep": json.dumps(CEP), "sm_cidade": json.dumps(CIDADE)})
            await pg.reload()
            await pg.wait_for_timeout(700)

            # a área de transferência: guarda o que o site copiar (e deixa recusar, para o aviso de falha)
            await pg.evaluate("""() => { window.__copiado = null; window.__copiaFalha = false;
                Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t) => { if (window.__copiaFalha) return Promise.reject(new Error('sem permissão')); window.__copiado = t; return Promise.resolve(); } } }); }""")
            # o link de e-mail não pode abrir de verdade (no teste não há programa de e-mail): vê se o site cancelaria o clique e cancela sempre
            await pg.evaluate("""() => {
                window.__cliques = [];
                window.addEventListener('click', (ev) => { const a = ev.target.closest && ev.target.closest('#erroEmail'); if (a) { window.__cliques.push({ cancelado: ev.defaultPrevented }); ev.preventDefault(); } });
            }""")

            # ---- o rodapé ----
            rodape = limpo(await pg.locator(".rodape-pagina").inner_text())
            confere("A Econolista é independente: não tem ligação com os mercados comparados, e os nomes e as marcas citados pertencem aos seus donos." in rodape, f"o rodapé diz que a Econolista é independente dos mercados: {rodape[:300]}")
            confere(await pg.locator("#abrirErro").is_visible() and (await pg.inner_text("#abrirErro")).strip() == "Encontrou um erro?", "o rodapé tem o link \"Encontrou um erro?\"")
            confere(await pg.locator("#abrirPrivacidade").is_visible(), "o link da privacidade continua no rodapé")
            confere(not await pg.evaluate("document.getElementById('janelaErro').open"), "a janela começa fechada")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "o rodapé não cria rolagem horizontal")

            # ---- a janela aberta pelo rodapé: só a frase e o e-mail ----
            await pg.locator("#abrirErro").scroll_into_view_if_needed()
            await pg.click("#abrirErro"); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.getElementById('janelaErro').open"), "o link do rodapé abre a janela")
            texto = limpo(await pg.locator("#janelaErro").inner_text())
            confere(FRASE in texto and texto.endswith("Escreva para contato@econolista.com.br. Fechar"), f"a janela do rodapé traz a frase e o e-mail, e mais nada: {texto!r}")
            confere(await pg.locator("#janelaErro textarea, #janelaErro input, #janelaErro form").count() == 0, "não há caixa de texto nem formulário na janela")
            confere(await pg.locator("#erroDetalhes").is_hidden() and await pg.locator("#erroCopiar").is_hidden() and await pg.locator("#erroAviso").is_hidden(), "pelo rodapé não há \"Detalhes do produto\", botão de copiar nem aviso")
            confere(await pg.locator("#erroIntroProduto").is_hidden(), "pelo rodapé não aparece o texto do produto")
            confere(not any(w in texto.lower() for w in ("cep", "cidade", "aparelho")), "a janela não fala de CEP, cidade nem de dados do aparelho")
            confere((await pg.inner_text("#erroEmail")).strip() == "contato@econolista.com.br", "o e-mail aparece escrito na janela")
            endereco, assunto, corpo = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(endereco == "contato@econolista.com.br" and assunto == "Econolista: encontrei um erro" and corpo is None, f"o link abre o e-mail para {endereco} com o assunto {assunto!r} e sem corpo")
            confere(await pg.evaluate("document.activeElement.id") == "fecharErro", "o foco vai para o botão Fechar")
            await pg.click("#erroEmail"); await pg.wait_for_timeout(100)
            confere(await pg.evaluate("window.__cliques.length") == 1 and await pg.evaluate("window.__cliques[0].cancelado") is False, "o clique no e-mail segue para o mailto (o site não o cancela)")
            await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
            confere(not await pg.evaluate("document.getElementById('janelaErro').open"), "Esc fecha a janela")
            confere(await pg.evaluate("document.activeElement.id") == "abrirErro", "ao fechar, o foco volta ao link do rodapé")

            # ---- os cartões ----
            await pg.fill("#campoBusca", "arroz"); await pg.press("#campoBusca", "Enter"); await pg.wait_for_timeout(900)
            cartoes = await pg.locator(".produto").count()
            bandeiras = await pg.locator(".produto .achou-erro").count()
            confere(cartoes == 2 and bandeiras == cartoes, f"cada produto tem a sua bandeirinha: {bandeiras} bandeiras em {cartoes} cartões")
            rot = await pg.locator(".achou-erro").nth(0).get_attribute("aria-label")
            confere(rot is not None and rot.startswith("Encontrou um erro em ") and "Arroz" in rot, f"a bandeirinha diz qual produto: {rot}")
            caixa = await pg.locator(".achou-erro").nth(0).bounding_box()
            cartao = await pg.locator(".produto").nth(0).bounding_box()
            confere(caixa["width"] >= 44 and caixa["height"] >= 44, f"a bandeirinha tem pelo menos 44 px (alvo de toque): {caixa['width']:.0f}×{caixa['height']:.0f}")
            confere(caixa["x"] >= cartao["x"] and caixa["x"] + caixa["width"] <= cartao["x"] + cartao["width"] + 0.5, "a bandeirinha cabe dentro do cartão, sem passar da borda direita")
            confere(caixa["x"] + caixa["width"] > cartao["x"] + cartao["width"] - 40, "a bandeirinha fica no canto direito do cartão")
            hist = await pg.locator(".produto").nth(0).locator("[data-historico]").count()
            confere(hist == 1, "o 1º produto tem o botão do gráfico")
            if hist:
                caixa_h = await pg.locator(".produto").nth(0).locator("[data-historico]").bounding_box()
                confere(abs((caixa_h["y"] + caixa_h["height"] / 2) - (caixa["y"] + caixa["height"] / 2)) < 6, "o botão do gráfico e a bandeirinha ficam na mesma linha")
            confere(await pg.locator(".produto").nth(1).locator("[data-historico]").count() == 0, "o 2º produto não tem gráfico (e mesmo assim tem a bandeirinha)")
            caixa2 = await pg.locator(".achou-erro").nth(1).bounding_box()
            cartao2 = await pg.locator(".produto").nth(1).bounding_box()
            confere(caixa2["x"] + caixa2["width"] > cartao2["x"] + cartao2["width"] - 40, "sem o gráfico, a bandeirinha continua no canto direito")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "os cartões com a bandeirinha não criam rolagem horizontal")

            # ---- a janela aberta por um produto: os detalhes, para copiar ----
            await pg.locator(".achou-erro").nth(0).scroll_into_view_if_needed()
            await pg.locator(".achou-erro").nth(0).click(); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.getElementById('janelaErro').open"), "a bandeirinha abre a janela")
            confere(await pg.locator("#erroDetalhes h3").is_visible() and (await pg.inner_text("#erroDetalhes h3")).strip() == "Detalhes do produto", "a janela tem o título \"Detalhes do produto\"")
            confere(await pg.locator("#erroDetalhes").is_visible() and await pg.locator("#erroCopiar").is_visible(), "os detalhes e o botão \"Copiar detalhes\" aparecem sem precisar abrir nada")
            confere((await pg.inner_text("#erroCopiar")).strip() == "Copiar detalhes", "o botão se chama \"Copiar detalhes\"")
            detalhes = (await pg.inner_text("#erroJunto")).strip()
            confere(detalhes == DETALHES_1, f"os detalhes: produto, preço de cada mercado e a data dos preços (horário de Brasília): {detalhes!r}")
            confere(await pg.locator("#erroIntroProduto").is_visible() and await pg.locator("#erroIntroGeral").is_hidden(), "a janela do produto traz o texto do produto, não o do rodapé")
            confere("Copie os detalhes do produto, cole num e-mail e conte o que viu de errado." in limpo(await pg.inner_text("#erroIntroProduto")), "o texto diz para copiar os detalhes, colar num e-mail e contar o que viu")
            confere(limpo(await pg.inner_text(".erro-envie")) == "Depois, envie para contato@econolista.com.br.", f"e diz para onde enviar: {limpo(await pg.inner_text('.erro-envie'))!r}")
            confere(await pg.evaluate("document.activeElement.id") == "erroCopiar", "o foco vai para \"Copiar detalhes\"")
            confere(await pg.locator("#janelaErro textarea, #janelaErro input, #janelaErro form").count() == 0, "também não há caixa de texto na janela do produto")
            tudo = limpo(await pg.locator("#janelaErro").inner_text()) + " " + await pg.get_attribute("#erroEmail", "href")
            confere(CEP not in tudo and "30130-010" not in tudo and "Belo Horizonte" not in tudo and "Belo%20Horizonte" not in tudo, "o CEP e a cidade NÃO aparecem na janela nem no e-mail")
            texto_do_produto = limpo(await pg.locator("#janelaErro").inner_text()).lower()
            confere(not any(w in texto_do_produto for w in ("cep", "cidade", "aparelho")), "a janela não fala de CEP, cidade nem de dados do aparelho")
            confere(await pg.evaluate("getComputedStyle(document.getElementById('erroJunto')).userSelect") == "text", "os detalhes podem ser selecionados (plano B se a cópia for recusada)")
            endereco, assunto, corpo = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(endereco == "contato@econolista.com.br" and assunto == "Econolista: erro em Arroz Branco Tipo 1 Camil 5kg" and corpo is None, f"o link do e-mail leva o endereço e o assunto com o produto: {assunto!r}")
            confere(await pg.locator("#erroAviso").is_hidden(), "antes de copiar não há aviso")

            # ---- copiar ----
            await pg.click("#erroCopiar"); await pg.wait_for_timeout(150)
            confere(await pg.evaluate("window.__copiado") == DETALHES_1, f"copiar leva exatamente o que a janela mostra: {await pg.evaluate('window.__copiado')!r}")
            confere(await pg.locator("#erroAviso").is_visible() and (await pg.inner_text("#erroAviso")).strip() == "Detalhes copiados. Cole no seu e-mail.", "depois de copiar, a janela avisa")
            await pg.evaluate("window.__copiaFalha = true")
            await pg.click("#erroCopiar"); await pg.wait_for_timeout(150)
            confere((await pg.inner_text("#erroAviso")).strip() == "Não deu para copiar. Selecione o texto acima, copie e cole no e-mail.", "se a cópia falhar, a janela diz para selecionar o texto")
            await pg.evaluate("window.__copiaFalha = false")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "a janela aberta não cria rolagem horizontal")
            caixa_j = await pg.locator("#janelaErro .janela").bounding_box()
            confere(caixa_j["x"] >= 0 and caixa_j["x"] + caixa_j["width"] <= vp["width"] and caixa_j["y"] >= 0 and caixa_j["y"] + caixa_j["height"] <= vp["height"], f"a janela cabe na tela: x={caixa_j['x']:.0f} y={caixa_j['y']:.0f} {caixa_j['width']:.0f}×{caixa_j['height']:.0f} em {vp['width']}×{vp['height']}")
            await pg.screenshot(path=str(SAIDA / f"erro-{rotulo}.png"))

            # ---- Fechar, e o aviso não sobra para a próxima vez ----
            await pg.click("#fecharErro"); await pg.wait_for_timeout(200)
            confere(not await pg.evaluate("document.getElementById('janelaErro').open"), "\"Fechar\" fecha a janela")
            confere(await pg.evaluate("document.activeElement.dataset.foco") == "e-0", "ao fechar, o foco volta à bandeirinha do produto")
            await pg.locator(".achou-erro").nth(0).click(); await pg.wait_for_timeout(200)
            confere(await pg.locator("#erroAviso").is_hidden() and (await pg.inner_text("#erroAviso")).strip() == "", "ao abrir de novo, o aviso de antes não está lá")
            await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)

            # ---- o segundo produto: os detalhes são os dele, nada do primeiro ----
            await pg.locator(".achou-erro").nth(1).scroll_into_view_if_needed()
            await pg.locator(".achou-erro").nth(1).click(); await pg.wait_for_timeout(200)
            detalhes2 = (await pg.inner_text("#erroJunto")).strip()
            confere(detalhes2 == DETALHES_2 and "Arroz" not in detalhes2, f"os detalhes do 2º produto não carregam nada do 1º: {detalhes2!r}")
            _, assunto2, _ = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(assunto2 == "Econolista: erro em Feijão Carioca Kicaldo 1kg", f"o assunto também é o do 2º produto: {assunto2!r}")
            await pg.click("#erroCopiar"); await pg.wait_for_timeout(150)
            confere(await pg.evaluate("window.__copiado") == DETALHES_2, "e copiar leva os detalhes do 2º produto")
            # com a janela aberta os cartões são redesenhados (acontece quando a lista ou a busca se renova): o botão de antes some da página e o navegador não sabe mais voltar o foco
            # a ele. O site procura o botão novo pelo data-foco.
            antigo = await pg.evaluate("() => { const r = document.getElementById('resultados'); const antes = r.querySelector('[data-foco=\"e-1\"]'); r.innerHTML = r.innerHTML; return !!antes && !antes.isConnected; }")
            confere(antigo is True and await pg.locator('[data-foco="e-1"]').count() == 1, "(preparo) o cartão foi redesenhado com a janela aberta: o botão de antes saiu da página e há um novo")
            await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.activeElement.dataset.foco") == "e-1", "Esc devolve o foco à bandeirinha do 2º produto, mesmo com o cartão redesenhado")

            # ---- o rodapé depois de um produto não herda o produto de antes ----
            await pg.locator("#abrirErro").scroll_into_view_if_needed()
            await pg.click("#abrirErro"); await pg.wait_for_timeout(200)
            texto3 = limpo(await pg.locator("#janelaErro").inner_text())
            confere(FRASE in texto3 and await pg.locator("#erroDetalhes").is_hidden() and await pg.locator("#erroCopiar").is_hidden() and "Feijão" not in texto3, "o link do rodapé, depois de um produto, abre a janela do rodapé, sem nada do produto de antes")
            _, assunto3, corpo3 = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(assunto3 == "Econolista: encontrei um erro" and corpo3 is None, f"e o e-mail dele é o geral: {assunto3!r}")
            await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.activeElement.id") == "abrirErro", "e o foco volta ao link do rodapé")

            externos = [s for s in saidas if not s.startswith("https://supermatch-api.onrender.com/")]
            confere(not externos, f"o site não pediu nada para fora do próprio endereço, além da API dele: {externos}")
            await ctx.close()
        await nav.close()


asyncio.run(rodar())
print(f"\nRESUMO: {ok} ok, {len(falhas)} falhas")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
