"""O "Encontrou um erro?": o link do rodapé e a bandeirinha de cada produto abrem uma janela que monta o e-mail da pessoa (o texto dela e o que estava na tela, sem o CEP).

Rodar com:  python tests/navegador/test_site_erro.py   (precisa do Playwright e do Chromium: veja docs/testes.md)

O que se confere, no celular e no desktop, com a API de mentira (o próprio teste responde a /comparar):
- o rodapé tem a frase de independência e o link; o link abre a janela, com o foco no campo de texto, e o foco volta ao link ao fechar;
- cada produto tem a sua bandeirinha (44 px, dentro do cartão, junto do botão do gráfico quando ele existe), com o nome do produto no rótulo;
- com o campo vazio o botão "Abrir meu e-mail" está desligado (aria-disabled), o clique não faz nada e "Copie a mensagem" está desligado;
- ao escrever, o botão liga e o link mailto leva o assunto e o texto: produto, preço de cada mercado, "não vende" e a data dos preços, e NUNCA o CEP nem a cidade;
- o limite de 600 caracteres, o botão de copiar (com e sem permissão da área de transferência), Esc e "Fechar";
- nada de rolagem horizontal, a janela cabe na tela, e nenhum erro no console.
"""
import asyncio
import json
import sys
from urllib.parse import parse_qs, unquote, urlparse

from playwright.async_api import async_playwright

from _comum import SAIDA, URL  # noqa: E402  (tests/navegador/_comum.py)

falhas, ok = [], 0
CEP, CIDADE = "30130010", "Belo Horizonte/MG"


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
    # 1º: com o gráfico (chave_historico) em dois mercados; o Super ABC não vende
    {"produto_base": "Arroz Branco Tipo 1 Camil 5kg", "vencedor_preco_baixo": "Atacadao", "opcoes_de_compra": [
        opcao("Atacadao", "Arroz Branco Tipo 1 Camil 5kg", 24.9, "v:111"), opcao("Apoio Entrega", "Arroz Branco Tipo 1 Camil 5kg", 26.1, "v:222"), opcao("Supernosso", "Arroz Branco Tipo 1 Camil 5kg", 27.5, "v:333")]},
    # 2º: sem gráfico
    {"produto_base": "Feijão Carioca Kicaldo 1kg", "vencedor_preco_baixo": "Apoio Entrega", "opcoes_de_compra": [opcao("Apoio Entrega", "Feijão Carioca Kicaldo 1kg", 7.4), opcao("Supernosso", "Feijão Carioca Kicaldo 1kg", 7.9)]},
]


def decodificar(href):
    """Do link mailto: devolve (endereço, assunto, corpo) como o programa de e-mail os mostra."""
    u = urlparse(href)
    q = parse_qs(u.query, keep_blank_values=True)
    return unquote(u.path), q.get("subject", [""])[0], q.get("body", [""])[0].replace("\r\n", "\n")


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

            # o mailto não pode abrir de verdade (no teste não há programa de e-mail): olha se o clique seria cancelado e cancela sempre
            await pg.evaluate("""() => {
                window.__cliques = [];
                window.addEventListener('click', (ev) => { const a = ev.target.closest && ev.target.closest('#erroEmail'); if (a) { window.__cliques.push({ cancelado: ev.defaultPrevented }); ev.preventDefault(); } });
            }""")
            # a área de transferência: guarda o que o site copiar
            await pg.evaluate("""() => { window.__copiado = null; window.__copiaFalha = false;
                Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t) => { if (window.__copiaFalha) return Promise.reject(new Error('sem permissão')); window.__copiado = t; return Promise.resolve(); } } }); }""")

            # ---- o rodapé ----
            rodape = " ".join((await pg.locator(".rodape-pagina").inner_text()).split())
            confere("A Econolista é independente: não tem ligação com os mercados comparados, e os nomes e as marcas citados pertencem aos seus donos." in rodape, f"o rodapé diz que a Econolista é independente dos mercados: {rodape[:300]}")
            confere(await pg.locator("#abrirErro").is_visible() and (await pg.inner_text("#abrirErro")).strip() == "Encontrou um erro?", "o rodapé tem o link \"Encontrou um erro?\"")
            confere(await pg.locator("#abrirPrivacidade").is_visible(), "o link da privacidade continua no rodapé")
            confere(not await pg.evaluate("document.getElementById('janelaErro').open"), "a janela começa fechada")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "o rodapé não cria rolagem horizontal")

            # ---- a janela aberta pelo rodapé: sem produto ----
            await pg.locator("#abrirErro").scroll_into_view_if_needed()
            await pg.click("#abrirErro"); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.getElementById('janelaErro').open"), "o link do rodapé abre a janela")
            confere(await pg.evaluate("document.activeElement.id") == "erroTexto", "o foco vai para o campo de texto")
            confere(await pg.locator("#erroSobre").is_hidden(), "pelo rodapé não há \"Sobre: produto\"")
            confere(await pg.get_attribute("#erroEmail", "aria-disabled") == "true", "campo vazio: \"Abrir meu e-mail\" está desligado (aria-disabled)")
            confere(await pg.is_disabled("#erroCopiar"), "campo vazio: \"Copie a mensagem\" está desligado")
            confere("Escreva o que está errado" in await pg.inner_text("#erroDica"), "campo vazio: a dica diz o que fazer")
            confere(await pg.get_attribute("#erroTexto", "maxlength") == "600", "o campo aceita até 600 caracteres")
            confere((await pg.inner_text("#erroEndereco")).strip() == "contato@econolista.com.br", "o endereço para o plano B (copiar) aparece na janela")
            await pg.click("#erroEmail", force=True)
            confere(await pg.evaluate("window.__cliques.length") == 1 and await pg.evaluate("window.__cliques[0].cancelado") is True, "clicar no botão desligado não abre o e-mail (o clique é cancelado)")
            await pg.fill("#erroTexto", "ab")
            confere(await pg.get_attribute("#erroEmail", "aria-disabled") == "true", "com 2 letras o botão segue desligado")
            await pg.fill("#erroTexto", "Não consegui abrir o site no meu celular.")
            confere(await pg.get_attribute("#erroEmail", "aria-disabled") == "false" and not await pg.is_disabled("#erroCopiar"), "ao escrever, o botão liga e o de copiar também")
            confere((await pg.inner_text("#erroDica")).strip() == "", "ao escrever, a dica some")
            await pg.click("#erroEmail"); await pg.wait_for_timeout(100)
            confere(await pg.evaluate("window.__cliques.length") == 2 and await pg.evaluate("window.__cliques[1].cancelado") is False, "com texto, o clique segue para o mailto (não é cancelado pelo site)")
            endereco, assunto, corpo = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(endereco == "contato@econolista.com.br", f"o mailto vai para o e-mail do projeto: {endereco}")
            confere(assunto == "Econolista: encontrei um erro", f"assunto sem produto: {assunto}")
            confere(corpo == "Não consegui abrir o site no meu celular.", f"corpo sem produto: só o texto da pessoa: {corpo!r}")
            confere("Nada além do texto que você escrever." in (await pg.text_content("#erroJunto")), "sem produto, \"o que vai junto\" diz que só vai o texto da pessoa")
            await pg.fill("#erroTexto", "")
            confere(await pg.get_attribute("#erroEmail", "aria-disabled") == "true", "apagando o texto, o botão desliga de novo")

            # ---- Esc fecha e o foco volta ao link do rodapé ----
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

            # ---- a janela aberta por um produto: o contexto vai junto, sem o CEP ----
            await pg.locator(".achou-erro").nth(0).scroll_into_view_if_needed()
            await pg.locator(".achou-erro").nth(0).click(); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.getElementById('janelaErro').open") and await pg.evaluate("document.activeElement.id") == "erroTexto", "a bandeirinha abre a janela, com o foco no campo")
            confere(await pg.locator("#erroSobre").is_visible() and "Arroz Branco Tipo 1 Camil 5kg" in await pg.inner_text("#erroProduto"), "a janela diz sobre qual produto é")
            junto = await pg.inner_text("#erroJunto") if await pg.locator("#erroJunto").is_visible() else await pg.text_content("#erroJunto")
            confere("Atacadão: R$ 24,90" in junto and "Apoio Entrega: R$ 26,10" in junto and "Supernosso: R$ 27,50" in junto, f"o que vai junto traz o preço de cada mercado: {junto!r}")
            await pg.fill("#erroTexto", "No site do Atacadão o arroz custa R$ 23,90 & está em promoção #1?")
            endereco, assunto, corpo = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(assunto == "Econolista: erro em Arroz Branco Tipo 1 Camil 5kg", f"assunto com o produto: {assunto}")
            confere(corpo.startswith("No site do Atacadão o arroz custa R$ 23,90 & está em promoção #1?\n\n---\nDados que estavam na tela (sem o seu CEP):\n"), f"o corpo começa com o texto da pessoa (com & e # intactos), o corte e os dados: {corpo[:200]!r}")
            confere("Produto: Arroz Branco Tipo 1 Camil 5kg" in corpo, "o corpo diz o produto")
            confere("Atacadão: R$ 24,90" in corpo and "Apoio Entrega: R$ 26,10" in corpo and "Supernosso: R$ 27,50" in corpo, "o corpo traz o preço de cada mercado")
            confere("Preços de 07/12 às 08:00" in corpo, f"o corpo traz a data dos preços (horário de Brasília): {corpo[-80:]!r}")
            todo = " ".join([assunto, corpo, await pg.get_attribute("#erroEmail", "href"), await pg.text_content("#erroJunto")])
            confere(CEP not in todo and "30130-010" not in todo and "Belo Horizonte" not in todo and "Belo%20Horizonte" not in todo, "o CEP e a cidade NÃO vão na mensagem")
            confere("O seu CEP e a sua cidade não vão" in " ".join((await pg.locator("#janelaErro").text_content()).split()), "a janela avisa que o CEP e a cidade não vão")

            # ---- copiar ----
            await pg.click("#erroCopiar"); await pg.wait_for_timeout(150)
            copiado = await pg.evaluate("window.__copiado")
            confere(copiado is not None and copiado.startswith("Para: contato@econolista.com.br\nAssunto: Econolista: erro em Arroz Branco Tipo 1 Camil 5kg\n\n") and corpo in copiado, f"copiar leva o endereço, o assunto e o corpo: {str(copiado)[:120]!r}")
            confere("Mensagem copiada" in await pg.inner_text("#erroAviso"), "depois de copiar, a janela avisa")
            await pg.evaluate("window.__copiaFalha = true")
            await pg.click("#erroCopiar"); await pg.wait_for_timeout(150)
            confere("Não deu para copiar. Escreva para contato@econolista.com.br." in await pg.inner_text("#erroAviso"), "se a cópia falhar, a janela diz para quem escrever")
            await pg.evaluate("window.__copiaFalha = false")

            # ---- o limite de 600 ----
            await pg.fill("#erroTexto", "x" * 700)
            confere((await pg.inner_text("#erroAviso")).strip() == "", "ao mexer no texto, o aviso de \"não deu para copiar\" (ou de \"copiado\") some: ele já não vale para a mensagem nova")
            confere(len(await pg.input_value("#erroTexto")) == 600, "o campo corta em 600 caracteres")
            _, _, corpo_longo = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(len(corpo_longo) < 1500, f"o e-mail com o texto máximo fica curto: {len(corpo_longo)} caracteres no corpo")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "a janela aberta não cria rolagem horizontal")
            caixa_j = await pg.locator("#janelaErro .janela").bounding_box()
            confere(caixa_j["x"] >= 0 and caixa_j["x"] + caixa_j["width"] <= vp["width"] and caixa_j["y"] >= 0, f"a janela cabe na tela: x={caixa_j['x']:.0f} largura={caixa_j['width']:.0f} de {vp['width']}")
            if rotulo == "celular":
                await pg.screenshot(path=str(SAIDA / "erro-celular.png"))

            # ---- Fechar ----
            await pg.click("#fecharErro"); await pg.wait_for_timeout(200)
            confere(not await pg.evaluate("document.getElementById('janelaErro').open"), "\"Fechar\" fecha a janela")
            confere(await pg.evaluate("document.activeElement.dataset.foco") == "e-0", "ao fechar, o foco volta à bandeirinha do produto")

            # ---- a segunda vez começa limpa, e vale o produto novo ----
            await pg.locator(".achou-erro").nth(1).scroll_into_view_if_needed()
            await pg.locator(".achou-erro").nth(1).click(); await pg.wait_for_timeout(200)
            confere(await pg.input_value("#erroTexto") == "", "ao abrir de novo, o campo vem vazio")
            confere("Feijão Carioca Kicaldo 1kg" in await pg.inner_text("#erroProduto"), "e vale o produto em que a pessoa clicou")
            await pg.fill("#erroTexto", "Faltou o Atacadão.")
            _, assunto2, corpo2 = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(assunto2 == "Econolista: erro em Feijão Carioca Kicaldo 1kg" and "Supernosso: R$ 7,90" in corpo2 and "Arroz" not in corpo2, f"a mensagem do 2º produto não carrega nada do 1º: {assunto2}")
            # com a janela aberta os cartões são redesenhados (acontece quando a lista ou a busca se renova): o botão de antes some da página e o navegador não sabe mais voltar o foco
            # a ele. O site procura o botão novo pelo data-foco.
            antigo = await pg.evaluate("() => { const r = document.getElementById('resultados'); const antes = r.querySelector('[data-foco=\"e-1\"]'); r.innerHTML = r.innerHTML; return !!antes && !antes.isConnected; }")
            confere(antigo is True and await pg.locator('[data-foco="e-1"]').count() == 1, "(preparo) o cartão foi redesenhado com a janela aberta: o botão de antes saiu da página e há um novo")
            await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
            confere(await pg.evaluate("document.activeElement.dataset.foco") == "e-1", "Esc devolve o foco à bandeirinha do 2º produto, mesmo com o cartão redesenhado")

            # ---- o rodapé depois de um produto não herda o produto de antes ----
            await pg.locator("#abrirErro").scroll_into_view_if_needed()
            await pg.click("#abrirErro"); await pg.wait_for_timeout(200)
            confere(await pg.locator("#erroSobre").is_hidden(), "o link do rodapé, depois de um produto, não traz o \"Sobre:\" do produto de antes")
            await pg.fill("#erroTexto", "Outra coisa, sem relação com produto.")
            _, assunto3, corpo3 = decodificar(await pg.get_attribute("#erroEmail", "href"))
            confere(assunto3 == "Econolista: encontrei um erro" and corpo3 == "Outra coisa, sem relação com produto.", f"e o e-mail dele não leva nada do produto de antes: {assunto3!r} {corpo3!r}")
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
