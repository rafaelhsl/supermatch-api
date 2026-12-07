"""Quando a API responde 429 (passou da cota de pedidos por minuto), o site diz isso com palavras claras, e a busca volta a funcionar na tentativa seguinte.

Rodar com:  python tests/navegador/test_site_limite.py   (precisa do Playwright e do Chromium: veja docs/testes.md)
"""
import asyncio
import json
import sys
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright

from _comum import URL  # noqa: E402  (tests/navegador/_comum.py)

falhas, ok = [], 0


def confere(cond, texto):
    global ok
    if cond:
        ok += 1
    else:
        falhas.append(texto)
    print(("OK    " if cond else "FALHA ") + texto, flush=True)


def opcao(mercado, nome, preco):
    return {"supermercado": mercado, "nome": nome, "preco_varejo": preco, "preco_atacado": preco, "quantidade_atacado": 1, "atualizado_em": "2026-12-07T12:00:00+00:00", "id": f"{mercado}-{nome}", "secao": "Mercearia"}


GRUPOS = [{"produto_base": "Arroz Marca A", "vencedor_preco_baixo": "Apoio Entrega", "opcoes_de_compra": [opcao("Apoio Entrega", "Arroz Marca A", 5.0), opcao("Supernosso", "Arroz Marca A", 5.5)]}]


async def rodar():
    async with async_playwright() as p:
        nav = await p.chromium.launch(headless=True)
        for rotulo, vp, mobile in (("celular", {"width": 390, "height": 800}, True), ("desktop", {"width": 1280, "height": 900}, False)):
            print(f"\n===== {rotulo} =====")
            ctx = await nav.new_context(viewport=vp, locale="pt-BR", timezone_id="America/Sao_Paulo", has_touch=mobile, is_mobile=mobile)
            pg = await ctx.new_page()
            estado = {"modo": "429"}
            pedidos = []
            pg.on("pageerror", lambda e: falhas.append(f"pageerror: {e}"))
            pg.on("console", lambda m: falhas.append(f"console.{m.type}: {m.text}") if m.type == "error" and "Failed to load resource" not in m.text else None)

            async def api(rota):
                u = urlparse(rota.request.url)
                cab = {"access-control-allow-origin": "*"}
                if u.path.endswith("/saude"):
                    return await rota.fulfill(status=200, content_type="application/json", headers=cab, body="{}")
                pedidos.append(parse_qs(u.query).get("item", [""])[0])
                if estado["modo"] == "429":
                    return await rota.fulfill(status=429, content_type="application/json", headers={**cab, "retry-after": "42"}, body=json.dumps({"detail": "Muitos pedidos em pouco tempo. Espere um minuto e tente de novo."}))
                if estado["modo"] == "500":
                    return await rota.fulfill(status=500, content_type="application/json", headers=cab, body="{}")
                await rota.fulfill(status=200, content_type="application/json", headers=cab, body=json.dumps({"status": "sucesso", "cep": "x", "uf": "MG", "item": "arroz", "carrinho_comparativo": GRUPOS}))

            await pg.route("https://supermatch-api.onrender.com/**", api)
            await pg.goto(URL)
            await pg.evaluate("(kv) => { for (const [k, v] of Object.entries(kv)) localStorage.setItem(k, v); }", {"sm_cep": json.dumps("30130010"), "sm_cidade": json.dumps("Belo Horizonte/MG")})
            await pg.reload()
            await pg.wait_for_timeout(700)

            await pg.fill("#campoBusca", "arroz"); await pg.press("#campoBusca", "Enter"); await pg.wait_for_timeout(700)
            texto = " ".join((await pg.locator("#resultados").inner_text()).split())
            confere("Muitas buscas em pouco tempo. Espere um minuto e busque de novo." in texto, f"429: o site diz que foram muitas buscas: {texto[:160]}")
            confere("Confira a conexão" not in texto, "429: não manda a pessoa conferir a conexão (não é a conexão)")
            confere(await pg.query_selector("#tentar") is not None, "429: o botão \"Buscar de novo\" está lá")

            estado["modo"] = "500"
            await pg.click("#tentar"); await pg.wait_for_timeout(700)
            texto = " ".join((await pg.locator("#resultados").inner_text()).split())
            confere("Não deu para consultar os mercados agora. Confira a conexão e busque de novo." in texto and "Muitas buscas" not in texto, f"500: segue a mensagem de sempre: {texto[:160]}")

            estado["modo"] = "ok"
            await pg.click("#tentar"); await pg.wait_for_timeout(700)
            confere(len(await pg.query_selector_all(".produto")) == 1 and "Muitas buscas" not in " ".join((await pg.locator("#resultados").inner_text()).split()), "na tentativa seguinte, com a API liberada, a busca funciona")
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "sem rolagem horizontal")
            await ctx.close()
        await nav.close()


asyncio.run(rodar())
print(f"\nRESUMO: {ok} ok, {len(falhas)} falhas")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
