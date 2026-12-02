"""A seção (a categoria) de cada produto, para o filtro "Categoria" do site.

A categoria que cada mercado escreve não serve: o Super ABC não manda nenhuma, e os outros três usam nomes diferentes ("Mercearia > Massas e molhos > Molho de tomate"
no Atacadão, "Mercearia > Molhos e Condimentos > Molho de Tomate" no Supernosso). O que serve é o GRUPO do termo da lista de produtos de onde o produto veio (a coluna `termo`
do banco): "tomate" é Hortifrúti, "molho de tomate" e "extrato de tomate" são Mercearia. É o mesmo para os quatro mercados, e quem decide é a lista (o campo `grupo` de
dados/lista_de_produtos.json, lista_hortifruti.json e lista_carnes_e_frios.json, lidos pelo mesmo caminho da carga: coletor_vtex.carregar_lista_da_carga).

A API chama `com_secao` ao carregar o catálogo (como faz com a chave de equivalência) e cada produto sai com `secao`. Produto sem termo, ou de um termo que saiu da lista, fica
sem `secao`: o site o põe em "Outros". Nada disso toca o banco. Veja docs/site.md ("Filtro de categoria").
"""
import logging

import coletor_vtex
from busca import sem_acento

_secoes = None          # {termo sem acento: grupo}, lido uma vez por execução da API


def secao_por_termo():
    """{termo sem acento e em minúsculas: nome da seção}, das listas da carga. Se as listas não puderem ser lidas, o filtro some em vez de a API cair."""
    global _secoes
    if _secoes is None:
        try:
            _, termos = coletor_vtex.carregar_lista_da_carga()
            _secoes = {sem_acento(t["termo"]): t["grupo"] for t in termos if t.get("grupo")}
        except Exception as erro:       # lista ausente ou mal formada: a API segue sem categorias
            logging.getLogger("uvicorn.error").warning("⚠️ Categorias indisponíveis (as listas não foram lidas): %s", str(erro)[:150])
            _secoes = {}
    return _secoes


def com_secao(produtos, secoes=None):
    """Cópias dos produtos com `secao` quando o termo dele está nas listas. O produto original não é alterado."""
    secoes = secao_por_termo() if secoes is None else secoes
    saida = []
    for p in produtos:
        secao = secoes.get(sem_acento(p.get("termo") or ""))
        saida.append({**p, "secao": secao} if secao else p)
    return saida
