"""Testes da busca (busca.py) e do agrupamento por código de barras (Comparador_inteligente.py), sem rede e sem banco.

Rodar com:  python tests/test_busca_e_comparador.py   (precisa de thefuzz, do requirements.txt)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import busca  # noqa: E402
import Comparador_inteligente as comp  # noqa: E402
import equivalencia as eq  # noqa: E402


def produto(nome, termo=None, mercado="Apoio Entrega", preco=10.0, ean=None):
    return {"nome": nome, "termo": termo, "supermercado": mercado, "preco_varejo": preco, "ean": ean}


def nomes(produtos):
    return [p["nome"] for p in produtos]


# ============================== busca ==============================

def teste_principais_escondem_quem_so_cita():
    catalogo = busca.indexar([
        produto("Arroz Branco Camil 5kg", "arroz"), produto("ARROZ TIO JOAO 1KG", "arroz"), produto("Arroz Parboilizado Prato Fino", "arroz"),
        produto("Condicionador Seda com Arroz Preto 325ml", "condicionador"), produto("Macarrão Bifum de Arroz 200g", "macarrão"),
    ])
    achados, ocultos = busca.buscar(catalogo, "arroz")
    assert nomes(achados) == ["Arroz Branco Camil 5kg", "ARROZ TIO JOAO 1KG", "Arroz Parboilizado Prato Fino"] and ocultos == 2
    assert busca.filtrar(catalogo, "arroz") == achados


def teste_poucos_principais_devolve_tudo_com_os_principais_primeiro():
    catalogo = busca.indexar([
        produto("Condicionador com Arroz Preto", "condicionador"), produto("Arroz Camil 1kg", "arroz"), produto("Biscoito de Arroz Integral", "biscoito"),
        produto("Arroz Tio João 1kg", "arroz"),
    ])
    achados, ocultos = busca.buscar(catalogo, "arroz")      # só 2 principais (< 3): nada some, para a busca não ficar vazia
    assert nomes(achados)[:2] == ["Arroz Camil 1kg", "Arroz Tio João 1kg"] and len(achados) == 4 and ocultos == 0


def teste_marca_ou_produto_fora_da_lista_nao_fica_vazio():
    catalogo = busca.indexar([produto("Leite em Pó Ninho 380g", "leite em pó"), produto("Achocolatado Ninho Soleil", "achocolatado")])
    achados, ocultos = busca.buscar(catalogo, "ninho")
    assert len(achados) == 2 and ocultos == 0


def teste_palavra_curta_nao_vira_prefixo():
    catalogo = busca.indexar([produto("Sal Refinado Cisne 1kg", "sal"), produto("Sal Grosso Lebre 1kg", "sal"), produto("Sal Marinho Kitano", "sal"),
                              produto("Salsicha Hot Dog Sadia", "salsicha"), produto("Salame Italiano Seara", "presunto")])
    achados, ocultos = busca.buscar(catalogo, "sal")
    assert nomes(achados) == ["Sal Refinado Cisne 1kg", "Sal Grosso Lebre 1kg", "Sal Marinho Kitano"] and ocultos == 2


def teste_palavra_longa_vale_como_prefixo():
    catalogo = busca.indexar([produto(f"Arroz Marca {i}", "arroz") for i in range(3)] + [produto("Farinha de Arroz Tio João", "farinha de trigo")])
    assert len(busca.buscar(catalogo, "arro")[0]) == 3


def teste_sem_termo_o_inicio_do_nome_decide():
    # linhas da carga antiga (sem a coluna `termo`) ou de qualquer mercado que não a preencha
    catalogo = busca.indexar([produto(f"Café Marca {i} 500g") for i in range(3)] + [produto("Biscoito Sabor Café com Leite")])
    achados, ocultos = busca.buscar(catalogo, "cafe")
    assert len(achados) == 3 and ocultos == 1


def teste_varias_palavras_e_palavras_de_ligacao():
    catalogo = busca.indexar([produto("Óleo de Soja Liza 900ml", "óleo"), produto("Óleo de Soja Soya 900ml", "óleo"), produto("Óleo Soja Vitaliv 900ml", "óleo"),
                              produto("Óleo de Girassol Liza", "óleo"), produto("Molho de Soja Shoyu", "molho")])
    achados, ocultos = busca.buscar(catalogo, "óleo de soja")          # "de" é ignorado; o termo "óleo" não tem "soja", o nome começa por "óleo"
    assert len(achados) == 3 and ocultos == 0 and all("Soja" in n and n.startswith("Óleo") for n in nomes(achados))
    catalogo = busca.indexar([produto(f"Arroz Integral Marca {i}", "arroz") for i in range(3)] + [produto("Arroz Branco Camil", "arroz")])
    assert len(busca.buscar(catalogo, "arroz integral")[0]) == 3


def teste_termo_com_varias_palavras():
    catalogo = busca.indexar([produto(f"NINHO Leite em Pó {i}", "leite em pó") for i in range(3)] + [produto("Leite Condensado Moça", "leite condensado")])
    achados, ocultos = busca.buscar(catalogo, "leite")          # marca na frente: o termo da lista é que diz o que o produto é
    assert len(achados) == 4                                    # "leite em pó" e "leite condensado" têm a palavra "leite" no termo
    assert len(busca.buscar(catalogo, "leite em po")[0]) == 3                          # e "em" é ignorado na busca


def teste_limite_de_resultados():
    catalogo = busca.indexar([produto(f"Arroz Marca {i}", "arroz") for i in range(1000)])
    achados, ocultos = busca.buscar(catalogo, "arroz")
    assert len(achados) == busca.LIMITE_DE_RESULTADOS == 400 and ocultos == 600
    achados, ocultos = busca.buscar(catalogo, "arroz", limite=10)
    assert len(achados) == 10 and ocultos == 990
    catalogo = busca.indexar([produto(f"Arroz Marca {i}", "arroz") for i in range(3)] + [produto(f"Sopa com Arroz {i}", "sopa") for i in range(10)])
    assert busca.buscar(catalogo, "arroz", limite=5)[1] == 10        # os que só citam (10) + nenhum a mais


def teste_detalhe_dos_que_so_citam_por_mercado():
    catalogo = busca.indexar(
        [produto(f"Arroz Marca {i}", "arroz") for i in range(3)]
        + [produto("Condicionador com Arroz Preto", "condicionador", mercado="Supernosso"), produto("Sopa de Arroz", "sopa", mercado="Super ABC"),
           produto("Biscoito de Arroz", "biscoito", mercado="Supernosso")])
    b = busca.buscar_detalhado(catalogo, "arroz")
    assert len(b.produtos) == 3 and b.ocultos_so_citam == 3 and b.ocultos_pelo_limite == 0
    assert b.so_citam_por_mercado == {"Supernosso": 2, "Super ABC": 1}                      # para o site contar só os mercados que entregam na cidade
    assert busca.buscar(catalogo, "arroz") == (b.produtos, 3)                              # a forma antiga continua igual
    assert all("so_cita" not in p for p in b.produtos)


def teste_pedir_todos_traz_os_que_so_citam_marcados_sem_alterar_o_catalogo():
    catalogo = busca.indexar([produto(f"Arroz Marca {i}", "arroz") for i in range(3)] + [produto("Condicionador com Arroz Preto", "condicionador")])
    b = busca.buscar_detalhado(catalogo, "arroz", incluir_so_citam=True)
    assert nomes(b.produtos) == ["Arroz Marca 0", "Arroz Marca 1", "Arroz Marca 2", "Condicionador com Arroz Preto"]
    assert [p.get("so_cita") for p in b.produtos] == [None, None, None, True]               # só quem apenas cita vem marcado
    assert b.ocultos_so_citam == 0 and b.so_citam_por_mercado == {"Apoio Entrega": 1}
    assert all("so_cita" not in e.produto for e in catalogo)                               # o catálogo em memória não ganhou a marca


def teste_poucos_principais_mostra_tudo_e_ainda_conta_os_que_so_citam():
    catalogo = busca.indexar([produto("Arroz Camil", "arroz"), produto("Condicionador com Arroz Preto", "condicionador")])
    b = busca.buscar_detalhado(catalogo, "arroz")
    assert len(b.produtos) == 2 and b.ocultos_so_citam == 0 and b.so_citam_por_mercado == {"Apoio Entrega": 1}
    assert b.produtos[1].get("so_cita") is True


def teste_o_teto_conta_a_parte():
    catalogo = busca.indexar([produto(f"Arroz Marca {i}", "arroz") for i in range(10)] + [produto("Sopa com Arroz", "sopa")])
    b = busca.buscar_detalhado(catalogo, "arroz", limite=4)
    assert len(b.produtos) == 4 and b.ocultos_so_citam == 1 and b.ocultos_pelo_limite == 6
    assert busca.buscar(catalogo, "arroz", limite=4)[1] == 7
    b = busca.buscar_detalhado(catalogo, "arroz", limite=4, incluir_so_citam=True)
    assert b.ocultos_so_citam == 0 and b.ocultos_pelo_limite == 7


def teste_mucarela_e_mussarela_sao_a_mesma_palavra_na_busca():
    """Nos mercados o queijo vem escrito dos dois jeitos (35 nomes "Muçarela" e 68 "Mussarela" em 26/11/2026)."""
    catalogo = busca.indexar([
        produto("Queijo Muçarela Fatiado Itambé 150g", "queijo mussarela", "Supernosso"), produto("Queijo Mussarela Cristaulat Peça 1Kg", "queijo mussarela", "Apoio Entrega"),
        produto("Mucarela Nacon Tranc 1Kg", "queijo mussarela", "Supernosso"), produto("Muçarela Apreço Fatiada 150g", "queijo mussarela", "Apoio Entrega"),
        produto("Pizza Mussarela Sadia 460g", "pizza"),
    ])
    todos = {"Queijo Muçarela Fatiado Itambé 150g", "Queijo Mussarela Cristaulat Peça 1Kg", "Mucarela Nacon Tranc 1Kg", "Muçarela Apreço Fatiada 150g"}
    for digitado in ("mussarela", "muçarela", "mucarela", "MUÇARELA", "queijo muçarela", "queijo mussarela"):
        assert set(nomes(busca.buscar_detalhado(catalogo, digitado).produtos)) >= (todos if "queijo" not in digitado else todos - {"Mucarela Nacon Tranc 1Kg", "Muçarela Apreço Fatiada 150g"}), digitado
    assert nomes(busca.buscar_detalhado(catalogo, "mussarela").produtos) == nomes(busca.buscar_detalhado(catalogo, "muçarela").produtos)
    # "Mussarela" de outro produto (a pizza) segue sendo outra coisa: a grafia só junta as duas escritas, não as palavras
    assert "Pizza Mussarela Sadia 460g" not in nomes(busca.buscar_detalhado(catalogo, "queijo muçarela").produtos)


def teste_maizena_e_maisena_sao_a_mesma_palavra_na_busca():
    """Nos mercados a mesma marca vem escrita dos dois jeitos (16 nomes "Maizena" e 5 "Maisena" no catálogo de 12/11/2026)."""
    catalogo = busca.indexar([
        produto("Biscoito Maizena Aymoré Pacote 170g", "biscoito maisena"), produto("Biscoito Maisena Aymoré Pacote 170g", "biscoito maisena", "Super ABC"),
        produto("Biscoito Marilan Maizena 140g", "biscoito maisena", "Atacadão"), produto("Biscoito Maisena Laminado Mabel 300g", "biscoito maisena", "Atacadão"),
        produto("Creme de Arroz Maizena Duryea 200g", "creme de arroz"),
    ])
    todos = {"Biscoito Maizena Aymoré Pacote 170g", "Biscoito Maisena Aymoré Pacote 170g", "Biscoito Marilan Maizena 140g", "Biscoito Maisena Laminado Mabel 300g"}
    for digitado in ("biscoito maisena", "biscoito maizena", "BISCOITO MAIZENA", "maisena aymore", "maizena aymore"):
        achados = busca.buscar_detalhado(catalogo, digitado).produtos
        assert set(nomes(achados)) >= ({"Biscoito Maizena Aymoré Pacote 170g", "Biscoito Maisena Aymoré Pacote 170g"} if "aymore" in digitado else todos), (digitado, nomes(achados))
    # as duas grafias dão exatamente o mesmo resultado
    assert nomes(busca.buscar_detalhado(catalogo, "maisena").produtos) == nomes(busca.buscar_detalhado(catalogo, "maizena").produtos)
    # o termo da lista também vale nas duas grafias: o produto do termo "biscoito maizena" é principal quando se digita "maisena"
    com_termo = busca.indexar([produto("Biscoito Maizena Aymoré 170g", "biscoito maizena"), produto("Biscoito Maizena Piraquê 175g", "biscoito maizena"),
                               produto("Biscoito Maizena Vilma 170g", "biscoito maizena"), produto("Pó Maizena Culinária 200g", "amido")])
    achados = busca.buscar_detalhado(com_termo, "maisena")
    assert len(achados.produtos) == 3 and achados.ocultos_so_citam == 1, (nomes(achados.produtos), achados.ocultos_so_citam)


def teste_a_grafia_unica_vale_so_na_busca_e_nao_altera_nomes_nem_historico():
    """`sem_acento` alimenta as chaves do histórico de preços (Super ABC) e as regras de equivalência: não pode trocar "maizena" por "maisena"."""
    assert busca.sem_acento("Biscoito Maizena Aymoré") == "biscoito maizena aymore"
    produtos = [produto("Biscoito Maizena Aymoré Pacote 170g", "biscoito maisena")]
    catalogo = busca.indexar(produtos)
    achados = busca.buscar_detalhado(catalogo, "maisena").produtos
    assert achados[0]["nome"] == "Biscoito Maizena Aymoré Pacote 170g"                     # o nome que volta é o do mercado
    assert produtos[0]["nome"] == "Biscoito Maizena Aymoré Pacote 170g"                    # e o produto original não é tocado
    import historico
    assert historico.normalizar_nome("Biscoito Maizena Aymoré") == "biscoito maizena aymore"
    assert historico.chave_origem("Biscoito Maizena Aymoré") != historico.chave_origem("Biscoito Maisena Aymoré")      # a chave do histórico continua por nome exato
    import equivalencia
    assert equivalencia.equivalencia("Biscoito Maizena Aymoré Pacote 170g").chave == equivalencia.equivalencia("Biscoito Maisena Aymoré Pacote 170g").chave


def teste_acento_caixa_e_busca_vazia():
    catalogo = busca.indexar([produto(f"FEIJÃO CARIOCA {i}", "feijão") for i in range(3)])
    assert len(busca.buscar(catalogo, "Feijao")[0]) == 3 and len(busca.buscar(catalogo, "FEIJÃO")[0]) == 3
    assert busca.buscar(catalogo, "   ") == ([], 0) and busca.buscar(catalogo, "") == ([], 0)
    assert busca.buscar(catalogo, "xyz")[0] == []


# ============================== agrupamento por EAN ==============================

def teste_mesmo_ean_junta_nomes_diferentes():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Arroz Branco Camil Tipo 1 5kg", mercado="Apoio Entrega", preco=24.99, ean="7896006711155"),
        produto("Arroz Camil Seleções 5 kg Pacote", mercado="Atacadao", preco=22.5, ean="7896006711155"),
        produto("ARROZ CAMIL T1 5KG", mercado="Supernosso", preco=24.99, ean="7896006711155"),
    ]])
    assert len(grupos) == 1 and grupos[0]["ean"] == "7896006711155"
    assert [o["supermercado"] for o in grupos[0]["opcoes_de_compra"]] == ["Atacadao", "Apoio Entrega", "Supernosso"]     # do mais barato
    assert grupos[0]["vencedor_preco_baixo"] == "Atacadao"


def teste_ean_com_zero_a_esquerda_e_o_mesmo():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Café em Pó Coffee++ Caparao 250g", mercado="Apoio Entrega", ean="0630941446201"),
        produto("Café em Pó Coffee++ Caparao 250g", mercado="Supernosso", ean="630941446201"),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 2


def teste_mesmo_ean_com_medidas_diferentes_nao_junta():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Refrigerante Mate Couro 200ml", mercado="Apoio Entrega", ean="7896478801361"),
        produto("Refrigerante Mate Couro 1L", mercado="Atacadao", ean="7896478801361"),     # EAN repetido por engano no cadastro
    ]])
    assert len(grupos) == 2


def teste_ean_diferente_com_nome_so_parecido_nao_junta():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Cerveja Heineken Zero 250ml", mercado="Atacadao", ean="7896045507429"),
        produto("Cerveja Heineken Garrafa 250ml", mercado="Apoio Entrega", ean="7896045506132"),
        produto("Refrigerante Laranja Fanta Garrafa 200ml", mercado="Apoio Entrega", ean="78936478"),
        produto("Refrigerante Guaraná Antarctica 200ml", mercado="Supernosso", ean="7891991014908"),
    ]])
    assert len(grupos) == 4                                                                # antes, a similaridade de nome juntava esses pares


def teste_ean_diferente_com_nome_identico_em_mercados_diferentes_junta():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Refrigerante Pepsi Lata 350ml", mercado="Apoio Entrega", preco=3.09, ean="7892840800628"),
        produto("Refrigerante Pepsi Lata 350ml", mercado="Supernosso", preco=3.29, ean="7892840800079"),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 2


def teste_nome_identico_no_mesmo_mercado_nao_junta():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Refrigerante Pepsi Lata 350ml", mercado="Apoio Entrega", ean="7892840800628"),
        produto("Refrigerante Pepsi Lata 350ml", mercado="Apoio Entrega", ean="7892840800079"),      # dois cadastros no mesmo mercado: produtos distintos ali
        produto("Refrigerante Pepsi Lata 350ml", mercado="Supernosso", ean="7892840800555"),
    ]])
    assert len(grupos) == 2                                                    # o Supernosso se junta a um dos dois do Apoio; o outro fica sozinho


def teste_sem_ean_entra_no_grupo_parecido_pelo_nome():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Arroz Branco Camil Tipo 1 5kg", mercado="Apoio Entrega", preco=24.99, ean="7896006711155"),
        produto("Arroz Camil Tipo 1 5kg", mercado="Super ABC", preco=26.0),                           # robô do Super ABC: sem EAN
        produto("Arroz Camil Tipo 1 1kg", mercado="Super ABC", preco=6.0),                            # outra medida: grupo próprio
    ]])
    assert len(grupos) == 2
    cinco = next(g for g in grupos if len(g["opcoes_de_compra"]) == 2)
    assert {o["supermercado"] for o in cinco["opcoes_de_compra"]} == {"Apoio Entrega", "Super ABC"} and cinco["ean"] == "7896006711155"


def teste_so_o_mais_barato_de_cada_mercado():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Feijão Carioca Camil 1kg", mercado="Apoio Entrega", preco=8.5, ean="7896006744115"),
        produto("Feijão Carioca Camil 1 kg", mercado="Apoio Entrega", preco=7.99, ean="7896006744115"),
        produto("Feijão Carioca Camil 1kg", mercado="Atacadao", preco=7.59, ean="7896006744115"),
    ]])
    assert len(grupos) == 1 and [o["preco_varejo"] for o in grupos[0]["opcoes_de_compra"]] == [7.59, 7.99]


def teste_sem_nenhum_ean_continua_como_antes():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Arroz Branco Camil Tipo 1 5kg", mercado="Apoio Entrega", preco=24.9),
        produto("Arroz Camil Tipo 1 5kg", mercado="Atacadao", preco=23.9),
        produto("Feijão Preto Camil 1kg", mercado="Apoio Entrega", preco=8.0),
    ]])
    assert len(grupos) == 2 and "ean" not in grupos[0] and grupos[0]["vencedor_preco_baixo"] == "Atacadao"
    assert comp.cruzar_multiplos_produtos([[]]) == [] and comp.cruzar_multiplos_produtos([]) == []


def teste_grupo_com_ean_tem_id_estavel_igual_ao_codigo_sem_zeros():
    ordem_1 = [
        produto("Café em Pó Coffee++ Caparao 250g", mercado="Apoio Entrega", ean="0630941446201"),
        produto("CAFE CAPARAO COFFEE++ 250G", mercado="Supernosso", ean="630941446201"),
    ]
    g1 = comp.cruzar_multiplos_produtos([ordem_1])[0]
    g2 = comp.cruzar_multiplos_produtos([list(reversed(ordem_1))])[0]
    assert g1["id_do_grupo"] == g2["id_do_grupo"] == "630941446201"
    assert g1["produto_base"] != g2["produto_base"]                  # o nome do grupo depende da ordem; o id não


def teste_grupos_que_dividem_o_ean_ganham_o_tamanho_no_id():
    produtos = [
        produto("Refrigerante Mate Couro 200ml", mercado="Apoio Entrega", ean="7896478801361"),
        produto("Refrigerante Mate Couro 1L", mercado="Atacadao", ean="7896478801361"),          # EAN repetido por engano no cadastro
        produto("Arroz Camil 5kg", mercado="Apoio Entrega", ean="7896006711155"),
    ]
    grupos = comp.cruzar_multiplos_produtos([produtos])
    ids = {g["produto_base"]: g["id_do_grupo"] for g in grupos}
    assert ids["Refrigerante Mate Couro 200ml"] == "7896478801361|200.0ml" and ids["Refrigerante Mate Couro 1L"] == "7896478801361|1000.0ml"
    assert ids["Arroz Camil 5kg"] == "7896006711155"                                              # EAN único: só o código
    assert len({g["id_do_grupo"] for g in grupos}) == 3
    inverso = {g["produto_base"]: g["id_do_grupo"] for g in comp.cruzar_multiplos_produtos([list(reversed(produtos))])}
    assert inverso == ids                                                                         # a ordem dos produtos não muda os ids


def teste_grupo_sem_ean_nao_tem_id_do_grupo():
    grupos = comp.cruzar_multiplos_produtos([[produto("Arroz Camil Tipo 1 5kg", mercado="Super ABC"), produto("Feijão Preto Camil 1kg", mercado="Super ABC")]])
    assert len(grupos) == 2 and all("id_do_grupo" not in g and "ean" not in g for g in grupos)


# ============================== preço por quilo não se mistura com preço de pacote ==============================

def kg(nome, **campos):
    return produto(nome, **campos) | {"unidade": "kg"}


def pacote(nome, **campos):
    return produto(nome, **campos) | {"unidade": "un"}


def teste_preco_por_quilo_nao_junta_com_pacote_pelo_nome():
    # os dois casos reais dos dados de 17/11 que o agrupamento por nome juntava
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Repolho Branco Quilo", mercado="Atacadao", preco=3.49),
        pacote("REPOLHO MISTO 200G", mercado="Supernosso", preco=11.99),
        kg("Cebola Roxa Quilo", mercado="Atacadao", preco=9.99),
        pacote("CEBOLA ROXA ORG 400G", mercado="Supernosso", preco=14.99),
    ]])
    assert len(grupos) == 4 and all(len(g["opcoes_de_compra"]) == 1 for g in grupos)


def teste_preco_por_quilo_nao_junta_com_pacote_pelo_ean():
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Tomate Italiano Quilo", mercado="Atacadao", preco=17.9, ean="2000000000017"),
        pacote("Tomate Italiano Bandeja", mercado="Supernosso", preco=9.5, ean="2000000000017"),     # o mesmo código, vendido de outro jeito
    ]])
    assert sorted(g["id_do_grupo"] for g in grupos) == ["2000000000017|", "2000000000017||kg"]


def teste_ean_diferente_e_nome_identico_nao_junta_quilo_com_pacote():
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Banana Prata", mercado="Atacadao", preco=3.79, ean="2000000000024"),
        pacote("Banana Prata", mercado="Supernosso", preco=7.99, ean="2000000000031"),
    ]])
    assert len(grupos) == 2
    iguais = comp.cruzar_multiplos_produtos([[
        kg("Banana Prata", mercado="Atacadao", preco=3.79, ean="2000000000024"),
        kg("Banana Prata", mercado="Supernosso", preco=7.99, ean="2000000000031"),
    ]])
    assert len(iguais) == 1 and len(iguais[0]["opcoes_de_compra"]) == 2          # por quilo com por quilo continua juntando


def teste_quilo_com_quilo_e_pacote_com_pacote_continuam_juntando():
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Banana Prata Quilo", mercado="Atacadao", preco=3.49),
        kg("Banana Prata Quilo", mercado="Supernosso", preco=7.99),
        pacote("Cebola Orgânica 400g", mercado="Supernosso", preco=7.99),
        pacote("Cebola Orgânica 400g", mercado="Apoio Entrega", preco=8.5),
    ]])
    assert sorted(len(g["opcoes_de_compra"]) for g in grupos) == [2, 2]


def teste_sem_a_unidade_o_item_nao_entra_em_grupo_por_quilo():
    # o robô do Super ABC não informa a unidade: sem a informação, não é por quilo
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Tomate Longa Vida Quilo", mercado="Atacadao", preco=8.99),
        produto("Tomate Longa Vida 500 G (1 A 2 Unidades)", mercado="Super ABC", preco=8.45),
    ]])
    assert len(grupos) == 2
    sem_info = comp.cruzar_multiplos_produtos([[
        produto("Tomate Longa Vida 500g", mercado="Super ABC", preco=8.45),
        pacote("Tomate Longa Vida 500g", mercado="Supernosso", preco=9.0),
    ]])
    assert len(sem_info) == 1                                                    # sem unidade e `un` são do mesmo tipo: juntam


def teste_produto_comum_sem_o_campo_unidade_agrupa_como_sempre():
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Arroz Branco Camil Tipo 1 5kg", mercado="Apoio Entrega", preco=24.99, ean="7896006711155"),
        produto("Arroz Camil Tipo 1 5kg", mercado="Super ABC", preco=26.0),
        produto("Arroz Camil Seleções 5 kg Pacote", mercado="Atacadao", preco=22.5, ean="7896006711155"),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 3 and "|" not in grupos[0]["id_do_grupo"]


def teste_id_do_grupo_por_quilo_nao_muda_o_id_dos_outros():
    grupos = comp.cruzar_multiplos_produtos([[
        kg("Tomate Italiano Quilo", mercado="Atacadao", ean="2000000000017"),
        pacote("Tomate Italiano Bandeja", mercado="Supernosso", ean="2000000000017"),
        pacote("Arroz Camil 5kg", mercado="Apoio Entrega", ean="7896006711155"),
    ]])
    ids = {g["produto_base"]: g["id_do_grupo"] for g in grupos}
    assert ids["Tomate Italiano Quilo"] == "2000000000017||kg" and ids["Tomate Italiano Bandeja"] == "2000000000017|"
    assert ids["Arroz Camil 5kg"] == "7896006711155"                                # EAN único: só o código, como sempre


# ============================== hortifrúti só junta com a mesma chave de equivalência ==============================

def hf(nome, unidade="kg", **campos):
    """Como a API entrega: com a chave de equivalência (hortifrúti) já calculada."""
    p = produto(nome, **campos) | {"unidade": unidade}
    r = eq.equivalencia(nome, unidade=unidade)
    return p | ({"chave_equivalencia": r.chave} if r else {})


def teste_hortifruti_de_variedade_diferente_nao_junta_mesmo_com_nome_parecido():
    # o cartão visto em produção em 18/11/2026: "Batata Doce Quilo" (Atacadão) com "Batata Doce Roxa 500g" (Supernosso)
    grupos = comp.cruzar_multiplos_produtos([[
        hf("Batata Doce Quilo", mercado="Atacadao", preco=3.99),
        hf("Batata Doce Roxa 500g", mercado="Supernosso", preco=7.99),
    ]])
    assert len(grupos) == 2 and all(len(g["opcoes_de_compra"]) == 1 for g in grupos)


def teste_hortifruti_da_mesma_chave_continua_juntando_pelo_nome():
    grupos = comp.cruzar_multiplos_produtos([[
        hf("Banana Prata Quilo", mercado="Atacadao", preco=3.79),
        hf("Banana Prata Sn 1Kg", mercado="Supernosso", preco=7.99),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 2


def teste_hortifruti_nao_junta_com_quem_nao_e_hortifruti():
    grupos = comp.cruzar_multiplos_produtos([[
        hf("Batata Doce Quilo", mercado="Atacadao", preco=3.99),
        hf("Batata Doce Quilo Congelada", mercado="Supernosso", preco=9.99),                      # processado: sem chave de hortifrúti
    ]])
    assert len(grupos) == 2


def teste_hortifruti_com_ean_diferente_so_junta_com_a_mesma_chave():
    separados = comp.cruzar_multiplos_produtos([[
        hf("Batata Doce Roxa", mercado="Atacadao", preco=3.99, ean="2000000000100"),
        hf("Batata Doce Branca", mercado="Supernosso", preco=7.99, ean="2000000000117"),        # 91 de similaridade: abaixo do limite, mas o teste vale pela chave
    ]])
    assert len(separados) == 2
    iguais = comp.cruzar_multiplos_produtos([[
        hf("Banana Prata Quilo", mercado="Atacadao", preco=3.79, ean="2000000000124"),
        hf("Banana Prata Quilo", mercado="Supernosso", preco=7.99, ean="2000000000131"),         # nome idêntico, EAN diferente, mesma chave
    ]])
    assert len(iguais) == 1 and len(iguais[0]["opcoes_de_compra"]) == 2
    # nome IDÊNTICO (100 de similaridade, bem acima do limite de 95) e EAN diferente, mas a chave diz que são outro produto: não junta
    outra_chave = comp.cruzar_multiplos_produtos([[
        hf("Banana Prata Quilo", mercado="Atacadao", preco=3.79, ean="2000000000124"),
        hf("Banana Prata Quilo", mercado="Supernosso", preco=7.99, ean="2000000000131") | {"chave_equivalencia": "hortifruti|banana|nanica||||1000g"},
    ]])
    assert len(outra_chave) == 2
    sem_chave = comp.cruzar_multiplos_produtos([[
        hf("Banana Prata Quilo", mercado="Atacadao", preco=3.79, ean="2000000000124"),
        hf("Banana Prata Quilo", mercado="Supernosso", preco=7.99, ean="2000000000131") | {"chave_equivalencia": None},     # um é hortifrúti e o outro não
    ]])
    assert len(sem_chave) == 2


# ============================== cortes de carne e queijos a peso também só juntam com a mesma chave ==============================

def sem_chave(*produtos):
    return [{k: v for k, v in p.items() if k != "chave_equivalencia"} for p in produtos]


def teste_corte_premium_nao_junta_com_o_comum_mesmo_com_nome_parecido():
    # decisão de 26/11/2026: premium e congelado nunca disputam o "mais barato" com o comum e o fresco
    premium = hf("Picanha Bassi Resfriada 1Kg", mercado="Supernosso", preco=144.99)
    comum = hf("Picanha A Resfriada 1Kg", mercado="Apoio Entrega", preco=69.99)
    assert len(comp.cruzar_multiplos_produtos([sem_chave(premium, comum)])) == 1           # sem a chave, o nome parecido os juntaria (prova de que a trava vale)
    grupos = comp.cruzar_multiplos_produtos([[premium, comum]])
    assert len(grupos) == 2 and all(len(g["opcoes_de_compra"]) == 1 for g in grupos)
    congelado = hf("Picanha Angus Cong 1Kg", mercado="Supernosso", preco=259.99)
    fatiada = hf("Picanha Fatiada 1Kg", mercado="Apoio Entrega", preco=45.99)
    assert len(comp.cruzar_multiplos_produtos([[congelado, fatiada]])) == 2


def teste_queijo_minas_light_ou_de_outro_tipo_nao_junta_com_o_padrao():
    padrao = hf("Queijo Minas Padrão 500g", mercado="Apoio Entrega", preco=40.0)
    light = hf("Queijo Minas Padrão Light 500g", mercado="Supernosso", preco=50.0)
    assert len(comp.cruzar_multiplos_produtos([sem_chave(padrao, light)])) == 1
    assert len(comp.cruzar_multiplos_produtos([[padrao, light]])) == 2
    assert len(comp.cruzar_multiplos_produtos([[padrao, hf("Queijo Minas Frescal 500g", mercado="Supernosso", preco=30.0)]])) == 2


def teste_corte_da_mesma_chave_continua_juntando_pelo_nome():
    grupos = comp.cruzar_multiplos_produtos([[
        hf("Picanha A Resfriada 1Kg", mercado="Apoio Entrega", preco=89.99),
        hf("Picanha A Resfriada 1Kg", mercado="Supernosso", preco=69.99),
        hf("Picanha A Resfriada 1Kg", mercado="Atacadao", preco=79.9),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 3 and "Supernosso" in grupos[0]["vencedor_preco_baixo"]


def teste_corte_nao_junta_com_quem_nao_e_o_corte():
    grupos = comp.cruzar_multiplos_produtos([[
        hf("Alcatra Peça 1Kg", mercado="Apoio Entrega", preco=55.0),
        hf("Alcatra Suína Peça 1Kg", mercado="Supernosso", preco=25.0),                          # a mesma peça de porco: sem chave
    ]])
    assert len(grupos) == 2


def teste_frios_e_aves_tambem_so_juntam_com_a_mesma_chave():
    """Presunto, queijos mussarela e prato, bacon, carne moída e frango: o nome parecido (marca igual, mesmo peso) não basta, a forma, o estado e o tipo mudam o preço do quilo."""
    pares = [
        (hf("Queijo Mussarela Paranaiba Peça 1Kg", mercado="Supernosso", preco=76.99), hf("Queijo Mussarela Paranaiba Palito 1Kg", mercado="Apoio Entrega", preco=80.0)),
        (hf("Presunto Cozido Sadia Peça 1Kg", mercado="Apoio Entrega", preco=28.99), hf("Presunto Cozido Sadia Defumado Peça 1Kg", mercado="Atacadao", preco=30.99)),
        (hf("Bacon Perdigão Fatiado 250g", mercado="Apoio Entrega", preco=15.99, unidade="un"), hf("Bacon Perdigão Cubos 250g", mercado="Atacadao", preco=16.5, unidade="un")),
        (hf("Filé De Peito De Frango Sadia 1Kg", mercado="Apoio Entrega", preco=20.99), hf("Filezinho De Peito De Frango Sadia 1Kg", mercado="Supernosso", preco=22.0)),
        (hf("Coxa De Frango Sadia 1Kg", mercado="Apoio Entrega", preco=12.99), hf("Coxa De Frango Sadia Temperada 1Kg", mercado="Supernosso", preco=18.0)),
        (hf("Queijo Prato Fatiado Président 150g", mercado="Apoio Entrega", preco=9.99, unidade="un"), hf("Queijo Prato Maturado Président 150g", mercado="Supernosso", preco=11.99, unidade="un")),
        (hf("Carne Moída Tudbom 500g", mercado="Apoio Entrega", preco=16.99, unidade="un"), hf("Carne Moída Suína Tudbom 500g", mercado="Supernosso", preco=12.99, unidade="un")),
    ]
    for a, b in pares:
        assert a.get("chave_equivalencia") and b.get("chave_equivalencia") and a["chave_equivalencia"] != b["chave_equivalencia"], (a["nome"], b["nome"])
        assert len(comp.cruzar_multiplos_produtos([sem_chave(a, b)])) == 1, f"sem a chave o nome parecido os juntaria (a trava vale): {a['nome']} | {b['nome']}"
        assert len(comp.cruzar_multiplos_produtos([[a, b]])) == 2, f"com a chave, não juntam: {a['nome']} | {b['nome']}"
    igual = comp.cruzar_multiplos_produtos([[hf("Sobrecoxa De Frango Sadia Congelada 1Kg", mercado="Supernosso", preco=16.99), hf("Sobrecoxa De Frango Sadia Congelada 1Kg", mercado="Apoio Entrega", preco=13.99)]])
    assert len(igual) == 1 and len(igual[0]["opcoes_de_compra"]) == 2, "a mesma chave continua juntando pelo nome"


def teste_produto_comum_nao_depende_da_chave():
    # sem chave de hortifrúti nenhuma, nada muda (o agrupamento de sempre)
    grupos = comp.cruzar_multiplos_produtos([[
        produto("Arroz Camil Tipo 1 5kg", mercado="Apoio Entrega", preco=24.9) | {"chave_equivalencia": "arroz|branco|tipo 1|5000g"},
        produto("Arroz Camil Tipo 1 5kg", mercado="Atacadao", preco=23.9),
    ]])
    assert len(grupos) == 1 and len(grupos[0]["opcoes_de_compra"]) == 2


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
