"""Testes dos cabeçalhos de segurança do site (netlify.toml), do robots.txt, do sitemap.xml e da página 404, sem rede.

Rodar com:  python tests/test_cabecalhos.py   (Python 3.11 ou mais novo: usa `tomllib`)

A política de conteúdo (CSP) só vale se for EXATA: larga demais não protege, e justa demais derruba o site no ar (uma conexão que ela não deixa, e a busca para de funcionar). Por isso aqui ela é
conferida contra o que o `site/index.html` realmente chama, e os testes de navegador (tests/navegador/_comum.py) servem o site com estes mesmos cabeçalhos. Veja docs/seguranca.md.
"""
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HTML = (RAIZ / "site" / "index.html").read_text(encoding="utf-8")
TOML = tomllib.loads((RAIZ / "netlify.toml").read_text(encoding="utf-8"))
ok, erros = 0, []


def confere(condicao, texto):
    global ok
    if condicao:
        ok += 1
    else:
        erros.append(texto)


def cabecalhos(caminho):
    saida = {}
    for bloco in TOML.get("headers", []):
        if bloco["for"] == caminho:
            saida.update(bloco["values"])
    return saida


def diretivas(politica):
    return {partes[0]: partes[1:] for partes in (d.split() for d in politica.split(";") if d.strip())}


TODAS = cabecalhos("/*")
CSP = diretivas(TODAS.get("Content-Security-Policy", ""))

# ============================== os cabeçalhos estão lá ==============================
for nome, esperado in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Opener-Policy", "same-origin")):
    confere(TODAS.get(nome) == esperado, f"{nome} deve ser {esperado!r}: {TODAS.get(nome)!r}")
for recurso in ("geolocation", "camera", "microphone", "payment"):
    confere(f"{recurso}=()" in TODAS.get("Permissions-Policy", ""), f"o site não usa {recurso}, e a Permissions-Policy o desliga")
confere(bool(CSP), "há uma Content-Security-Policy")

# ============================== a política de conteúdo é fechada ==============================
confere(CSP.get("default-src") == ["'none'"], f"default-src 'none' (tudo que não é liberado abaixo é barrado): {CSP.get('default-src')}")
confere(CSP.get("frame-ancestors") == ["'none'"], "o site não pode ser posto dentro de outra página (frame-ancestors 'none')")
confere(CSP.get("object-src") == ["'none'"] and CSP.get("base-uri") == ["'none'"], "sem plugins (object-src) e sem trocar a base dos endereços (base-uri)")
confere(CSP.get("form-action") == ["'self'"], "um formulário só envia para o próprio site")
confere("upgrade-insecure-requests" in CSP, "upgrade-insecure-requests: nenhum pedido sai em http")
tudo = " ".join(" ".join(v) for v in CSP.values())
confere("'unsafe-eval'" not in tudo, "nunca 'unsafe-eval'")
confere(" * " not in f" {tudo} " and not re.search(r"(^|\s)https?:(\s|$)", tudo) and "data:" not in " ".join(CSP.get("script-src", [])), "sem curinga, sem 'https:' solto e sem data: em script")
confere(CSP.get("script-src") == ["'self'", "'unsafe-inline'"] and CSP.get("style-src") == ["'self'", "'unsafe-inline'"],
        "script e estilo: só o próprio site e o que está dentro do HTML (o site é um arquivo só, sem etapa de montagem)")

# ============================== e é exata: bate com o que o site chama ==============================
script = HTML[HTML.index("<script>"): HTML.rindex("</script>")]
chamados = {m.group(1) for m in re.finditer(r"""["'`](https://[a-z0-9.-]+)""", script)}
liberados = {h for h in CSP.get("connect-src", []) if h.startswith("https://")}
confere(chamados == liberados, f"connect-src libera exatamente os endereços que o site chama: chama {sorted(chamados)}, libera {sorted(liberados)}")
confere("'self'" in CSP.get("connect-src", []), "connect-src 'self'")
confere(CSP.get("font-src") == ["'self'"] and not re.search(r"fonts\.googleapis|fonts\.gstatic", HTML), "as letras são do próprio site (font-src 'self'), nunca do Google")
confere(CSP.get("img-src") == ["'self'", "data:"], "imagens: do próprio site e data: (o ícone da aba é um data:)")
confere(not re.search(r"<script[^>]*\ssrc=|<iframe|<embed|<object|<img[^>]*src=\"https?:", HTML), "o HTML não puxa script, moldura, objeto nem imagem de fora")
confere(not re.search(r"""\b(eval\(|new Function\()""", script), "o script não usa eval nem new Function (por isso a política pode proibir 'unsafe-eval')")
confere(not re.search(r"""https?://(?!econolista\.com\.br|supermatch-api\.onrender\.com|brasilapi\.com\.br|viacep\.com\.br|www\.w3\.org)[a-z0-9.-]+""", re.sub(r"<!--.*?-->", "", HTML, flags=re.S)),
        "nenhum outro endereço de fora aparece no site")

# ============================== o que já havia continua ==============================
confere(TOML["build"]["publish"] == "site", "o Netlify publica a pasta site/")
confere("immutable" in cabecalhos("/fonts/*").get("Cache-Control", ""), "o cache de um ano das letras continua")
confere(list(TODAS) == list(dict.fromkeys(TODAS)), "sem cabeçalho repetido")

# ============================== robots.txt, sitemap.xml e 404 ==============================
robots = (RAIZ / "site" / "robots.txt").read_text(encoding="utf-8")
confere(re.search(r"^User-agent:\s*\*", robots, re.M) and re.search(r"^Allow:\s*/\s*$", robots, re.M) and not re.search(r"^Disallow:\s*/", robots, re.M), "robots.txt deixa tudo aberto")
confere("Sitemap: https://econolista.com.br/sitemap.xml" in robots, "robots.txt aponta o sitemap do domínio próprio")
mapa = ET.parse(RAIZ / "site" / "sitemap.xml").getroot()
locs = [e.text for e in mapa.iter() if e.tag.endswith("}loc")]
canonico = re.search(r'<link rel="canonical" href="([^"]+)"', HTML).group(1)
confere(locs == [canonico] == ["https://econolista.com.br/"], f"o sitemap lista a página única, no mesmo endereço do canonical: {locs} / {canonico}")
nao_achada = (RAIZ / "site" / "404.html").read_text(encoding="utf-8")
confere('<meta name="robots" content="noindex">' in nao_achada, "a página 404 não entra nas buscas (noindex)")
confere('href="/"' in nao_achada and 'lang="pt-BR"' in nao_achada and "<title>" in nao_achada, "a 404 tem título, idioma e o caminho de volta")
confere(not re.search(r"""(src|href)=["'](?!/|#|mailto:)""", nao_achada.replace('href="/"', "")) and "url(/fonts/" in nao_achada, "a 404 só usa caminhos que começam por /, porque aparece em qualquer profundidade (/a/b/c)")
confere(not re.search(r"https?://", re.sub(r"<!--.*?-->", "", nao_achada, flags=re.S)), "a 404 não chama nada de fora")

if erros:
    print(f"{len(erros)} falha(s):\n  - " + "\n  - ".join(erros))
    sys.exit(1)
print(f"ok: {ok} verificações passaram")
