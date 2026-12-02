"""Testes das seções (categorias) do filtro do site (secoes.py e a ligação com a API), sem rede e sem banco.

Rodar com:  python tests/test_secoes.py   (precisa de fastapi, uvicorn, supabase e thefuzz, do requirements.txt)
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("SUPABASE_KEY", "chave-falsa-so-para-importar")      # a API cria o cliente ao importar
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import secoes  # noqa: E402
import api_supabase as api  # noqa: E402
from test_api_catalogo import BancoFalso  # noqa: E402

# as categorias que a pessoa vê no filtro: uma lista fechada, para um erro de digitação numa lista de termos não criar uma categoria nova
SECOES = {"Bebê", "Bebidas", "Café, chá e matinais", "Carnes e congelados", "Higiene", "Hortifrúti", "Laticínios e frios", "Limpeza", "Mercearia", "Pet"}
LISTAS = ("lista_de_produtos.json", "lista_hortifruti.json", "lista_carnes_e_frios.json")


def teste_todo_termo_das_listas_tem_uma_secao_conhecida():
    termos = []
    for arquivo in LISTAS:
        termos += json.loads((RAIZ / "dados" / arquivo).read_text(encoding="utf-8"))["termos"]
    assert len(termos) == 138
    fora = [(t["termo"], t.get("grupo")) for t in termos if t.get("grupo") not in SECOES]
    assert not fora, f"termo sem categoria conhecida: {fora}"
    assert {t["grupo"] for t in termos} == SECOES, "toda categoria da lista fechada tem ao menos um termo (senão ela sobra aqui)"


def teste_a_secao_vem_da_lista_da_carga_e_nao_de_outro_caminho():
    from busca import sem_acento
    bruto = secoes.secao_por_termo()
    assert len(bruto) == 138
    mapa = {termo: bruto[sem_acento(termo)] for termo in ("tomate", "molho de tomate", "extrato de tomate", "picanha", "queijo minas", "queijo mussarela", "cerveja", "ração para cães", "papinha", "café")}
    assert mapa["tomate"] == "Hortifrúti" and mapa["molho de tomate"] == "Mercearia" and mapa["extrato de tomate"] == "Mercearia"
    assert mapa["picanha"] == "Carnes e congelados" and mapa["queijo minas"] == "Laticínios e frios" and mapa["queijo mussarela"] == "Laticínios e frios"
    assert mapa["cerveja"] == "Bebidas" and mapa["ração para cães"] == "Pet" and mapa["papinha"] == "Bebê" and mapa["café"] == "Café, chá e matinais"
    fonte = (RAIZ / "secoes.py").read_text(encoding="utf-8")
    assert "carregar_lista_da_carga()" in fonte and "lista_de_produtos" not in fonte.replace("dados/lista_de_produtos.json, lista_hortifruti.json e lista_carnes_e_frios.json", ""), \
        "as listas são lidas pelo caminho único da carga"


def teste_com_secao_poe_a_secao_do_termo_e_nao_altera_o_original():
    original = [{"nome": "Tomate Italiano Quilo", "termo": "tomate"}, {"nome": "Molho de Tomate Heinz 340g", "termo": "molho de tomate"}, {"nome": "Detergente Ypê 500ml", "termo": "detergente"}]
    copia = [dict(p) for p in original]
    saida = secoes.com_secao(original)
    assert [p["secao"] for p in saida] == ["Hortifrúti", "Mercearia", "Limpeza"]
    assert original == copia and all("secao" not in p for p in original), "o produto original não é alterado"


def teste_termo_com_outra_grafia_ou_sem_termo():
    saida = secoes.com_secao([{"nome": "a", "termo": "TOMATE"}, {"nome": "b", "termo": "Macarrão Instantâneo"}, {"nome": "c", "termo": "macarrao instantaneo"},
                              {"nome": "d", "termo": None}, {"nome": "e"}, {"nome": "f", "termo": "termo que saiu da lista"}, {"nome": "g", "termo": ""}])
    assert [p.get("secao") for p in saida] == ["Hortifrúti", "Mercearia", "Mercearia", None, None, None, None]
    assert all("secao" not in p for p in saida[3:]), "sem termo conhecido, o produto fica sem a chave `secao` (o site o põe em Outros)"


def teste_o_catalogo_da_api_traz_a_secao_de_cada_produto_nos_quatro_mercados():
    banco = BancoFalso(0)
    banco.linhas = [
        {"id": 1, "nome": "Tomate Italiano Quilo", "supermercado": "Atacadao", "termo": "tomate", "unidade": "kg", "preco_varejo": 17.9, "categoria": "Hortifrúti > Legumes"},
        {"id": 2, "nome": "Extrato De Tomate Elefante 300g", "supermercado": "Super ABC", "termo": "extrato de tomate", "unidade": "un", "preco_varejo": 7.29, "categoria": ""},   # o ABC não manda categoria
        {"id": 3, "nome": "Molho de Tomate Heinz 340g", "supermercado": "Supernosso", "termo": "molho de tomate", "unidade": "un", "preco_varejo": 5.99, "categoria": "Mercearia > Molhos"},
        {"id": 4, "nome": "Produto Antigo 1kg", "supermercado": "Apoio Entrega", "termo": None, "unidade": "un", "preco_varejo": 9.99},
    ]
    anterior = api.supabase
    api.supabase = banco
    try:
        catalogo = api.baixar_catalogo("MG")
    finally:
        api.supabase = anterior
    por_id = {e.produto["id"]: e.produto for e in catalogo}
    assert [por_id[i].get("secao") for i in (1, 2, 3, 4)] == ["Hortifrúti", "Mercearia", "Mercearia", None]
    assert por_id[2]["categoria"] == "" and por_id[1]["categoria"] == "Hortifrúti > Legumes", "a categoria do mercado segue como estava; a seção é um campo à parte"
    assert "secao" not in api.COLUNAS_DO_CATALOGO, "a seção não vem do banco: a API a calcula"


def teste_a_api_nao_cai_se_as_listas_nao_puderem_ser_lidas():
    import coletor_vtex
    guardado = secoes._secoes
    original = coletor_vtex.carregar_lista_da_carga
    try:
        secoes._secoes = None
        coletor_vtex.carregar_lista_da_carga = lambda: (_ for _ in ()).throw(FileNotFoundError("lista sumiu"))
        assert secoes.secao_por_termo() == {}
        assert secoes.com_secao([{"nome": "x", "termo": "tomate"}]) == [{"nome": "x", "termo": "tomate"}]
    finally:
        coletor_vtex.carregar_lista_da_carga = original
        secoes._secoes = guardado


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
