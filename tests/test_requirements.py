"""Confere os arquivos de bibliotecas: o da API cobre o que ela importa, não traz o Playwright e tem todas as versões fixas; o completo cobre o projeto todo.

Rodar com:  python tests/test_requirements.py   (lê o código e os arquivos; a conferência das dependências fixadas usa as bibliotecas instaladas, se houver)

O Render instala `requirements-api.txt`; a carga diária do GitHub instala `requirements.txt`. Se alguém passar a importar na API um
pacote que falta no primeiro, o deploy só quebra no Render, depois do merge. Este teste mostra isso antes.
"""
import ast
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOCAIS = {p.stem for p in RAIZ.glob("*.py")}
falhas = []
verificacoes = 0


def confere(condicao, texto):
    global verificacoes
    verificacoes += 1
    if not condicao:
        falhas.append(texto)


def pacotes_do_arquivo(nome):
    """Nomes de pacote de um requirements (segue as linhas `-r outro.txt`)."""
    pacotes = set()
    for linha in (RAIZ / nome).read_text(encoding="utf-8").splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        if linha.startswith("-r "):
            pacotes |= pacotes_do_arquivo(linha[3:].strip())
        else:
            pacotes.add(linha.split("==")[0].split(">")[0].split("<")[0].split("[")[0].strip().lower().replace("_", "-"))
    return pacotes


def normaliza(nome):
    return re.sub(r"[-_.]+", "-", nome).lower()


def versoes_fixas(nome):
    """({pacote: versão}, [linhas que não são `pacote==versão`]) de um requirements."""
    fixas, soltas = {}, []
    for linha in (RAIZ / nome).read_text(encoding="utf-8").splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        achou = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==(\d+(?:\.\d+)*)", linha)
        if not achou:
            soltas.append(linha)
        elif normaliza(achou[1]) in fixas:
            soltas.append(f"{linha} (repetido)")
        else:
            fixas[normaliza(achou[1])] = achou[2]
    return fixas, soltas


def dependencias_das_instaladas(diretas):
    """(nomes de tudo o que `diretas` exigem, direta e indiretamente, segundo o que está instalado; as `diretas` que não estão instaladas).

    Segue os `Requires-Dist` de cada pacote instalado, só os que valem para este Python e este sistema e os dos extras pedidos
    (`httpx[http2]`). Levanta ImportError se nem o `packaging` está instalado."""
    from importlib import metadata
    from packaging.requirements import Requirement

    nomes, vistos, fila, nao_instaladas = set(), set(), [(normaliza(d), "") for d in diretas], []
    while fila:
        nome, extra = fila.pop()
        if (nome, extra) in vistos:
            continue
        vistos.add((nome, extra))
        nomes.add(nome)
        try:
            exigencias = metadata.requires(nome) or []
        except metadata.PackageNotFoundError:
            nao_instaladas.append(nome)
            continue
        for texto in exigencias:
            exigencia = Requirement(texto)
            if exigencia.marker is not None and not exigencia.marker.evaluate({"extra": extra}):
                continue
            fila.append((normaliza(exigencia.name), ""))
            fila.extend((normaliza(exigencia.name), e) for e in exigencia.extras)
    return nomes, sorted(set(nao_instaladas))


def imports_externos(arquivo, vistos=None):
    """Pacotes de fora (nem biblioteca padrão, nem módulo do repositório) que `arquivo` importa, seguindo os módulos locais."""
    vistos = set() if vistos is None else vistos
    if arquivo in vistos:
        return set()
    vistos.add(arquivo)
    externos = set()
    for no in ast.walk(ast.parse((RAIZ / f"{arquivo}.py").read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            nomes = [a.name.split(".")[0] for a in no.names]
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            nomes = [no.module.split(".")[0]]
        else:
            continue
        for nome in nomes:
            if nome in LOCAIS:
                externos |= imports_externos(nome, vistos)
            elif nome not in sys.stdlib_module_names:
                externos.add(nome.lower().replace("_", "-"))
    return externos


api = pacotes_do_arquivo("requirements-api.txt")
tudo = pacotes_do_arquivo("requirements.txt")
usados_pela_api = imports_externos("api_supabase")

confere(usados_pela_api == {"fastapi", "uvicorn", "supabase", "thefuzz"}, f"a API deveria importar só fastapi, uvicorn, supabase e thefuzz, e importa: {sorted(usados_pela_api)}")
confere(usados_pela_api <= api, f"requirements-api.txt não cobre o que a API importa (faltam: {sorted(usados_pela_api - api)}); o deploy do Render quebraria")
confere("playwright" not in api, "o Playwright não pode estar no requirements-api.txt: a API não o usa e o Render baixaria 53 MB e o Node.js à toa")
confere("playwright" not in usados_pela_api, "a API não deveria importar o Playwright (nem indiretamente)")
confere(api <= tudo, f"requirements.txt deveria incluir tudo do requirements-api.txt (faltam: {sorted(api - tudo)})")

# o completo cobre qualquer módulo da raiz: robôs, carga, coletor...
todos_os_externos = set()
for modulo in sorted(LOCAIS):
    todos_os_externos |= imports_externos(modulo)
confere(todos_os_externos <= tudo, f"requirements.txt não cobre o que o projeto importa (faltam: {sorted(todos_os_externos - tudo)})")
confere("playwright" in tudo and "playwright" in todos_os_externos, "os robôs usam o Playwright, e o requirements.txt completo o traz")

# as versões da API são fixas: todas as linhas do requirements-api.txt são `pacote==versão`, e a lista inclui o que os pacotes trazem
fixas, soltas = versoes_fixas("requirements-api.txt")
confere(not soltas, f"requirements-api.txt tem linha sem versão fixa (use `pacote==1.2.3`): {soltas}")
confere(usados_pela_api <= set(fixas), f"a versão de {sorted(usados_pela_api - set(fixas))} não está fixa no requirements-api.txt")
confere(len(fixas) > len(usados_pela_api), "o requirements-api.txt deveria fixar também o que as bibliotecas da API trazem (pip freeze), e só tem as diretas")

# ... e a lista está completa: o que as bibliotecas instaladas exigem, direta e indiretamente, está todo fixado. Um pacote que
# falta aqui o pip instalaria na versão mais nova do dia, e a fixação teria um furo. (Quando as bibliotecas não estão instaladas
# na máquina de quem roda, a conferência é pulada; no GitHub, onde CI=true, elas sempre estão: pulá-la lá é falha.)
try:
    exigidas, nao_instaladas = dependencias_das_instaladas(sorted(usados_pela_api))
except ImportError:
    exigidas, nao_instaladas = None, sorted(usados_pela_api)
if nao_instaladas and not os.environ.get("CI"):
    print(f"(aviso: {nao_instaladas} não estão instaladas aqui; a conferência das dependências fixadas foi pulada)")
else:
    confere(not nao_instaladas, f"as bibliotecas da API deveriam estar instaladas para conferir as dependências; faltam: {nao_instaladas}")
    if exigidas is not None and not nao_instaladas:
        confere(exigidas <= set(fixas), f"requirements-api.txt não fixa o que as bibliotecas da API trazem (faltam: {sorted(exigidas - set(fixas))}); rode o pip freeze de novo")

# a versão do Python que o Render usa
versao = (RAIZ / ".python-version").read_text(encoding="utf-8").strip()
partes = versao.split(".")
confere(len(partes) == 3 and all(p.isdigit() for p in partes), f".python-version deveria ter a versão completa (por exemplo 3.14.3), tem: {versao!r}")

if falhas:
    print(f"{len(falhas)} falha(s):\n  - " + "\n  - ".join(falhas))
    sys.exit(1)
print(f"ok: {verificacoes} verificações passaram")
