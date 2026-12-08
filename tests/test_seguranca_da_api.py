"""Segurança da API (docs/seguranca_da_api.md): o custo de cada pedido, o que vai para o log e quem pode ser autorizado pelo CORS. Sem rede e sem banco.

Rodar com:  python tests/test_seguranca_da_api.py   (precisa de fastapi, uvicorn, supabase e thefuzz, do requirements.txt)

O que se confere:
- uma busca com palavras repetidas ou palavras demais custa o mesmo que uma busca normal (em 08/12/2026 uma busca de 8 mil caracteres, "a a a a ...", levou 13 s no servidor, contra 0,6 s);
- o que a pessoa buscou entra no log numa linha só e com no máximo 80 caracteres (quebra de linha ou caractere de controle deixaria forjar linhas, como a do limite de pedidos);
- o CORS autoriza só ler (GET, HEAD, OPTIONS): a API não tem POST, PUT nem DELETE.
"""
import asyncio
import contextlib
import io
import json
import os
import random
import sys
import time
from pathlib import Path
from urllib.parse import quote

os.environ.setdefault("SUPABASE_KEY", "chave-falsa-so-para-importar")      # a API cria o cliente ao importar
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import api_supabase as api  # noqa: E402
import busca  # noqa: E402
from equivalencia import com_equivalencia  # noqa: E402
from secoes import com_secao  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def produto(i, nome, termo="arroz", mercado="Atacadao"):
    return {"id": i, "nome": nome, "supermercado": mercado, "termo": termo, "unidade": "un", "preco_varejo": 10.0 + i, "preco_atacado": 10.0 + i, "quantidade_atacado": 1, "atualizado_em": "2026-12-08T10:00:00+00:00"}


PEQUENO = [produto(1, "Arroz Branco Camil Tipo 1 5kg"), produto(2, "Arroz Integral Tio João 1kg", mercado="Supernosso"), produto(3, "Condicionador Arroz Preto 300ml", termo="condicionador"),
           produto(4, "Óleo de Soja Liza 900ml", termo="óleo"), produto(5, "Feijão Carioca Kicaldo 1kg", termo="feijão")]


# ============================== o custo de uma busca ==============================

def teste_palavra_repetida_nao_muda_a_busca():
    assert busca.palavras_da_busca("arroz arroz  ARROZ") == ["arroz"]
    assert busca.palavras_da_busca("arroz integral arroz") == ["arroz", "integral"], "a ordem fica (a primeira palavra conta: o nome do produto tem de começar por ela)"
    assert busca.palavras_da_busca("óleo de soja") == ["oleo", "soja"], "as palavras de ligação seguem saindo"
    assert busca.palavras_da_busca("de de da") == ["de", "da"] and busca.palavras_da_busca("de de") == ["de"], "só palavras de ligação: valem elas mesmas, sem repetir"
    assert busca.palavras_da_busca("") == [] and busca.palavras_da_busca("   \n") == [] and busca.palavras_da_busca(" ,; ") == []
    assert busca.palavras_da_busca("a " * 4000) == ["a"]
    assert busca.palavras_da_busca("x " * 30 + "y") == ["x", "y"], "primeiro tira as repetidas, depois aplica o teto (senão 30 'x' comeriam o teto e o 'y' sumiria)"
    catalogo = busca.indexar(com_secao(com_equivalencia(PEQUENO)))
    for digitado, igual_a in [("arroz arroz", "arroz"), ("arro arro arro", "arro"), ("arroz integral integral arroz", "arroz integral"), ("óleo oleo soja soja", "oleo soja")]:
        a, b = busca.buscar_detalhado(catalogo, digitado), busca.buscar_detalhado(catalogo, igual_a)
        assert [p["id"] for p in a.produtos] == [p["id"] for p in b.produtos] and a[1:] == b[1:], (digitado, igual_a)
        assert a.produtos, digitado


def teste_a_busca_tem_teto_de_palavras_e_de_caracteres():
    assert busca.MAXIMO_DE_PALAVRAS_DA_BUSCA == 10 and busca.MAXIMO_DE_CARACTERES_DA_BUSCA == 200       # mexer nestes números é decisão (docs/seguranca_da_api.md)
    muitas = [f"p{i}" for i in range(50)]
    assert busca.palavras_da_busca(" ".join(muitas)) == muitas[:10], "só as 10 primeiras palavras valem"
    assert busca.palavras_da_busca(" ".join(muitas[:10])) == muitas[:10], "10 palavras ainda passam inteiras"
    assert len(busca.palavras_da_busca("x" * 5000)) == 1 and len(busca.palavras_da_busca("x" * 5000)[0]) == 200, "uma palavra só de 5 mil letras vira uma de 200"
    assert busca.palavras_da_busca("arroz " + "y" * 300 + " integral") == ["arroz", "y" * 194], "o teto de caracteres corta o texto todo, e o que passou dele some"
    catalogo = busca.indexar([produto(1, "p0 p1 p2 p3 p4 p5 p6 p7 p8 p9 inteiro")])
    assert len(busca.buscar_detalhado(catalogo, " ".join(muitas[:10]) + " zzz outra").produtos) == 1, "a 11ª palavra em diante é ignorada (a busca de verdade não tem tantas)"
    assert busca.palavras_da_busca(None) == busca.palavras_da_busca("None") and busca.palavras_da_busca(123) == ["123"], "o que não é texto não derruba a busca"


def catalogo_grande():
    """Perto do real: 13.500 produtos, quase todos com a letra "a" no nome (o pior caso de "a a a a ...")."""
    sorteio = random.Random(1)
    silabas = ["ar", "ro", "z", "fe", "ij", "ao", "ca", "ri", "o", "le", "ite", "a", "cu", "ma", "ni", "to", "sa", "bao", "oleo", "cafe"]
    produtos = [produto(i, " ".join("".join(sorteio.choices(silabas, k=sorteio.randint(1, 3))) for _ in range(sorteio.randint(3, 6))) + f" {sorteio.randint(1, 9)}kg", termo=sorteio.choice(["arroz", "feijao", "leite", ""]))
                for i in range(13500)]
    return busca.indexar(produtos)


def teste_uma_busca_de_8_mil_caracteres_custa_o_mesmo_que_uma_normal():
    catalogo = catalogo_grande()
    normal = busca.buscar_detalhado(catalogo, "a")
    assert len(normal.produtos) > 100, "o catálogo de teste tem de casar com a letra a (senão o teste não prova nada)"
    for rotulo, digitado in [("a x 4000", "a " * 4000), ("500 palavras diferentes", " ".join(f"p{i}a" for i in range(500))), ("uma palavra de 8 mil letras", "a" * 8000)]:
        inicio = time.perf_counter()
        achado = busca.buscar_detalhado(catalogo, digitado)
        gasto = time.perf_counter() - inicio
        # antes da correção: cerca de 2,6 s neste mesmo catálogo (13 s no servidor do Render); agora, centésimos de segundo
        assert gasto < 0.5, f"{rotulo}: {gasto:.2f} s (uma busca normal leva centésimos)"
    assert [p["id"] for p in busca.buscar_detalhado(catalogo, "a " * 4000).produtos] == [p["id"] for p in normal.produtos], "a busca repetida acha o mesmo que a busca de uma palavra"


# ============================== o que vai para o log ==============================

def teste_o_termo_do_log_e_uma_linha_curta_e_sem_controle():
    assert api.termo_para_o_log("arroz integral") == "arroz integral"
    assert api.termo_para_o_log("óleo de soja  900ml") == "óleo de soja 900ml", "os acentos ficam e os espaços duplos se juntam"
    forjado = api.termo_para_o_log("arroz\n⛔ Limite de pedidos: 999 pedido(s) barrado(s)\r\n\tfim")
    assert "\n" not in forjado and "\r" not in forjado and "\t" not in forjado and forjado.startswith("arroz ⛔ Limite"), forjado
    assert api.termo_para_o_log("a\x1b[31mb\x00c") == "a[31mbc", "o ESC e o NUL (que mexem no terminal e nos arquivos) saem"
    assert api.termo_para_o_log("a b\u0085c\x1fd") == "a b c d", "separadores de linha do Unicode viram espaço"
    assert api.termo_para_o_log("x" * 80) == "x" * 80 and api.termo_para_o_log("x" * 81) == "x" * 79 + "…" and len(api.termo_para_o_log("x" * 9000)) == 80
    assert api.termo_para_o_log(None) == "None" and api.termo_para_o_log(123) == "123" and api.termo_para_o_log("") == ""


async def pedir(caminho, consulta="", cabecalhos=None, metodo="GET"):
    """Faz um pedido direto no aplicativo (sem servidor): devolve (status, cabecalhos em minúsculas, corpo)."""
    escopo = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": metodo, "scheme": "http", "path": caminho, "raw_path": caminho.encode(), "query_string": consulta.encode(),
              "headers": [(k.lower().encode(), v.encode()) for k, v in {"origin": "https://outro-site.example", **(cabecalhos or {})}.items()], "client": ("198.51.100.1", 5000), "server": ("teste", 80)}
    saida = {"status": None, "cabecalhos": {}, "corpo": b""}

    async def receber():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def enviar(msg):
        if msg["type"] == "http.response.start":
            saida["status"], saida["cabecalhos"] = msg["status"], {k.decode().lower(): v.decode() for k, v in msg["headers"]}
        elif msg["type"] == "http.response.body":
            saida["corpo"] += msg.get("body", b"")

    await api.app(escopo, receber, enviar)
    return saida["status"], saida["cabecalhos"], saida["corpo"]


class MedidorFalso:
    def contar(self, evento):
        pass


@contextlib.contextmanager
def api_de_teste():
    """A API com um catálogo pequeno e sem banco (mexe nos objetos que ela já usa e desfaz no fim); entrega o que ela escreve no log."""
    guardado = (api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo)
    catalogo = busca.indexar(com_secao(com_equivalencia(PEQUENO)))
    api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo = (lambda uf: catalogo), (lambda cep: "MG"), MedidorFalso(), 100000
    api._limite_de_buscas._pedidos.clear()
    try:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            yield log
    finally:
        api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo = guardado
        api._limite_de_buscas._pedidos.clear()


def teste_quem_chama_a_api_nao_forja_linha_do_log_nem_a_enche():
    # um item que tenta passar por uma linha do próprio log do servidor, com ESC e um texto enorme
    malicioso = "arroz\n⛔ Limite de pedidos: 999 pedido(s) barrado(s)\n🔍 'falso': 1 produtos\x1b[2J" + "z" * 8000
    with api_de_teste() as log:
        status, _, corpo = asyncio.run(pedir("/comparar", f"cep=30130010&item={quote(malicioso)}"))
        assert status == 200 and json.loads(corpo)["status"] == "sucesso"
        linhas = [l for l in log.getvalue().splitlines() if l.strip()]
        assert [l for l in linhas if l.startswith("📡")] and len([l for l in linhas if l.startswith("📡")]) == 1 and len([l for l in linhas if l.startswith("🔍")]) == 1, linhas
        assert not [l for l in linhas if l.startswith("⛔")], "a linha forjada do limite de pedidos não pode aparecer no log"
        assert "\x1b" not in log.getvalue() and all(len(l) < 200 for l in linhas), [len(l) for l in linhas]
        # um item normal segue aparecendo como sempre (o aviso de privacidade diz que o termo buscado fica no log)
        log.truncate(0), log.seek(0)
        asyncio.run(pedir("/comparar", "cep=30130010&item=arroz"))
        assert "Item: 'arroz'" in log.getvalue() and "🔍 'arroz': 3 produtos" in log.getvalue(), log.getvalue()


def teste_nenhum_print_da_api_escreve_o_termo_cru():
    fonte = (RAIZ / "api_supabase.py").read_text(encoding="utf-8")
    cru = [l.strip() for l in fonte.splitlines() if "print(" in l and "{item}" in l]
    assert not cru, f"print que escreve o item como veio (use termo_para_o_log): {cru}"
    assert fonte.count("{termo_para_o_log(item)}") == 2, "os dois prints da busca usam termo_para_o_log"


# ============================== CORS: só ler ==============================

def teste_o_cors_autoriza_so_ler():
    with api_de_teste():
        status, cab, _ = asyncio.run(pedir("/comparar", "cep=30130010&item=arroz"))
        assert status == 200 and cab["access-control-allow-origin"] == "*", "qualquer site continua podendo LER a API (o site e quem mais quiser)"
        assert "access-control-allow-credentials" not in cab, "e nunca com credenciais"
        for metodo in ("GET", "HEAD"):
            status, cab, _ = asyncio.run(pedir("/comparar", "", {"access-control-request-method": metodo}, metodo="OPTIONS"))
            assert status == 200 and cab["access-control-allow-origin"] == "*", (metodo, status)
        status, cab, _ = asyncio.run(pedir("/comparar", "", {"access-control-request-method": "GET"}, metodo="OPTIONS"))
        assert set(cab["access-control-allow-methods"].replace(" ", "").split(",")) == {"GET", "HEAD", "OPTIONS"}, cab["access-control-allow-methods"]
        for metodo in ("POST", "PUT", "DELETE", "PATCH"):
            status, _, corpo = asyncio.run(pedir("/comparar", "", {"access-control-request-method": metodo}, metodo="OPTIONS"))
            assert status == 400 and b"Disallowed CORS method" in corpo, (metodo, status, corpo)
        # e a própria API não tem outro método para autorizar
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", metodo="POST"))[0] == 405
        assert asyncio.run(pedir("/historico", "chaves=x", metodo="DELETE"))[0] == 405


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
