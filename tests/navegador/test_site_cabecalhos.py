"""A política de conteúdo (CSP) do netlify.toml, no navegador: o que é de fora é barrado, e o que o site usa passa.

Rodar com:  python tests/navegador/test_site_cabecalhos.py   (precisa do Playwright e do Chromium: veja docs/testes.md)

Este teste também prova que os OUTROS testes de navegador valem: eles servem o site com os cabeçalhos do netlify.toml (_comum.py), e aqui se vê que o navegador os aplica de verdade
(uma política que o servidor de teste esquecesse de mandar deixaria tudo passar sem ninguém notar).
"""
import asyncio
import sys

from playwright.async_api import async_playwright

from _comum import CABECALHOS, URL  # noqa: E402  (tests/navegador/_comum.py)

falhas, ok = [], 0


def confere(cond, texto):
    global ok
    if cond:
        ok += 1
    else:
        falhas.append(texto)
    print(("OK    " if cond else "FALHA ") + texto, flush=True)


async def rodar():
    async with async_playwright() as p:
        nav = await p.chromium.launch(headless=True)
        pg = await nav.new_page()
        violacoes = []
        erros = []
        await pg.expose_function("registrar", lambda d: violacoes.append(d))
        pg.on("pageerror", lambda e: erros.append(str(e)))
        resposta = await pg.goto(URL)
        cab = {k.lower(): v for k, v in (await resposta.all_headers()).items()}
        for nome, valor in CABECALHOS.items():
            confere(cab.get(nome.lower()) == valor, f"o servidor de teste manda {nome} como o netlify.toml")
        confere("content-security-policy" in cab and "frame-ancestors 'none'" in cab["content-security-policy"], "a política de conteúdo chegou ao navegador")

        await pg.evaluate("document.addEventListener('securitypolicyviolation', (e) => registrar(e.violatedDirective + ' -> ' + e.blockedURI))")
        # tenta carregar de fora, de todos os jeitos que um script injetado tentaria
        r = await pg.evaluate("""async () => {
          const saida = {};
          try { await fetch('https://example.com/'); saida.fetch_externo = 'passou'; } catch (e) { saida.fetch_externo = 'barrado'; }
          try { await new Promise((ok, no) => { const x = new XMLHttpRequest(); x.open('GET', 'https://example.com/'); x.onload = ok; x.onerror = no; x.send(); }); saida.xhr_externo = 'passou'; } catch (e) { saida.xhr_externo = 'barrado'; }
          const s = document.createElement('script'); s.src = 'https://example.com/x.js'; document.head.appendChild(s);
          const i = document.createElement('img'); i.src = 'https://example.com/x.png'; document.body.appendChild(i);
          const f = document.createElement('iframe'); f.src = 'https://example.com/'; document.body.appendChild(f);
          const c = document.createElement('link'); c.rel = 'stylesheet'; c.href = 'https://example.com/x.css'; document.head.appendChild(c);
          await new Promise((r) => setTimeout(r, 800));
          return saida;
        }""")
        confere(r["fetch_externo"] == "barrado" and r["xhr_externo"] == "barrado", f"fetch e XHR para um endereço de fora são barrados: {r}")
        diretivas = " | ".join(violacoes)
        for esperado in ("connect-src -> https://example.com/", "script-src-elem -> https://example.com/x.js", "img-src -> https://example.com/x.png", "frame-src -> https://example.com", "style-src-elem -> https://example.com/x.css"):
            confere(esperado in diretivas, f"o navegador barrou e registrou: {esperado}")

        # e o que o site usa de verdade passa (a CSP não pode derrubar a busca nem o CEP)
        for endereco in ("https://supermatch-api.onrender.com/saude", "https://brasilapi.com.br/api/cep/v2/30130010", "https://viacep.com.br/ws/30130010/json/"):
            antes = len(violacoes)
            await pg.evaluate("async (u) => { try { await fetch(u, { mode: 'no-cors' }); } catch (e) { /* sem rede de verdade ou sem resposta: só interessa se a POLÍTICA barrou */ } }", endereco)
            await pg.wait_for_timeout(200)
            confere(len(violacoes) == antes, f"a política deixa passar {endereco} (nenhuma violação nova)")
        # as letras e o ícone continuam do próprio site
        letras = await pg.evaluate("document.fonts.ready.then(() => [...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family))")
        confere("Unbounded" in letras and "Hanken Grotesk" in letras, f"as letras do próprio site carregam sob a política: {letras}")
        confere(not [v for v in violacoes if "example.com" not in v], f"nenhuma violação além das que o teste provocou: {violacoes}")
        confere(not erros, f"sem erro de página: {erros}")
        await nav.close()


asyncio.run(rodar())
print(f"\nRESUMO: {ok} ok, {len(falhas)} falhas")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
