"""Filtro de categoria: teste de ponta a ponta no navegador, com uma API falsa (docs/site.md, "Filtro de categoria").

Rodar com:  python tests/navegador/test_site_secoes.py   (precisa do Playwright e do Chromium: veja docs/testes.md)

O exemplo do pedido: a pessoa busca "tomate" e vêm também o extrato e o molho; marca "Hortifrúti" e fica só com o tomate.
"""
import asyncio
import json
import sys
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright

from _comum import SAIDA, URL  # noqa: E402  (tests/navegador/_comum.py)

falhas, ok = [], 0


def confere(cond, texto):
    global ok
    if cond:
        ok += 1
    else:
        falhas.append(texto)
    print(("OK    " if cond else "FALHA ") + texto, flush=True)


def opcao(mercado, nome, preco, secao, chave=None, rotulo=None, unidade="un", so_cita=False):
    o = {"supermercado": mercado, "nome": nome, "preco_varejo": preco, "preco_atacado": preco, "quantidade_atacado": 1, "atualizado_em": "2026-12-02T12:00:00+00:00", "id": f"{mercado}-{nome}", "unidade": unidade}
    if secao is not None:
        o["secao"] = secao
    if chave:
        o["chave_equivalencia"], o["rotulo_equivalencia"] = chave, rotulo
    if so_cita:
        o["so_cita"] = True
    return o


def grupo(nome, *opcoes):
    return {"produto_base": nome, "vencedor_preco_baixo": opcoes[0]["supermercado"], "opcoes_de_compra": list(opcoes)}


H = "Hortifrúti"
TOMATE = grupo("Tomate Italiano Quilo", opcao("Atacadao", "Tomate Italiano Quilo", 17.9, H, "hortifruti|tomate|italiano|1000g", "Tomate italiano, 1 kg", "kg"), opcao("Supernosso", "Tomate Italiano 500g", 22.0, H, "hortifruti|tomate|italiano|1000g", "Tomate italiano, 1 kg", "kg"))
CEREJA = grupo("Tomate Cereja 300g", opcao("Supernosso", "Tomate Cereja 300g", 7.99, H, "hortifruti|tomate|cereja|300g", "Tomate cereja, 300 g"))
EXTRATO = grupo("Extrato de Tomate Elefante 300g", opcao("Super ABC", "Extrato de Tomate Elefante 300g", 7.29, "Mercearia", "extrato|300g", "Extrato de tomate, 300 g"),
                opcao("Atacadao", "Extrato de Tomate Elefante 300g", 7.9, "Mercearia", "extrato|300g", "Extrato de tomate, 300 g"), opcao("Supernosso", "Extrato de Tomate Elefante 300g", 8.5, "Mercearia", "extrato|300g", "Extrato de tomate, 300 g"))
MOLHO = grupo("Molho de Tomate Heinz 340g", opcao("Supernosso", "Molho de Tomate Heinz 340g", 5.99, "Mercearia", "molho|340g", "Molho de tomate, 340 g"), opcao("Apoio Entrega", "Molho de Tomate Heinz 340g", 6.5, "Mercearia", "molho|340g", "Molho de tomate, 340 g"))
SOPA = grupo("Sopa de Tomate 500g", opcao("Supernosso", "Sopa de Tomate 500g", 9.5, "Mercearia", so_cita=True))
SO_ABC = grupo("Tomate Sweet Grape 200g", opcao("Super ABC", "Tomate Sweet Grape 200g", 9.9, H, "hortifruti|tomate|sweet|200g", "Tomate sweet grape, 200 g"))
ARROZ = [grupo(f"Arroz Marca {i}", opcao("Apoio Entrega", f"Arroz Marca {i}", 5 + i, "Mercearia"), opcao("Supernosso", f"Arroz Marca {i}", 5.5 + i, "Mercearia")) for i in range(3)]
ANTIGA = [grupo("Arroz Antigo", opcao("Apoio Entrega", "Arroz Antigo", 5, None), opcao("Supernosso", "Arroz Antigo", 5.5, None)), grupo("Feijão Antigo", opcao("Apoio Entrega", "Feijão Antigo", 8, None))]
XSS = '<img src=x onerror="window.__xss=1">'
COM_HTML = [grupo("Produto Estranho", opcao("Apoio Entrega", "Produto Estranho", 5, XSS), opcao("Supernosso", "Produto Estranho", 5.5, XSS)), grupo("Molho", opcao("Supernosso", "Molho", 6, "Mercearia"))]


def resposta(termo, todos):
    base = {"status": "sucesso", "cep": "x", "uf": "MG", "item": termo, "mercados_consultados": ["Apoio Entrega", "Atacadao", "Supernosso", "Super ABC"], "equivalencia_familias": ["hortifrúti", "extrato de tomate"]}
    if termo == "arroz":
        grupos = ARROZ                                                            # uma categoria só: sem filtro
    elif termo == "antigo":
        grupos = ANTIGA                                                           # API antiga: nenhum produto tem `secao`
    elif termo == "estranho":
        grupos = COM_HTML
    elif termo == "abc":
        grupos = [TOMATE, CEREJA, SO_ABC, EXTRATO, MOLHO]
    else:                                                                         # "tomate"
        grupos = [EXTRATO, MOLHO, TOMATE, CEREJA] + ([SOPA] if todos else [])
    ocultos = 0 if (todos or termo != "tomate") else 1
    return {**base, "ocultos": ocultos, "ocultos_so_citam": ocultos, "ocultos_pelo_limite": 0, "so_citam_por_mercado": {"Supernosso": ocultos} if ocultos else {}, "carrinho_comparativo": grupos}


async def abrir(nav, vp, mobile, cidade, cep):
    ctx = await nav.new_context(viewport=vp, locale="pt-BR", timezone_id="America/Sao_Paulo", has_touch=mobile, is_mobile=mobile)
    pg = await ctx.new_page()
    pedidos = []
    pg.on("pageerror", lambda e: falhas.append(f"pageerror: {e}"))
    pg.on("console", lambda m: falhas.append(f"console.{m.type}: {m.text}") if m.type == "error" and "Failed to load resource" not in m.text else None)

    async def api(rota):
        u = urlparse(rota.request.url)
        if u.path.endswith("/saude"):
            return await rota.fulfill(status=200, content_type="application/json", body="{}")
        q = parse_qs(u.query)
        pedidos.append({"item": q.get("item", [""])[0], "todos": q.get("todos", [""])[0]})
        await rota.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"},
                           body=json.dumps(resposta(q.get("item", [""])[0], q.get("todos", [""])[0] == "1")))

    await pg.route("https://supermatch-api.onrender.com/**", api)
    await pg.goto(URL)
    await pg.evaluate("(kv) => { for (const [k, v] of Object.entries(kv)) localStorage.setItem(k, v); }", {"sm_cep": json.dumps(cep), "sm_cidade": json.dumps(cidade)})
    await pg.reload()
    await pg.wait_for_timeout(700)
    return ctx, pg, pedidos


async def buscar(pg, termo):
    await pg.fill("#campoBusca", termo)
    await pg.press("#campoBusca", "Enter")
    await pg.wait_for_timeout(700)


async def botoes(pg):
    """[(nome, total, marcada)] do filtro, na ordem da tela."""
    return await pg.evaluate("""() => [...document.querySelectorAll('.secao')].map(l => [l.querySelector('input').dataset.secao, +l.querySelector('b').innerText, l.querySelector('input').checked])""")


async def titulo(pg):
    return " ".join((await pg.locator("#resultados h2").inner_text()).split())


async def nomes(pg):
    return [" ".join((await h.inner_text()).split()) for h in await pg.query_selector_all(".produto h3")]


async def escolher(pg, nome):
    await pg.click(f'label.secao:has(input[data-secao="{nome}"])')
    await pg.wait_for_timeout(250)


async def foco(pg):
    return await pg.evaluate("document.activeElement && document.activeElement.dataset ? (document.activeElement.dataset.secao || document.activeElement.dataset.foco || document.activeElement.id) : null")


async def rodar():
    async with async_playwright() as p:
        nav = await p.chromium.launch(headless=True)
        for rotulo, vp, mobile in (("celular", {"width": 390, "height": 800}, True), ("desktop", {"width": 1280, "height": 900}, False), ("estreito", {"width": 320, "height": 700}, True)):
            print(f"\n===== {rotulo} =====")
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "tomate")
            confere(await pg.query_selector("fieldset.secoes legend") is not None and (await pg.locator("fieldset.secoes legend").inner_text()).strip() == "Categoria", "o filtro tem a legenda Categoria")
            confere(await botoes(pg) == [["Hortifrúti", 2, False], ["Mercearia", 2, False]], f"as categorias da busca, com a contagem e nenhuma marcada: {await botoes(pg)}")
            confere(await titulo(pg) == "4 produtos para “tomate”", f"sem filtro, o título de sempre: {await titulo(pg)}")
            confere(await pg.query_selector("#limparSecoes") is None, "sem filtro não há \"Limpar filtro\"")
            await pg.screenshot(path=str(SAIDA / f"secoes-{rotulo}-1-sem-filtro.png"))

            # o exemplo do pedido: só o hortifrúti
            await escolher(pg, "Hortifrúti")
            confere(sorted(await nomes(pg)) == ["Tomate Cereja 300g", "Tomate Italiano Quilo"], f"marcou Hortifrúti: só os tomates: {await nomes(pg)}")
            confere(await titulo(pg) == "2 produtos para “tomate” em Hortifrúti", f"o título diz a categoria: {await titulo(pg)}")
            confere(await botoes(pg) == [["Hortifrúti", 2, True], ["Mercearia", 2, False]], f"a marcada fica marcada e as contagens não mudam: {await botoes(pg)}")
            confere(await foco(pg) == "Hortifrúti", f"o foco fica na caixa que a pessoa marcou: {await foco(pg)}")
            confere(await pg.query_selector("#limparSecoes") is not None, "com filtro aparece \"Limpar filtro\"")
            confere(len(pedidos) == 1, f"filtrar não consulta a API de novo: {pedidos}")
            await pg.screenshot(path=str(SAIDA / f"secoes-{rotulo}-2-hortifruti.png"))

            # duas categorias
            await escolher(pg, "Mercearia")
            confere(len(await nomes(pg)) == 4 and await titulo(pg) == "4 produtos para “tomate” em Hortifrúti e Mercearia", f"as duas marcadas: {await titulo(pg)}")

            # pelo teclado: Espaço desmarca
            await pg.focus('input[data-secao="Hortifrúti"]')
            await pg.keyboard.press("Space")
            await pg.wait_for_timeout(250)
            confere(sorted(await nomes(pg)) == ["Extrato de Tomate Elefante 300g", "Molho de Tomate Heinz 340g"], f"Espaço desmarcou Hortifrúti: só a Mercearia: {await nomes(pg)}")
            confere(await foco(pg) == "Hortifrúti", f"o foco segue na caixa depois de redesenhar: {await foco(pg)}")

            # limpar
            await pg.click("#limparSecoes"); await pg.wait_for_timeout(250)
            confere(len(await nomes(pg)) == 4 and all(not m for _, _, m in await botoes(pg)), "\"Limpar filtro\" volta a tudo, nada marcado")
            confere(await foco(pg) == "Hortifrúti" and await pg.query_selector("#limparSecoes") is None, f"o foco vai para a 1ª categoria (o botão sumiu): {await foco(pg)}")

            # trocar de modo mantém o filtro
            await escolher(pg, "Hortifrúti")
            await pg.click('[data-modo="equivalente"]'); await pg.wait_for_timeout(400)
            confere(sorted(await nomes(pg)) == ["Tomate cereja, 300 g", "Tomate italiano, 1 kg"], f"modo equivalente com Hortifrúti: {await nomes(pg)}")
            confere(await botoes(pg) == [["Hortifrúti", 2, True], ["Mercearia", 2, False]], f"o filtro segue marcado no modo equivalente: {await botoes(pg)}")
            await pg.click('[data-modo="exato"]'); await pg.wait_for_timeout(300)
            confere(await titulo(pg) == "2 produtos para “tomate” em Hortifrúti", "de volta ao exato, o filtro continua")

            # "Mostrar também" refaz a mesma busca: o filtro fica
            confere((await pg.locator(".nota-busca").first.inner_text()).startswith("1 produto que apenas cita"), "o aviso dos ocultados segue lá")
            await pg.click("#alternarCitam"); await pg.wait_for_timeout(700)
            confere(pedidos[-1] == {"item": "tomate", "todos": "1"}, f"'Mostrar também' consulta de novo: {pedidos[-1]}")
            confere((await botoes(pg))[0] == ["Hortifrúti", 2, True] and (await botoes(pg))[1][1] == 3, f"a categoria escolhida ficou, e a Mercearia agora tem 3: {await botoes(pg)}")
            confere(await titulo(pg) == "2 produtos para “tomate” em Hortifrúti", "o filtro não se perde ao mostrar os ocultados")

            # uma busca de outro termo começa sem filtro; uma categoria só: sem filtro na tela
            await buscar(pg, "arroz")
            confere(await pg.query_selector("fieldset.secoes") is None and len(await nomes(pg)) == 3, "uma categoria só: o filtro não aparece")
            await buscar(pg, "tomate")
            confere(all(not m for _, _, m in await botoes(pg)) and len(await nomes(pg)) == 4, "outra busca e de volta ao tomate: o filtro começa limpo")

            # nada de layout quebrado
            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "sem rolagem horizontal")
            alturas = await pg.evaluate("[...document.querySelectorAll('.secao span')].map(s => Math.round(s.getBoundingClientRect().height))")
            confere(alturas and min(alturas) >= 40, f"cada categoria tem pelo menos 40 px de altura para o toque: {alturas}")
            await ctx.close()

            # texto com HTML não vira elemento
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "estranho")
            confere(await pg.evaluate("window.__xss") is None, "a categoria com HTML não executa nada")
            confere(any("<img" in nome for nome, _, _ in await botoes(pg)), "a categoria com HTML aparece como texto")
            await pg.locator("label.secao").first.click()
            await pg.wait_for_timeout(250)
            confere(await pg.evaluate("window.__xss") is None and len(await nomes(pg)) == 1, f"e marcar uma categoria com HTML funciona: {await nomes(pg)}")
            await ctx.close()

            # API antiga: nenhum produto tem `secao`, e o filtro some
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "antigo")
            confere(await pg.query_selector("fieldset.secoes") is None and len(await nomes(pg)) == 2, "API antiga (sem seção): nenhum filtro e os cartões de sempre")
            await ctx.close()

            # o filtro conta só os mercados que entregam na cidade
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "abc")
            confere((await botoes(pg))[0] == ["Hortifrúti", 3, False], f"Belo Horizonte (4 mercados): 3 produtos em Hortifrúti: {await botoes(pg)}")
            await ctx.close()
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Contagem/MG", "32041000")
            await buscar(pg, "abc")
            confere((await botoes(pg))[0] == ["Hortifrúti", 2, False], f"Contagem (sem o Super ABC): o produto só do ABC não conta: {await botoes(pg)}")
            await ctx.close()
        await nav.close()


asyncio.run(rodar())
print(f"\nRESUMO: {ok} ok, {len(falhas)} falhas")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
