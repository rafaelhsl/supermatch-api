"""Segurança da API (docs/seguranca_da_api.md): o custo de cada pedido, o que vai para o log e quem pode ser autorizado pelo CORS. Sem rede e sem banco.

Rodar com:  python tests/test_seguranca_da_api.py   (precisa de fastapi, uvicorn, supabase e thefuzz, do requirements.txt)

O que se confere:
- uma busca com palavras repetidas ou palavras demais custa o mesmo que uma busca normal (em 08/12/2026 uma busca de 8 mil caracteres, "a a a a ...", levou 13 s no servidor, contra 0,6 s);
- o que a pessoa buscou entra no log numa linha só e com no máximo 80 caracteres (quebra de linha ou caractere de controle deixaria forjar linhas, como a do limite de pedidos);
- o CORS autoriza só ler (GET, HEAD, OPTIONS): a API não tem POST, PUT nem DELETE;
- a conta de cada busca fica guardada por alguns minutos (cache_das_buscas.py): a repetida não refaz a conta, a resposta é a mesma de antes do cache, o CEP de uma pessoa
  nunca chega a outra, a medição de uso e a cota de pedidos seguem valendo e o catálogo novo invalida o que estava guardado. A classe em si: test_cache_das_buscas.py.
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
from cache_das_buscas import CacheDasBuscas  # noqa: E402
from Comparador_inteligente import cruzar_multiplos_produtos  # noqa: E402
from equivalencia import com_equivalencia, familias_equivalentes  # noqa: E402
from medidor_de_uso import EVENTO_ATUALIZACAO_DA_LISTA, EVENTO_BUSCA, EVENTO_BUSCA_SEM_RESULTADO  # noqa: E402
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
    guardado = (api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo, api._buscas)
    catalogo = busca.indexar(com_secao(com_equivalencia(PEQUENO)))
    api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo = (lambda uf: catalogo), (lambda cep: "MG"), MedidorFalso(), 100000
    api._buscas = CacheDasBuscas()          # cada teste começa com o cache vazio
    api._limite_de_buscas._pedidos.clear()
    try:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            yield log
    finally:
        api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo, api._buscas = guardado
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


# ============================== o cache das buscas (cache_das_buscas.py) ==============================

CHAVES_DA_RESPOSTA = ["status", "cep", "uf", "item", "mercados_consultados", "ocultos", "ocultos_so_citam", "ocultos_pelo_limite", "so_citam_por_mercado", "equivalencia_familias", "carrinho_comparativo"]


class MedidorQueConta:
    def __init__(self):
        self.eventos = []

    def contar(self, evento):
        self.eventos.append(evento)


@contextlib.contextmanager
def contando_as_contas():
    """Quantas vezes a API fez a busca de verdade (e com que texto): uma resposta que veio da memória não passa por aqui."""
    original, buscas = api.buscar_detalhado, []

    def contada(catalogo, item, *args, **kwargs):
        buscas.append(item)
        return original(catalogo, item, *args, **kwargs)

    api.buscar_detalhado = contada
    try:
        yield buscas
    finally:
        api.buscar_detalhado = original


def resposta_de_antes_do_cache(catalogo, cep, uf, item, todos=False):
    """A resposta que a API dava antes do cache (o código antigo, copiado): o cache não pode mudar nenhuma palavra dela."""
    b = busca.buscar_detalhado(catalogo, item, incluir_so_citam=todos)
    relatorio = cruzar_multiplos_produtos([b.produtos])
    relatorio.sort(key=lambda g: (-len(g["opcoes_de_compra"]), busca.sem_acento(g["produto_base"])))
    return {"status": "sucesso", "cep": cep, "uf": uf, "item": item, "mercados_consultados": sorted({p["supermercado"] for p in b.produtos}), "ocultos": b.ocultos_so_citam + b.ocultos_pelo_limite,
            "ocultos_so_citam": b.ocultos_so_citam, "ocultos_pelo_limite": b.ocultos_pelo_limite, "so_citam_por_mercado": b.so_citam_por_mercado,
            "equivalencia_familias": familias_equivalentes(), "carrinho_comparativo": relatorio}


def como_json(resposta):
    """O que o navegador recebe, com a lista de mercados em ordem fixa (ela sai de um conjunto, sem ordem)."""
    r = json.loads(json.dumps(resposta))
    r["mercados_consultados"] = sorted(r["mercados_consultados"])
    return r


def teste_a_resposta_e_a_mesma_de_antes_do_cache_na_primeira_e_na_repetida():
    with api_de_teste():
        catalogo = api.carregar_catalogo("MG")
        for item, todos in [("arroz", False), ("arroz", True), ("Óleo de soja", False), ("feijão", False), ("zzzz", False), ("", False), ("a", False)]:
            esperado = como_json(resposta_de_antes_do_cache(catalogo, "30130010", "MG", item, todos))
            for vez in ("primeira", "repetida", "repetida de novo"):
                feito = api.buscar_e_comparar(cep="30130010", item=item, todos=todos)
                assert list(feito) == CHAVES_DA_RESPOSTA, (item, vez, list(feito))
                assert como_json(feito) == esperado, (item, todos, vez)
            # e o que chega ao navegador (pelo aplicativo de verdade, com a conversão do FastAPI): igual nas duas vezes
            consulta = f"cep=30130010&item={quote(item)}&todos={'true' if todos else 'false'}"
            status1, _, corpo1 = asyncio.run(pedir("/comparar", consulta))
            status2, _, corpo2 = asyncio.run(pedir("/comparar", consulta))
            assert status1 == status2 == 200 and como_json(json.loads(corpo1)) == como_json(json.loads(corpo2)) == esperado, (item, todos)


def teste_o_todos_traz_os_que_so_citam_e_as_duas_respostas_nao_se_misturam_no_cache():
    # 4 arroz "principais" (mais que o mínimo de 3) e 1 produto que só cita a palavra: sem `todos` ele fica de fora, com `todos` ele entra
    produtos = PEQUENO + [produto(6, "Arroz Parboilizado Camil 1kg"), produto(7, "Arroz Agulhinha Prato Fino 1kg", mercado="Supernosso")]
    with api_de_teste():
        catalogo = busca.indexar(com_secao(com_equivalencia(produtos)))
        api.carregar_catalogo = lambda uf: catalogo

        def ids(r):
            return {o["id"] for g in r["carrinho_comparativo"] for o in g["opcoes_de_compra"]}
        sem = [api.buscar_e_comparar(cep="30130010", item="arroz") for _ in range(2)]
        com = [api.buscar_e_comparar(cep="30130010", item="arroz", todos=True) for _ in range(2)]
        assert ids(sem[0]) == ids(sem[1]) == {1, 2, 6, 7} and sem[0]["ocultos"] == 1, "sem `todos`, o que só cita a palavra (o condicionador) fica de fora"
        assert ids(com[0]) == ids(com[1]) == {1, 2, 3, 6, 7} and com[0]["ocultos"] == 0, "com `todos`, ele entra, também na resposta repetida"
        for r, todos in [(sem[1], False), (com[1], True)]:
            assert como_json(r) == como_json(resposta_de_antes_do_cache(catalogo, "30130010", "MG", "arroz", todos))


def teste_a_busca_repetida_nao_refaz_a_conta_e_buscas_iguais_escritas_diferente_dividem_a_resposta():
    with api_de_teste() as log, contando_as_contas() as contas:
        for digitado in ["arroz", "Arroz", "  arroz  ", "ARROZ,", "arroz arroz", "árroz", "arroz"]:
            api.buscar_e_comparar(cep="30130010", item=digitado)
        assert contas == ["arroz"], f"a busca rodou {len(contas)} vezes: {contas}"
        api.buscar_e_comparar(cep="30130010", item="arroz", todos=True)
        api.buscar_e_comparar(cep="30130010", item="arroz", todos=True)
        assert len(contas) == 2, "`todos` é outra busca (traz os que só citam a palavra)"
        api.buscar_e_comparar(cep="30130010", item="óleo de soja")
        api.buscar_e_comparar(cep="30130010", item="oleo soja")
        assert len(contas) == 3
        saida = log.getvalue()
        assert saida.count("[resposta guardada]") == 8, "só as repetidas dizem no log que vieram da memória"
        assert saida.count("📡 API Recebeu pedido") == 11 and saida.count("🔍 '") == 11, "e todo pedido segue entrando no log, como antes"
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=" + quote("a " * 4000)))[0] == 200
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=a"))[0] == 200
        assert len(contas) == 4, "os 8 mil caracteres de 'a' e o 'a' são a mesma busca: uma conta só"


def teste_o_cep_de_uma_pessoa_nunca_chega_a_outra_nem_fica_guardado():
    with api_de_teste():
        a = api.buscar_e_comparar(cep="30130-010", item="segredo arroz de quem pediu")
        antes = api.buscar_e_comparar(cep="30130-010", item="arroz")
        b = api.buscar_e_comparar(cep="32607-600", item="Arroz")
        assert (a["cep"], antes["cep"], b["cep"]) == ("30130-010", "30130-010", "32607-600") and b["item"] == "Arroz", "cada um recebe o que ele mesmo mandou"
        assert "30130" not in json.dumps(b), "o CEP de quem buscou antes não está na resposta do outro"
        assert b["carrinho_comparativo"] == antes["carrinho_comparativo"], "a conta, sim, é a mesma"
        # o que fica guardado na memória: a chave é só a busca limpa (as palavras, a UF e o `todos`), sem o CEP e sem o texto como foi digitado
        assert ("MG", ("segredo", "arroz", "quem", "pediu"), False) in api._buscas._guardado and ("MG", ("arroz",), False) in api._buscas._guardado
        guardado = repr([(chave, valor) for chave, (_, _, valor) in api._buscas._guardado.items()]) + repr(list(api._buscas._guardado))
        for proibido in ["30130", "32607", "30130-010", "segredo arroz", "quem pediu", "segredo Arroz"]:
            assert proibido not in guardado, f"o cache guardou {proibido!r}"
        # a resposta de um pedido é um objeto novo: mexer nele não muda a de outro
        antes["cep"], antes["item"] = "outro", "outro"
        assert api.buscar_e_comparar(cep="32607600", item="arroz")["cep"] == "32607600"


def teste_o_codigo_do_cache_nao_enxerga_o_cep():
    fonte = (RAIZ / "api_supabase.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    chamada = [l for l in fonte.splitlines() if "_buscas.obter(" in l]
    assert len(chamada) == 1 and "cep" not in chamada[0].replace("catalogo", ""), chamada
    assert "def _calcular_busca(catalogo, item: str, todos: bool)" in fonte, "a conta que fica guardada recebe só o catálogo, o texto e o `todos`"
    modulo = (RAIZ / "cache_das_buscas.py").read_text(encoding="utf-8")
    codigo = "\n".join(l for l in modulo.splitlines() if not l.lstrip().startswith("#"))
    assert "cep" not in codigo.split('"""', 2)[2].lower(), "o módulo do cache não tem nada do CEP no código"


def teste_o_catalogo_novo_invalida_a_resposta_guardada_e_o_vencido_refaz():
    with api_de_teste(), contando_as_contas() as contas:
        antigo = api.carregar_catalogo("MG")
        preco_antigo = api.buscar_e_comparar(cep="30130010", item="feijao")["carrinho_comparativo"][0]["opcoes_de_compra"][0]["preco_varejo"]
        novo_catalogo = busca.indexar(com_secao(com_equivalencia([{**p, "preco_varejo": 1.99, "preco_atacado": 1.99} if p["id"] == 5 else p for p in PEQUENO])))
        api.carregar_catalogo = lambda uf: novo_catalogo      # a API baixou o catálogo de novo (outro objeto)
        depois = api.buscar_e_comparar(cep="30130010", item="feijao")["carrinho_comparativo"][0]["opcoes_de_compra"][0]["preco_varejo"]
        assert (preco_antigo, depois) == (15.0, 1.99) and len(contas) == 2, "catálogo novo, preço novo na hora (e não 5 minutos depois)"
        api.buscar_e_comparar(cep="30130010", item="feijao")
        assert len(contas) == 2, "e a partir daí a nova resposta fica guardada"
        assert antigo is not novo_catalogo
        # o vencido: com um relógio de teste
        relogio = [100.0]
        api._buscas = CacheDasBuscas(relogio=lambda: relogio[0])
        api.buscar_e_comparar(cep="30130010", item="leite")
        relogio[0] += 299
        api.buscar_e_comparar(cep="30130010", item="leite")
        assert len(contas) == 3
        relogio[0] += 2
        api.buscar_e_comparar(cep="30130010", item="leite")
        assert len(contas) == 4, "passados 5 minutos a conta se refaz"


def teste_a_resposta_guardada_nao_e_alterada_por_quem_a_usa():
    import copy
    with api_de_teste():
        for _ in range(3):
            asyncio.run(pedir("/comparar", "cep=30130010&item=arroz"))
            api.buscar_e_comparar(cep="30130010", item="arroz", origem="lista")
        (_, _, guardada), = api._buscas._guardado.values()
        referencia = copy.deepcopy(guardada.resto)
        for _ in range(3):
            r = api.buscar_e_comparar(cep="32607600", item="arroz")
            assert set(guardada.resto) == set(CHAVES_DA_RESPOSTA[4:]), "o que fica guardado não ganhou as chaves de quem pediu (cep, uf, item)"
            assert "cep" not in guardada.resto and r is not guardada.resto
        assert guardada.resto == referencia, "três pedidos depois, o que estava guardado continua igual"


def teste_a_resposta_da_memoria_conta_na_medicao_de_uso_e_na_cota():
    with api_de_teste():
        api._medidor = medidor = MedidorQueConta()
        for _ in range(3):
            api.buscar_e_comparar(cep="30130010", item="arroz")                      # a 1ª calcula e as outras duas vêm da memória: todas são buscas de alguém
        api.buscar_e_comparar(cep="30130010", item="arroz", origem="lista")            # e a renovação da lista segue sendo outra coisa
        for _ in range(2):
            api.buscar_e_comparar(cep="30130010", item="zzzz")                         # sem resultado, na primeira e na repetida
        api.buscar_e_comparar(cep="30130010", item="zzzz", origem="lista")
        assert medidor.eventos == [EVENTO_BUSCA] * 3 + [EVENTO_ATUALIZACAO_DA_LISTA] + [EVENTO_BUSCA, EVENTO_BUSCA_SEM_RESULTADO] * 2 + [EVENTO_ATUALIZACAO_DA_LISTA], medidor.eventos
    # a cota de pedidos vale para a resposta que vem da memória (ela é a razão de o limite existir: o cache não pode virar um jeito de passar por ele)
    with api_de_teste():
        api._limite_de_buscas.maximo = 3
        statuses = [asyncio.run(pedir("/comparar", "cep=30130010&item=arroz"))[0] for _ in range(5)]
        assert statuses == [200, 200, 200, 429, 429], statuses


def teste_a_busca_pesada_repetida_sai_de_graca():
    """O motivo do cache: a busca de uma letra (a mais pesada que há) repetida custa uma fração da primeira. Num catálogo de 13.500 produtos."""
    with api_de_teste():
        grande = catalogo_grande()
        api.carregar_catalogo = lambda uf: grande
        with contando_as_contas() as contas:
            inicio = time.perf_counter()
            primeira = api.buscar_e_comparar(cep="30130010", item="a")
            custo_da_primeira = time.perf_counter() - inicio
            repetidas = []
            for _ in range(5):
                inicio = time.perf_counter()
                repetida = api.buscar_e_comparar(cep="30130010", item="a")
                repetidas.append(time.perf_counter() - inicio)
        assert len(primeira["carrinho_comparativo"]) > 50, "a busca de teste tem de ser pesada (senão não prova nada)"
        assert len(contas) == 1 and repetida["carrinho_comparativo"] is primeira["carrinho_comparativo"], "a conta rodou uma vez só"
        assert min(repetidas) < custo_da_primeira / 5, f"a repetida levou {min(repetidas) * 1000:.1f} ms; a primeira, {custo_da_primeira * 1000:.1f} ms"


if __name__ == "__main__":
    testes =[v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
