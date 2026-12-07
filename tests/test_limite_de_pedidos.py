"""Testes do limite de pedidos por visitante da API (limite_de_pedidos.py e a ligação em api_supabase.py), sem rede e sem banco.

Rodar com:  python tests/test_limite_de_pedidos.py   (precisa de fastapi, uvicorn, supabase e thefuzz, do requirements.txt)
"""
import asyncio
import contextlib
import io
import json
import os
import sys
import threading
from pathlib import Path

os.environ.setdefault("SUPABASE_KEY", "chave-falsa-so-para-importar")      # a API cria o cliente ao importar
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import limite_de_pedidos as lim  # noqa: E402
import api_supabase as api  # noqa: E402
import busca  # noqa: E402
from equivalencia import com_equivalencia  # noqa: E402
from secoes import com_secao  # noqa: E402


class Relogio:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora


# ============================== a cota ==============================

def teste_deixa_passar_ate_a_cota_e_barra_o_resto():
    r = Relogio()
    limite = lim.LimiteDePedidos(3, 60, relogio=r)
    assert [limite.tentar("a")[0] for _ in range(3)] == [True, True, True]
    liberado, espera = limite.tentar("a")
    assert liberado is False and 59.9 < espera <= 60, espera              # o 1º pedido saiu agora: falta a janela inteira
    assert limite.tentar("a")[0] is False                                  # barrado não ganha cota: segue barrado


def teste_janela_deslizante_libera_aos_poucos_e_nao_de_uma_vez():
    r = Relogio()
    limite = lim.LimiteDePedidos(2, 60, relogio=r)
    assert limite.tentar("a")[0]                                           # t = 0
    r.agora += 40
    assert limite.tentar("a")[0]                                           # t = 40
    r.agora += 10
    liberado, espera = limite.tentar("a")                                  # t = 50: a cota (2) está cheia
    assert liberado is False and abs(espera - 10) < 0.001, espera          # o 1º pedido (t = 0) sai da janela em t = 60
    r.agora += 10                                                          # t = 60
    assert limite.tentar("a")[0] is True                                   # um lugar abriu...
    assert limite.tentar("a")[0] is False                                  # ...só um (o de t = 40 ainda conta)
    r.agora += 100
    assert [limite.tentar("a")[0] for _ in range(2)] == [True, True]       # passada a janela inteira, a cota volta


def teste_cada_visitante_tem_a_sua_cota():
    limite = lim.LimiteDePedidos(1, 60, relogio=Relogio())
    assert limite.tentar("a")[0] and limite.tentar("b")[0] and limite.tentar("c")[0]
    assert limite.tentar("a")[0] is False and limite.tentar("b")[0] is False
    assert limite.visitantes() == 3


def teste_zero_ou_negativo_desliga_o_limite():
    for maximo in (0, -5):
        limite = lim.LimiteDePedidos(maximo, 60, relogio=Relogio())
        assert all(limite.tentar("a")[0] for _ in range(1000))
        assert limite.visitantes() == 0, "desligado, não guarda nada de ninguém"


def teste_a_tabela_de_visitantes_nao_cresce_sem_fim():
    r = Relogio()
    limite = lim.LimiteDePedidos(5, 60, relogio=r, max_visitantes=100)
    for i in range(100):
        limite.tentar(f"v{i}")
    r.agora += 61                                                          # todos já saíram da janela
    limite.tentar("novo")                                                  # passou do teto: poda os que não têm pedido na janela
    assert limite.visitantes() == 1, limite.visitantes()
    for i in range(500):                                                   # e se todos forem recentes? o teto vale mesmo assim, tirando os mais antigos
        limite.tentar(f"w{i}")
    assert limite.visitantes() <= 100, limite.visitantes()
    assert limite.tentar("w499")[0] is True and limite.tentar("w499")[0] is True, "o visitante recente segue com a cota dele"


def teste_visitante_novo_com_a_tabela_cheia_tambem_e_limitado():
    """Um erro que este teste pegou na 1ª versão: com a tabela no teto, a poda tirava o visitante recém-chegado antes de contar o pedido dele, e ele passava sem cota."""
    r = Relogio()
    limite = lim.LimiteDePedidos(2, 60, relogio=r, max_visitantes=3)
    for v in ("a", "b", "c"):
        limite.tentar(v)
    r.agora += 61                                                         # os três antigos saíram da janela, a tabela está no teto
    assert [limite.tentar("novo")[0] for _ in range(3)] == [True, True, False], "o novo tem a cota dele como qualquer um"
    assert limite.visitantes() == 1


def teste_quando_a_tabela_enche_sai_quem_esta_parado_ha_mais_tempo():
    limite = lim.LimiteDePedidos(1, 60, relogio=Relogio(), max_visitantes=3)
    for v in ("a", "b", "c"):
        limite.tentar(v)
    assert limite.tentar("d")[0]                                          # a tabela estava cheia: sai o mais antigo ("a"), entra o "d"
    assert limite.tentar("c")[0] is False, "o recente (c) guardou o pedido dele"
    assert limite.tentar("a")[0] is True, "o antigo foi esquecido (ganhou a cota de volta): é o preço de a memória ter um fim"


def teste_varias_linhas_de_execucao_nao_furam_a_cota():
    import time

    class DequeLento(lim.deque):                                          # alarga a brecha entre "conferir a cota" e "gastar um pedido": sem a trava, as linhas passam juntas
        def append(self, x):
            time.sleep(0.0005)
            super().append(x)

    original, lim.deque = lim.deque, DequeLento
    try:
        limite = lim.LimiteDePedidos(50, 60, relogio=Relogio())
        resultados, trava = [], threading.Lock()

        def pedir():
            for _ in range(40):
                liberado = limite.tentar("a")[0]
                with trava:
                    resultados.append(liberado)

        linhas = [threading.Thread(target=pedir) for _ in range(8)]
        [t.start() for t in linhas]
        [t.join() for t in linhas]
        assert len(resultados) == 320 and sum(resultados) == 50, sum(resultados)      # exatamente a cota, nem um pedido a mais
    finally:
        lim.deque = original


# ============================== quem é o visitante ==============================

def teste_o_visitante_e_um_codigo_que_nao_revela_o_ip():
    sal = b"sal-de-teste-123"
    a = lim.visitante_do_pedido({"cf-connecting-ip": "203.0.113.7"}, "10.0.0.1", sal)
    assert len(a) == 16 and all(c in "0123456789abcdef" for c in a) and "203" not in a and "113" not in a
    assert lim.visitante_do_pedido({"cf-connecting-ip": "203.0.113.7"}, "10.0.0.99", sal) == a, "o mesmo IP é o mesmo visitante"
    assert lim.visitante_do_pedido({"cf-connecting-ip": "203.0.113.8"}, "10.0.0.1", sal) != a
    assert lim.visitante_do_pedido({"cf-connecting-ip": "203.0.113.7"}, "10.0.0.1", b"outro-sal") != a, "com outro sal (outro reinício), o código é outro"


def teste_qual_cabecalho_vale():
    sal = b"s"
    ip = lambda c, d="10.0.0.1": lim.visitante_do_pedido(c, d, sal)  # noqa: E731
    assert ip({"cf-connecting-ip": "1.1.1.1", "x-forwarded-for": "2.2.2.2"}) == ip({"cf-connecting-ip": "1.1.1.1"}), "o do Cloudflare vence"
    assert ip({"x-forwarded-for": "2.2.2.2, 3.3.3.3, 4.4.4.4"}) == ip({"x-forwarded-for": "2.2.2.2"}), "sem ele, o primeiro endereço do x-forwarded-for"
    assert ip({}, "5.5.5.5") == ip({"x-forwarded-for": "5.5.5.5"}), "sem os dois, o endereço direto"
    assert ip({"cf-connecting-ip": "  1.1.1.1  "}) == ip({"cf-connecting-ip": "1.1.1.1"}), "espaços não mudam o visitante"
    assert ip({}, "") == ip({}, ""), "sem nenhuma informação, um visitante só (todos juntos), e não um erro"
    assert len(ip({"x-forwarded-for": "x" * 5000})) == 16, "um cabeçalho gigante não quebra nem pesa"
    assert ip({"x-forwarded-for": "x" * 64 + "a"}) == ip({"x-forwarded-for": "x" * 64 + "b"}), "só os 64 primeiros caracteres contam (um IP de verdade tem até 45): o cabeçalho é cortado antes de ser embaralhado"


def teste_segundos_para_esperar_e_variavel_de_ambiente():
    assert lim.segundos_para_esperar(0.2) == "1" and lim.segundos_para_esperar(59.1) == "60" and lim.segundos_para_esperar(60) == "60" and lim.segundos_para_esperar(0) == "1"
    nome = "LIMITE_DE_TESTE_XYZ"
    os.environ.pop(nome, None)
    assert lim.limite_do_ambiente(nome, 240) == 240
    for valor, esperado in (("100", 100), ("0", 0), (" 50 ", 50), ("muito", 240), ("", 240), ("12.5", 240)):
        os.environ[nome] = valor
        assert lim.limite_do_ambiente(nome, 240) == esperado, (valor, lim.limite_do_ambiente(nome, 240))
    os.environ.pop(nome, None)


# ============================== na API de verdade (pedidos HTTP simulados, sem rede) ==============================

PRODUTOS = [{"id": 1, "nome": "Arroz Branco Camil Tipo 1 5kg", "supermercado": "Atacadao", "termo": "arroz", "unidade": "un", "preco_varejo": 25.9, "preco_atacado": 25.9, "quantidade_atacado": 1, "atualizado_em": "2026-12-07T10:00:00+00:00"},
            {"id": 2, "nome": "Arroz Branco Camil Tipo 1 5kg", "supermercado": "Supernosso", "termo": "arroz", "unidade": "un", "preco_varejo": 27.5, "preco_atacado": 27.5, "quantidade_atacado": 1, "atualizado_em": "2026-12-07T10:00:00+00:00"}]


async def pedir(caminho, consulta="", cabecalhos=None):
    """Faz um pedido GET direto no aplicativo (sem servidor): devolve (status, cabecalhos em minúsculas, corpo)."""
    escopo = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http", "path": caminho, "raw_path": caminho.encode(), "query_string": consulta.encode(),
              "headers": [(k.lower().encode(), v.encode()) for k, v in {"origin": "https://econolista.com.br", **(cabecalhos or {})}.items()], "client": ("198.51.100.1", 5000), "server": ("teste", 80)}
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
    def __init__(self):
        self.contados = []

    def contar(self, evento):
        self.contados.append(evento)


@contextlib.contextmanager
def api_de_teste(buscas=3, historicos=2):
    """A API com um catálogo pequeno, sem banco, e os limites baixos para o teste (mexe nos objetos que a API já usa e desfaz no fim)."""
    guardado = (api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo, api._limite_de_historicos.maximo)
    catalogo = busca.indexar(com_secao(com_equivalencia(PRODUTOS)))
    api.carregar_catalogo, api.obter_uf_pelo_cep = (lambda uf: catalogo), (lambda cep: "MG")
    api._medidor = MedidorFalso()
    api._limite_de_buscas.maximo, api._limite_de_historicos.maximo = buscas, historicos
    api._limite_de_buscas._pedidos.clear()
    api._limite_de_historicos._pedidos.clear()
    try:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            yield api._medidor, log
    finally:
        api.carregar_catalogo, api.obter_uf_pelo_cep, api._medidor, api._limite_de_buscas.maximo, api._limite_de_historicos.maximo = guardado
        api._limite_de_buscas._pedidos.clear()
        api._limite_de_historicos._pedidos.clear()


def teste_a_busca_passa_ate_a_cota_e_depois_responde_429_legivel_pelo_navegador():
    with api_de_teste(buscas=3) as (medidor, log):
        visitante = {"cf-connecting-ip": "203.0.113.50"}
        respostas = [asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", visitante)) for _ in range(4)]
        assert [r[0] for r in respostas] == [200, 200, 200, 429], [r[0] for r in respostas]
        status, cab, corpo = respostas[3]
        assert int(cab["retry-after"]) >= 1 and cab["access-control-allow-origin"] == "*", cab           # o navegador consegue ler a recusa (sem CORS ele veria só "falha de rede")
        assert "Muitos pedidos" in json.loads(corpo)["detail"]
        assert len(json.loads(respostas[0][2])["carrinho_comparativo"]) == 1 and medidor.contados.count("busca") == 3, medidor.contados     # o barrado não entra na medição de uso
        assert "Limite de pedidos: 1 pedido(s) barrado(s)" in log.getvalue() and "203.0.113.50" not in log.getvalue(), "o log diz que barrou, e não diz quem"


def teste_outro_visitante_nao_e_afetado():
    with api_de_teste(buscas=2):
        for _ in range(3):
            asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", {"cf-connecting-ip": "203.0.113.50"}))
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", {"cf-connecting-ip": "203.0.113.50"}))[0] == 429
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", {"cf-connecting-ip": "203.0.113.51"}))[0] == 200


def teste_historico_tem_a_sua_propria_cota_e_conta_o_pedido_errado_tambem():
    with api_de_teste(buscas=50, historicos=2):
        visitante = {"cf-connecting-ip": "203.0.113.60"}
        estados = [asyncio.run(pedir("/historico", "chaves=isto-nao-e-uma-chave", visitante))[0] for _ in range(3)]
        assert estados == [400, 400, 429], estados                                 # pedido inválido gasta cota (senão o limite não protegeria dos lixos)
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", visitante))[0] == 200, "a cota do histórico não é a da busca"


def teste_a_saude_nunca_e_limitada():
    with api_de_teste(buscas=1, historicos=1):
        visitante = {"cf-connecting-ip": "203.0.113.70"}
        asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", visitante))
        assert asyncio.run(pedir("/comparar", "cep=30130010&item=arroz", visitante))[0] == 429
        assert all(asyncio.run(pedir("/saude", "origem=site", visitante))[0] == 200 for _ in range(30)), "o monitor e a abertura do site seguem passando"


def teste_a_cota_normal_de_uso_nao_atrapalha_ninguem():
    """Os valores de verdade: 240 buscas e 120 históricos por minuto por visitante, ou seja, muito acima do que uma pessoa faz (uma lista de 100 itens se renova em 100 pedidos)."""
    assert api._limite_de_buscas.maximo == 240 and api._limite_de_historicos.maximo == 120 and api._limite_de_buscas.janela == 60.0
    fonte = (Path(__file__).resolve().parent.parent / "api_supabase.py").read_text(encoding="utf-8")
    assert 'dependencies=[Depends(_limitar(_limite_de_buscas))])\ndef buscar_e_comparar' in fonte.replace("\r\n", "\n")
    assert 'dependencies=[Depends(_limitar(_limite_de_historicos))])\ndef historico_de_precos' in fonte.replace("\r\n", "\n")
    assert '@app.api_route("/saude"' in fonte and 'dependencies' not in fonte.split('@app.api_route("/saude"')[1].split("def saude")[0]


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
