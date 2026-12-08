"""O cache das buscas (cache_das_buscas.py, docs/seguranca_da_api.md): a mesma busca repetida não refaz a conta. Sem rede, sem banco e sem a API: só a classe.

Rodar com:  python tests/test_cache_das_buscas.py

O que se confere:
- a chave: "Arroz", " arroz " e "arroz arroz" são a mesma busca; outra UF, outra ordem das palavras ou o `todos` são buscas diferentes;
- acerto e erro, a validade (com um relógio de teste), o catálogo novo que invalida tudo, o teto de entradas (sai a que está há mais tempo sem uso);
- uma conta que falha não deixa nada guardado nem trava a busca seguinte;
- várias linhas de execução pedindo o mesmo ao mesmo tempo: a conta roda uma vez; buscas diferentes não esperam umas pelas outras;
- nenhuma sobra na memória: a tabela de "quem está calculando" esvazia e o vencido sai (com ele, o catálogo antigo).
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cache_das_buscas import CacheDasBuscas, chave_da_busca  # noqa: E402


class Relogio:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora


class Contador:
    """Uma 'conta' que lembra quantas vezes rodou."""

    def __init__(self, valor="resposta"):
        self.vezes, self.valor = 0, valor

    def __call__(self):
        self.vezes += 1
        return self.valor


def novo(**extra):
    relogio = Relogio()
    return CacheDasBuscas(relogio=relogio, **extra), relogio


# ============================== a chave ==============================

def teste_a_chave_junta_o_que_da_a_mesma_busca():
    base = chave_da_busca("MG", "arroz", False)
    for igual in ["Arroz", "  arroz  ", "ARROZ,", "arroz arroz", "arroz!", "(arroz)", "Árroz", "arroz\n"]:
        assert chave_da_busca("MG", igual, False) == base, igual
    assert chave_da_busca("MG", "óleo de soja", False) == chave_da_busca("MG", "oleo soja", False), "acento e palavra de ligação não contam"
    assert chave_da_busca("MG", "a " * 4000, False) == chave_da_busca("MG", "a", False), "os 8 mil caracteres de 'a' são a busca de 'a'"
    assert chave_da_busca("MG", "biscoito maizena", False) == chave_da_busca("MG", "biscoito maisena", False), "as duas grafias da maizena são uma busca só"
    assert chave_da_busca("MG", "x " * 30 + "y", False) == chave_da_busca("MG", "x y", False)


def teste_a_chave_separa_o_que_muda_o_resultado():
    base = chave_da_busca("MG", "arroz integral", False)
    assert chave_da_busca("MG", "integral arroz", False) != base, "a ordem conta: o nome do produto tem de começar pela primeira palavra"
    assert chave_da_busca("MG", "arroz integral", True) != base, "`todos` (o botão 'Mostrar também') traz outros produtos"
    assert chave_da_busca("BR", "arroz integral", False) != base, "outra UF, outro catálogo"
    assert chave_da_busca("MG", "arroz", False) != base
    assert chave_da_busca("MG", "arroz integral", 1) == chave_da_busca("MG", "arroz integral", True), "o `todos` entra como verdadeiro ou falso"
    assert chave_da_busca("MG", "", False) == chave_da_busca("MG", "   ", False) == ("MG", (), False), "busca vazia: uma chave só"
    # a chave não leva o texto digitado (nem o CEP, que nem chega aqui): só as palavras limpas
    assert "Arroz" not in str(chave_da_busca("MG", "Arroz!!", False)) and "!" not in str(chave_da_busca("MG", "Arroz!!", False))


# ============================== acerto, erro e validade ==============================

def teste_a_segunda_busca_igual_nao_refaz_a_conta():
    cache, _ = novo()
    catalogo, conta = [1, 2, 3], Contador({"produtos": 3})
    valor, da_memoria = cache.obter("k", catalogo, conta)
    assert (valor, da_memoria, conta.vezes) == ({"produtos": 3}, False, 1)
    valor2, da_memoria = cache.obter("k", catalogo, conta)
    assert (da_memoria, conta.vezes) == (True, 1) and valor2 is valor, "a segunda vem da memória, o mesmo objeto, sem rodar a conta"
    cache.obter("outra", catalogo, conta)
    assert conta.vezes == 2, "outra chave é outra conta"
    assert len(cache) == 2


def teste_vale_ate_a_validade_e_nem_um_instante_a_mais():
    cache, relogio = novo(validade=300)
    catalogo, conta = [], Contador()
    cache.obter("k", catalogo, conta)
    relogio.agora += 299.9
    assert cache.obter("k", catalogo, conta)[1] is True and conta.vezes == 1
    relogio.agora += 0.1                        # 300 s depois de calculada
    assert cache.obter("k", catalogo, conta)[1] is False and conta.vezes == 2, "venceu: refaz a conta"
    relogio.agora += 299.9
    assert cache.obter("k", catalogo, conta)[1] is True, "e a validade conta de novo a partir da nova conta"
    # acertar NÃO renova a validade (senão uma busca muito repetida nunca veria o catálogo novo... e o preço velho ficaria para sempre)
    cache2, relogio2 = novo(validade=300)
    conta2 = Contador()
    cache2.obter("k", catalogo, conta2)
    for _ in range(5):
        relogio2.agora += 70
        cache2.obter("k", catalogo, conta2)
    assert conta2.vezes == 2, "350 s depois da primeira conta, mesmo com acertos no meio, a conta refez"


def teste_catalogo_novo_invalida_a_resposta_guardada():
    cache, _ = novo()
    antigo, conta = ["produto a R$ 10"], Contador()
    cache.obter("k", antigo, conta)
    assert cache.obter("k", antigo, conta)[1] is True
    novo_catalogo = ["produto a R$ 8"]                   # a API baixou o catálogo de novo (outro objeto)
    assert cache.obter("k", novo_catalogo, conta)[1] is False and conta.vezes == 2, "catálogo novo: a conta refaz, mesmo dentro da validade"
    igual_mas_outro = list(novo_catalogo)
    assert igual_mas_outro == novo_catalogo and cache.obter("k", igual_mas_outro, conta)[1] is False, "vale o MESMO OBJETO (is), não um catálogo parecido"
    assert cache.obter("k", igual_mas_outro, conta)[1] is True


def teste_o_teto_tira_a_que_esta_ha_mais_tempo_sem_uso():
    cache, relogio = novo(limite=3)
    catalogo, conta = [], Contador()
    for chave in "abc":
        cache.obter(chave, catalogo, conta)
        relogio.agora += 1
    cache.obter("a", catalogo, conta)                   # "a" foi usada de novo: "b" é agora a mais antiga sem uso
    cache.obter("d", catalogo, conta)                   # entra a 4ª: sai "b"
    assert len(cache) == 3 and conta.vezes == 4
    antes = conta.vezes
    for chave in "acd":
        assert cache.obter(chave, catalogo, conta)[1] is True, chave
    assert conta.vezes == antes
    assert cache.obter("b", catalogo, conta)[1] is False, "a que ficou mais tempo sem uso foi a que saiu"
    # nunca passa do teto, nem com milhares de buscas diferentes (alguém varrendo palavras para esvaziar o cache)
    for i in range(2000):
        cache.obter(f"k{i}", catalogo, conta)
    assert len(cache) == 3


def teste_o_vencido_sai_da_memoria_junto_com_o_catalogo_antigo():
    cache, relogio = novo(validade=300, limite=100)
    antigo = ["catalogo antigo"] * 1000
    cache.obter("k1", antigo, Contador())
    cache.obter("k2", antigo, Contador())
    relogio.agora += 300                                # exatamente a validade: já venceu
    assert len(cache) == 2, "o vencido só sai quando alguém guarda outra coisa (ou o lê)"
    atual = ["catalogo atual"]
    cache.obter("k3", atual, Contador())
    assert len(cache) == 1, "ao guardar uma resposta nova, as vencidas saem (e a referência ao catálogo antigo com elas)"
    assert all(entrada[1] is atual for entrada in cache._guardado.values())


# ============================== falha e concorrência ==============================

def teste_conta_que_falha_nao_guarda_nada_nem_trava():
    cache, _ = novo()
    catalogo = []

    def quebrada():
        raise RuntimeError("falhou no meio")

    for _ in range(2):
        try:
            cache.obter("k", catalogo, quebrada)
            assert False, "o erro tem de subir (a API responde 500, como antes)"
        except RuntimeError:
            pass
    assert len(cache) == 0 and cache._calculando == {}, "nada guardado pela metade e ninguém ficou 'calculando'"
    conta = Contador()
    assert cache.obter("k", catalogo, conta) == ("resposta", False), "e a busca seguinte funciona"


def teste_muita_gente_pedindo_o_mesmo_ao_mesmo_tempo_calcula_uma_vez():
    cache, _ = novo()
    catalogo, saida = [], []
    chegaram, solta = threading.Barrier(8), threading.Event()
    vezes = []

    def conta():
        vezes.append(1)
        solta.wait(5)                                   # a conta demora: todos os outros chegam enquanto ela roda
        return {"conta": len(vezes)}

    def pedinte():
        chegaram.wait(5)
        saida.append(cache.obter("k", catalogo, conta))

    linhas = [threading.Thread(target=pedinte) for _ in range(8)]
    for l in linhas:
        l.start()
    time.sleep(0.3)
    solta.set()
    for l in linhas:
        l.join(10)
    assert len(vezes) == 1, f"a conta rodou {len(vezes)} vezes"
    assert len(saida) == 8 and all(v is saida[0][0] for v, _ in saida), "todos receberam o mesmo resultado"
    assert sorted(da_memoria for _, da_memoria in saida) == [False] + [True] * 7, "um calculou e sete usaram"
    assert cache._calculando == {}, "a fila de quem calcula esvaziou"


def teste_buscas_diferentes_nao_esperam_umas_pelas_outras():
    """Uma busca pesada (lenta) não pode segurar uma busca leve que chega durante ela."""
    cache, _ = novo()
    catalogo = []
    pesada_rodando, libera_pesada = threading.Event(), threading.Event()
    resultado = {}

    def pesada():
        pesada_rodando.set()
        assert libera_pesada.wait(10), "a busca pesada ficou presa"
        return "pesada"

    t = threading.Thread(target=lambda: resultado.update(pesada=cache.obter("a", catalogo, pesada)))
    t.start()
    assert pesada_rodando.wait(5)
    inicio = time.monotonic()
    leve = cache.obter("arroz", catalogo, lambda: "leve")      # chega com a pesada ainda calculando
    assert leve == ("leve", False) and time.monotonic() - inicio < 1, "a busca leve não esperou pela pesada"
    libera_pesada.set()
    t.join(10)
    assert resultado["pesada"] == ("pesada", False)
    assert cache._calculando == {}


def teste_quem_espera_uma_conta_que_falha_tenta_a_sua():
    """Se a conta de quem estava na frente quebra, o que esperava calcula por conta própria (e não leva o erro do outro nem fica sem resposta)."""
    cache, _ = novo()
    catalogo, comecou, libera = [], threading.Event(), threading.Event()
    resultado = {}

    def quebra():
        comecou.set()
        libera.wait(5)
        raise RuntimeError("a primeira falhou")

    def primeira():
        try:
            cache.obter("k", catalogo, quebra)
        except RuntimeError as erro:
            resultado["erro"] = str(erro)

    def segunda():
        resultado["segunda"] = cache.obter("k", catalogo, lambda: "certa")

    t1 = threading.Thread(target=primeira)
    t1.start()
    assert comecou.wait(5)
    t2 = threading.Thread(target=segunda)
    t2.start()
    time.sleep(0.2)                                     # a segunda chega e fica esperando a primeira
    libera.set()
    t1.join(10), t2.join(10)
    assert resultado == {"erro": "a primeira falhou", "segunda": ("certa", False)}, resultado
    assert cache._calculando == {}


def teste_o_cache_e_o_que_a_api_usa_com_estes_numeros():
    import cache_das_buscas as c
    assert c.VALIDADE_SEGUNDOS == 300 and c.LIMITE_DE_BUSCAS == 100, "mexer nestes números é decisão (docs/seguranca_da_api.md)"
    padrao = CacheDasBuscas()
    assert padrao.validade == 300 and padrao.limite == 100


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
