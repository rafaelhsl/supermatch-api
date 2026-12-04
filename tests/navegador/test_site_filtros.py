"""Filtros de categoria e de mercado: teste de ponta a ponta no navegador, com uma API falsa (docs/site.md, "Filtros da busca").

Rodar com:  python tests/navegador/test_site_filtros.py   (precisa do Playwright e do Chromium: veja docs/testes.md)

O exemplo do pedido: a pessoa busca "tomate" e vêm também o extrato e o molho; marca "Hortifrúti" e fica só com o tomate. Depois, o filtro "Vendido em":
marca um mercado e fica só com o que ele vende (o cartão segue com o preço de todos os mercados), sozinho ou junto com a categoria.
"""
import asyncio
import json
import os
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
GRANEL = grupo("Tomate a Granel", opcao("Apoio Entrega", "Tomate a Granel", 4.5, H))                                 # sem chave de equivalência, só no Apoio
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
    elif termo == "granel":
        grupos = [TOMATE, CEREJA, MOLHO, GRANEL]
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
    """[(nome, total, marcada)] do filtro de categoria, na ordem da tela."""
    return await pg.evaluate("""() => [...document.querySelectorAll('input[data-secao]')].map(i => [i.dataset.secao, +i.closest('label').querySelector('b').innerText, i.checked])""")


async def mercados(pg):
    """[(id, total, marcada, desabilitada)] do filtro "Vendido em", na ordem da tela."""
    return await pg.evaluate("""() => [...document.querySelectorAll('input[data-filtro-mercado]')].map(i => [i.dataset.filtroMercado, +i.closest('label').querySelector('b').innerText, i.checked, i.disabled])""")


async def escolher_mercado(pg, mercado):
    await pg.click(f'label.secao:has(input[data-filtro-mercado="{mercado}"])')
    await pg.wait_for_timeout(250)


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
            if os.environ.get("SM_VIEWPORT") not in (None, "", rotulo):      # SM_VIEWPORT=celular roda só uma largura (para depurar mais rápido)
                continue
            print(f"\n===== {rotulo} =====")
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "tomate")
            confere(await pg.query_selector("fieldset.secoes:not(.filtro-mercado) legend") is not None and (await pg.locator("fieldset.secoes:not(.filtro-mercado) legend").inner_text()).strip() == "Categoria", "o filtro tem a legenda Categoria")
            confere(await botoes(pg) == [["Hortifrúti", 2, False], ["Mercearia", 2, False]], f"as categorias da busca, com a contagem e nenhuma marcada: {await botoes(pg)}")
            confere(await titulo(pg) == "4 produtos para “tomate”", f"sem filtro, o título de sempre: {await titulo(pg)}")
            confere(await pg.query_selector("#limparFiltros") is None, "sem filtro não há \"Limpar filtros\"")
            await pg.screenshot(path=str(SAIDA / f"secoes-{rotulo}-1-sem-filtro.png"))

            # o exemplo do pedido: só o hortifrúti
            await escolher(pg, "Hortifrúti")
            confere(sorted(await nomes(pg)) == ["Tomate Cereja 300g", "Tomate Italiano Quilo"], f"marcou Hortifrúti: só os tomates: {await nomes(pg)}")
            confere(await titulo(pg) == "2 produtos para “tomate” em Hortifrúti", f"o título diz a categoria: {await titulo(pg)}")
            confere(await botoes(pg) == [["Hortifrúti", 2, True], ["Mercearia", 2, False]], f"a marcada fica marcada e as contagens não mudam: {await botoes(pg)}")
            confere(await foco(pg) == "Hortifrúti", f"o foco fica na caixa que a pessoa marcou: {await foco(pg)}")
            confere(await pg.query_selector("#limparFiltros") is not None, "com filtro aparece \"Limpar filtros\"")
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
            await pg.click("#limparFiltros"); await pg.wait_for_timeout(250)
            confere(len(await nomes(pg)) == 4 and all(not m for _, _, m in await botoes(pg)), "\"Limpar filtros\" volta a tudo, nada marcado")
            confere(await foco(pg) == "Hortifrúti" and await pg.query_selector("#limparFiltros") is None, f"o foco vai para a 1ª categoria (o botão sumiu): {await foco(pg)}")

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
            confere(await pg.query_selector("fieldset.secoes:not(.filtro-mercado)") is None and len(await nomes(pg)) == 3, "uma categoria só: o filtro de categoria não aparece (o de mercado, sim)")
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
            confere(await pg.query_selector("fieldset.secoes:not(.filtro-mercado)") is None and len(await nomes(pg)) == 2, "API antiga (sem seção): nenhum filtro de categoria e os cartões de sempre")
            await ctx.close()


            # ===== o filtro "Vendido em" =====
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "tomate")
            confere(await pg.query_selector("fieldset.filtro-mercado legend") is not None and (await pg.locator("fieldset.filtro-mercado legend").inner_text()).strip() == "Vendido em", "o filtro de mercado tem a legenda Vendido em")
            confere(await mercados(pg) == [["Apoio Entrega", 1, False, False], ["Atacadao", 2, False, False], ["Supernosso", 4, False, False], ["Super ABC", 1, False, False]],
                    f"os quatro mercados, na ordem do site, com quantos cartões cada um vende: {await mercados(pg)}")
            await pg.screenshot(path=str(SAIDA / f"filtros-{rotulo}-1-mercados.png"))

            await escolher_mercado(pg, "Atacadao")
            confere(sorted(await nomes(pg)) == ["Extrato de Tomate Elefante 300g", "Tomate Italiano Quilo"], f"marcou Atacadão: só o que ele vende: {await nomes(pg)}")
            confere(await titulo(pg) == "2 produtos para “tomate” vendidos no Atacadão", f"o título diz o mercado: {await titulo(pg)}")
            texto_extrato = await pg.locator(".produto", has_text="Extrato de Tomate Elefante").first.inner_text()
            confere("Super ABC" in texto_extrato and "7,29" in texto_extrato and "Supernosso" in texto_extrato, "o cartão que ficou mantém o preço dos outros mercados (a comparação segue)")
            confere(await botoes(pg) == [["Hortifrúti", 1, False], ["Mercearia", 1, False]], f"as categorias passam a contar só o que o mercado marcado vende: {await botoes(pg)}")
            confere((await mercados(pg))[1] == ["Atacadao", 2, True, False] and (await mercados(pg))[2][1] == 4, f"as contagens dos mercados não mudam ao marcar um: {await mercados(pg)}")
            confere(await foco(pg) == "mer-1", f"o foco fica na caixa do mercado: {await foco(pg)}")
            confere(await pg.query_selector("#limparFiltros") is not None, "com um filtro de mercado aparece \"Limpar filtros\"")
            confere(len(pedidos) == 1, f"filtrar não consulta a API de novo: {pedidos}")
            await pg.screenshot(path=str(SAIDA / f"filtros-{rotulo}-2-atacadao.png"))

            # mercado + categoria: os dois valem, e cada contagem leva em conta o outro filtro
            await escolher(pg, "Hortifrúti")
            confere(await nomes(pg) == ["Tomate Italiano Quilo"], f"Hortifrúti vendido no Atacadão: só o tomate: {await nomes(pg)}")
            confere(await titulo(pg) == "1 produto para “tomate” em Hortifrúti, vendido no Atacadão", f"o título diz os dois filtros, no singular: {await titulo(pg)}")
            confere(await mercados(pg) == [["Apoio Entrega", 0, False, True], ["Atacadao", 1, True, False], ["Supernosso", 2, False, False], ["Super ABC", 0, False, True]],
                    f"com a categoria marcada, os mercados que não vendem nada dela ficam em 0 e apagados: {await mercados(pg)}")
            await pg.click('label.secao:has(input[data-filtro-mercado="Apoio Entrega"])', force=True); await pg.wait_for_timeout(250)
            confere(await titulo(pg) == "1 produto para “tomate” em Hortifrúti, vendido no Atacadão" and (await mercados(pg))[0][2] is False, "a opção apagada não dá para marcar")

            # dois mercados: um ou o outro
            await escolher_mercado(pg, "Supernosso")
            confere(sorted(await nomes(pg)) == ["Tomate Cereja 300g", "Tomate Italiano Quilo"], f"Atacadão ou Supernosso: os dois tomates: {await nomes(pg)}")
            confere(await titulo(pg) == "2 produtos para “tomate” em Hortifrúti, vendidos no Atacadão e no Supernosso", f"o título junta os dois mercados: {await titulo(pg)}")

            # trocar de modo mantém os dois filtros
            await pg.click('[data-modo="equivalente"]'); await pg.wait_for_timeout(400)
            confere(sorted(await nomes(pg)) == ["Tomate cereja, 300 g", "Tomate italiano, 1 kg"], f"modo equivalente com os dois filtros: {await nomes(pg)}")
            confere([m[2] for m in await mercados(pg)] == [False, True, True, False] and (await botoes(pg))[0][2] is True, "os filtros seguem marcados no modo equivalente")
            await pg.click('[data-modo="exato"]'); await pg.wait_for_timeout(300)
            confere(len(await nomes(pg)) == 2, "de volta ao exato, os filtros continuam")

            # Limpar filtros tira os dois
            await pg.click("#limparFiltros"); await pg.wait_for_timeout(250)
            confere(len(await nomes(pg)) == 4 and all(not m[2] for m in await mercados(pg)) and all(not m[2] for m in await botoes(pg)), "\"Limpar filtros\" desmarca categoria e mercado")
            confere(await foco(pg) == "Hortifrúti" and await pg.query_selector("#limparFiltros") is None, f"o foco vai para a 1ª categoria: {await foco(pg)}")

            # "Mostrar também" refaz a mesma busca: o mercado fica
            await escolher_mercado(pg, "Supernosso")
            await pg.click("#alternarCitam"); await pg.wait_for_timeout(700)
            confere(pedidos[-1] == {"item": "tomate", "todos": "1"} and (await mercados(pg))[2][2] is True, f"o mercado marcado fica depois de 'Mostrar também': {await mercados(pg)}")
            # outra busca começa sem filtro
            await buscar(pg, "arroz")
            await buscar(pg, "tomate")
            confere(all(not m[2] for m in await mercados(pg)) and len(await nomes(pg)) == 4, "outra busca e de volta: os mercados começam desmarcados")

            confere(await pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "sem rolagem horizontal com os dois filtros")
            alturas = await pg.evaluate("[...document.querySelectorAll('.secao span')].map(s => Math.round(s.getBoundingClientRect().height))")
            confere(alturas and min(alturas) >= 40, f"categorias e mercados têm pelo menos 40 px de altura para o toque: {alturas}")
            await ctx.close()

            # os filtros escondem tudo: a tela diz isso e deixa a pessoa desfazer
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "granel")
            await escolher(pg, "Hortifrúti")
            await escolher_mercado(pg, "Apoio Entrega")
            confere(await nomes(pg) == ["Tomate a Granel"], f"Hortifrúti vendido no Apoio: o tomate a granel: {await nomes(pg)}")
            await pg.click('[data-modo="equivalente"]'); await pg.wait_for_timeout(400)
            confere(await nomes(pg) == [] and "Nenhum produto para “granel” com esses filtros" in await titulo(pg), f"no modo equivalente o granel (sem chave) some, e a tela avisa: {await titulo(pg)}")
            confere(await pg.query_selector("#limparFiltros") is not None and (await mercados(pg))[0][2] is True and (await botoes(pg))[0][2] is True, "os filtros seguem na tela, marcados, para a pessoa mexer")
            confere("Tire uma marca ou use Limpar filtros" in await pg.locator("#resultados").inner_text(), "e a tela diz o que fazer")
            await pg.screenshot(path=str(SAIDA / f"filtros-{rotulo}-3-tudo-escondido.png"))
            await pg.click("#limparFiltros"); await pg.wait_for_timeout(250)
            confere(len(await nomes(pg)) == 3, f"Limpar filtros traz de volta os 3 cartões do modo equivalente: {await nomes(pg)}")
            await ctx.close()

            # o filtro conta só os mercados que entregam na cidade
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Belo Horizonte/MG", "30130010")
            await buscar(pg, "abc")
            confere((await botoes(pg))[0] == ["Hortifrúti", 3, False], f"Belo Horizonte (4 mercados): 3 produtos em Hortifrúti: {await botoes(pg)}")
            await ctx.close()
            ctx, pg, pedidos = await abrir(nav, vp, mobile, "Contagem/MG", "32041000")
            await buscar(pg, "abc")
            confere((await botoes(pg))[0] == ["Hortifrúti", 2, False], f"Contagem (sem o Super ABC): o produto só do ABC não conta: {await botoes(pg)}")
            confere(await mercados(pg) == [["Apoio Entrega", 1, False, False], ["Atacadao", 2, False, False], ["Supernosso", 4, False, False]], f"Contagem: o filtro de mercado só lista os 3 que entregam: {await mercados(pg)}")
            await ctx.close()
        await nav.close()


asyncio.run(rodar())
print(f"\nRESUMO: {ok} ok, {len(falhas)} falhas")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
