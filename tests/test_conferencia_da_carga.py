"""Testes da conferência de sanidade da carga (conferencia_da_carga.py e o gancho em alimentar_banco.gravar_coletas), sem rede e sem banco.

Rodar com:  python tests/test_conferencia_da_carga.py   (precisa das bibliotecas do requirements.txt)
"""
import asyncio
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import alimentar_banco as ab  # noqa: E402
import conferencia_da_carga as cc  # noqa: E402


def preco_do(i):
    return round(5 + (i % 40) * 0.5, 2)


def dia(n, preco=preco_do, termo="arroz", inicio=0):
    """n produtos de um mercado, no formato das linhas de `produtos` (id_origem, nome, preço de varejo, termo)."""
    return [{"nome": f"Produto {i}", "preco_varejo": preco(i), "id_origem": f"{i}:{i + 1}", "termo": termo} for i in range(inicio, inicio + n)]


def com_preco_trocado(linhas, quantos, fator):
    """As mesmas linhas, mas as `quantos` primeiras com o preço multiplicado por `fator`."""
    return [{**l, "preco_varejo": round(l["preco_varejo"] * fator, 2)} if i < quantos else dict(l) for i, l in enumerate(linhas)]


def textos(resultado):
    return " | ".join(resultado.graves + resultado.avisos)


# ============================== as regras puras ==============================

def teste_dia_igual_ao_de_ontem_nao_acusa_nada():
    r = cc.conferir("Apoio Entrega", dia(2000), dia(2000))
    assert r.comparou and r.graves == [] and r.avisos == [] and (r.base, r.agora, r.sumiram, r.em_comum, r.absurdos, r.mudaram_muito) == (2000, 2000, 0, 2000, 0, 0)
    assert r.linha() == "2000 itens agora, 2000 de ontem (0,0% sumiram); 0 preço(s) mudaram 3x ou mais; 0,0% mudaram mais de 30%"


def teste_pouca_coisa_no_banco_nao_compara():
    for n in (0, 199):
        r = cc.conferir("Atacadao", dia(n), dia(2000))
        assert not r.comparou and r.graves == [] and r.avisos == [] and "200" in r.porque_nao and r.linha().startswith("conferência não feita: "), n
    assert cc.conferir("Atacadao", dia(200), dia(200)).comparou          # 200 já compara


def teste_itens_que_sumiram_limites_exatos():
    base = dia(1000)
    for sumiram, esperado in ((0, ""), (99, ""), (100, "aviso"), (249, "aviso"), (250, "grave"), (1000, "grave")):
        r = cc.conferir("Supernosso", base, base[sumiram:])
        obtido = "grave" if r.graves else ("aviso" if r.avisos else "")
        assert obtido == esperado and r.sumiram == sumiram, (sumiram, obtido, esperado)
    r = cc.conferir("Supernosso", base, base[250:])
    assert r.graves == ["250 de 1000 itens de ontem (25,0%) sumiram"], r.graves
    assert r.avisos == [], "o que é grave não aparece também como aviso"
    assert cc.conferir("Supernosso", base, base[100:]).avisos == ["100 de 1000 itens de ontem (10,0%) sumiram"]


def teste_item_novo_nao_conta_como_problema_e_o_total_pode_crescer():
    r = cc.conferir("Super ABC", dia(1000), dia(1500))
    assert r.sumiram == 0 and r.graves == [] and r.avisos == [] and r.agora == 1500


def teste_preco_absurdo_limites_exatos_de_itens_e_de_fracao():
    # (itens em comum, preços absurdos) -> o que acusa. 8 itens e 0,3% é aviso; 15 itens e 0,8% é grave; precisa das DUAS condições
    casos = [(2000, 7, ""), (2000, 8, "aviso"), (2000, 14, "aviso"), (2000, 15, "aviso"), (2000, 16, "grave"),     # 15/2000 = 0,75%: ainda aviso
             (1000, 7, ""), (1000, 8, "aviso"), (1000, 14, "aviso"), (1000, 15, "grave"),
             (3000, 8, ""), (3000, 9, "aviso"),                                                                       # 8/3000 = 0,27% < 0,3%
             (5000, 15, "aviso"), (5000, 39, "aviso"), (5000, 40, "grave")]
    for comuns, absurdos, esperado in casos:
        antes = dia(comuns)
        r = cc.conferir("Atacadao", antes, com_preco_trocado(antes, absurdos, 4))
        assert r.absurdos == absurdos, (comuns, absurdos, r.absurdos)
        nivel = "grave" if any("vezes ou mais" in t for t in r.graves) else ("aviso" if any("vezes ou mais" in t for t in r.avisos) else "")
        assert nivel == esperado, (comuns, absurdos, esperado, textos(r))
        assert sum("vezes ou mais" in t for t in r.graves + r.avisos) == (1 if esperado else 0), "um achado só entra numa lista: grave ou aviso"


def teste_preco_absurdo_vale_para_cima_e_para_baixo_e_3x_exato_conta():
    antes = [{"nome": f"P{i}", "preco_varejo": 30.0, "id_origem": f"{i}:{i}", "termo": "t"} for i in range(2000)]
    for fator, conta in ((3.0, True), (2.99, False), (1 / 3, True), (0.34, False), (0.33, True), (10, True), (0.01, True)):
        r = cc.conferir("Atacadao", antes, com_preco_trocado(antes, 20, fator))
        assert (r.absurdos == 20) == conta, (fator, r.absurdos)


def teste_o_erro_do_atacadao_de_25_de_novembro_seria_barrado():
    # 24 de 2.259 itens em comum (1,06%), frutas e verduras com o preço dividido por ~7 (banana 3,79 -> 0,56)
    antes = dia(2273)
    agora = com_preco_trocado(antes, 24, 1 / 6.8)
    r = cc.conferir("Atacadao", antes, agora)
    assert r.absurdos == 24 and len(r.graves) == 1 and "24 preço(s) mudaram 3 vezes ou mais" in r.graves[0] and "1,1%" in r.graves[0], r.graves


def teste_mudar_mais_de_30_por_cento_so_avisa_a_partir_de_10_por_cento():
    antes = dia(1000, preco=lambda i: 10.0)
    for quantos, esperado in ((99, False), (100, True), (400, True)):
        agora = com_preco_trocado(antes, quantos, 1.5)                  # +50%, mas nunca 3x
        r = cc.conferir("Apoio Entrega", antes, agora)
        assert r.mudaram_muito == quantos and bool(r.avisos) == esperado and r.graves == [], (quantos, textos(r))
    assert "10,0% dos preços mudaram mais de 30% de ontem para hoje" in cc.conferir("A", antes, com_preco_trocado(antes, 100, 1.5)).avisos


def teste_variacao_de_30_por_cento_exatos_nao_conta_e_31_conta_para_cima_e_para_baixo():
    antes = dia(1000, preco=lambda i: 100.0)
    for fator, conta in ((1.30, False), (1.31, True), (0.70, False), (0.69, True)):
        r = cc.conferir("A", antes, com_preco_trocado(antes, 1000, fator))
        assert (r.mudaram_muito == 1000) == conta, (fator, r.mudaram_muito)


def teste_reajuste_pequeno_e_geral_nao_e_sinal_de_erro():
    antes = dia(2000)
    r = cc.conferir("Atacadao", antes, com_preco_trocado(antes, 2000, 1.05))
    assert r.graves == [] and r.avisos == [] and r.mudaram_muito == 0 and r.absurdos == 0


def teste_com_poucos_itens_em_comum_os_precos_nao_sao_comparados():
    antes = dia(1000)
    agora = com_preco_trocado(antes[:199], 199, 10) + dia(900, inicio=5000)         # só 199 em comum, todos com preço 10x
    r = cc.conferir("Super ABC", antes, agora)
    assert r.comparou and r.em_comum == 199 and r.absurdos == 0 and r.mudaram_muito == 0
    assert all("vezes" not in t for t in r.graves + r.avisos) and "preços não comparados" in r.linha()
    assert r.graves and "sumiram" in r.graves[0], "mas o sumiço de 80% dos itens continua sendo acusado"
    r200 = cc.conferir("Super ABC", antes, com_preco_trocado(antes[:200], 200, 10) + dia(900, inicio=5000))
    assert r200.em_comum == 200 and r200.absurdos == 200


def teste_termo_que_falhou_fica_fora_dos_dois_lados():
    # o banco tem 1.000 itens de "arroz" e 1.000 de "feijao"; hoje o "arroz" falhou (o banco mantém as linhas dele) e só o "feijao" veio
    antes = dia(1000, termo="arroz") + dia(1000, termo="feijao", inicio=1000)
    agora = dia(1000, termo="feijao", inicio=1000)
    r = cc.conferir("Apoio Entrega", antes, agora, termos_falhos=["arroz"])
    assert r.base == 1000 and r.sumiram == 0 and r.graves == [] and r.avisos == []
    sem_o_filtro = cc.conferir("Apoio Entrega", antes, agora)
    assert sem_o_filtro.sumiram == 1000 and sem_o_filtro.graves, "sem tirar o termo que falhou, metade dos itens pareceria ter sumido"


def teste_linha_do_modo_antigo_sem_termo_entra_na_conta():
    antes = [{k: v for k, v in l.items() if k != "termo"} for l in dia(1000)] + dia(1000, inicio=1000, termo="arroz")
    r = cc.conferir("Apoio Entrega", antes, dia(1000, inicio=1000), termos_falhos=["arroz"])
    assert r.base == 1000 and r.sumiram == 1000 and r.graves, "linha sem termo não é de um termo que falhou: se sumiu, sumiu"


def teste_chave_igual_a_do_historico_id_do_mercado_ou_nome_normalizado():
    sem_id = [{"nome": f"Arroz  Tipo {i}", "preco_varejo": 9.0} for i in range(300)]
    mudou_a_forma = [{"nome": f"arroz tipo {i}", "preco_varejo": 9.0} for i in range(300)]
    assert cc.conferir("A", sem_id, mudou_a_forma).sumiram == 0, "sem id, o nome normalizado (sem acento, caixa ou espaço duplo) é a identidade"
    com_id = [{"nome": f"Nome {i}", "preco_varejo": 9.0, "id_origem": f"{i}:1"} for i in range(300)]
    renomeado = [{"nome": f"Outro nome {i}", "preco_varejo": 9.0, "id_origem": f"{i}:1"} for i in range(300)]
    assert cc.conferir("A", com_id, renomeado).sumiram == 0, "com id do mercado, o nome pode mudar"


def sem_id(linhas):
    return [{k: v for k, v in l.items() if k != "id_origem"} for l in linhas]


def teste_ontem_sem_id_e_hoje_com_id_casa_pelo_nome_e_o_contrario_tambem():
    # o dia em que um coletor novo passa a trazer o id do mercado (ou o modo antigo, sem id, volta): sem casar pelo nome tudo "sumiria"
    com_id = dia(1000)
    for antes, agora in ((sem_id(com_id), com_id), (com_id, sem_id(com_id))):
        r = cc.conferir("Super ABC", antes, agora)
        assert r.sumiram == 0 and r.em_comum == 1000 and r.graves == [] and r.avisos == [], (r.sumiram, r.em_comum)
    r = cc.conferir("Super ABC", sem_id(com_id), com_preco_trocado(com_id, 20, 5))
    assert r.absurdos == 20, "casado pelo nome, o preço também é comparado"
    renomeado = [{**l, "nome": "Outro " + l["nome"]} for l in com_id]
    assert cc.conferir("Super ABC", sem_id(com_id), renomeado).sumiram == 1000, "sem id e com outro nome, é outro produto"


def teste_casar_pelo_nome_usa_o_menor_preco_de_hoje_quando_o_nome_se_repete():
    antes = sem_id(dia(300, preco=lambda i: 20.0))
    agora = [{**l, "preco_varejo": 20.0} for l in dia(300)] + [{**l, "id_origem": "outro:" + l["id_origem"], "preco_varejo": 2.0} for l in dia(300)]
    r = cc.conferir("Apoio Entrega", antes, agora)
    assert r.agora == 600 and r.sumiram == 0 and r.absurdos == 300, "o mesmo nome com dois ids: vale o mais barato (como o histórico)"


def teste_linha_sem_preco_valido_ou_sem_nome_e_ignorada_e_duplicado_fica_com_o_menor():
    ruins = [{"nome": "Sem preço", "preco_varejo": None}, {"nome": "Zero", "preco_varejo": 0}, {"nome": "Negativo", "preco_varejo": -1},
             {"nome": "Texto", "preco_varejo": "abc"}, {"nome": "  ", "preco_varejo": 5.0}, {"nome": None, "preco_varejo": 5.0}, {"preco_varejo": 5.0}]
    r = cc.conferir("A", dia(300) + ruins, dia(300) + ruins)
    assert r.base == 300 and r.agora == 300 and r.sumiram == 0
    antes = dia(300) + [{**l, "preco_varejo": 99.0} for l in dia(5)]                 # os 5 primeiros repetidos, com preço alto
    r = cc.conferir("A", antes, dia(300))
    assert r.base == 300 and r.absurdos == 0 and r.mudaram_muito == 0, "o repetido fica com o MENOR preço, como o histórico"
    barato_depois = dia(300) + [{**l, "preco_varejo": 0.01} for l in dia(300)]
    assert cc.conferir("A", dia(300), barato_depois).absurdos == 300, "o menor preço vale, dos dois lados"


def teste_preco_e_arredondado_em_centavos_antes_de_valer_como_no_historico():
    quase_zero = [{"nome": f"Grátis {i}", "preco_varejo": 0.004, "id_origem": f"g{i}:1", "termo": "t"} for i in range(50)]
    r = cc.conferir("A", dia(300) + quase_zero, dia(300) + quase_zero)
    assert r.base == 300 and r.agora == 300, "0,004 arredonda para 0,00: não é um preço (o histórico também descarta)"
    antes = [{**l, "preco_varejo": 10.004} for l in dia(300)]
    agora = [{**l, "preco_varejo": 9.996} for l in dia(300)]
    assert cc.conferir("A", antes, agora).mudaram_muito == 0
    centavo = [{"nome": f"Barato {i}", "preco_varejo": 0.006, "id_origem": f"b{i}:1", "termo": "t"} for i in range(300)]
    assert cc.conferir("A", centavo, centavo).base == 300, "0,006 arredonda para 0,01: vale"


def teste_preco_que_vem_como_texto_do_banco_vira_numero():
    antes = [{**l, "preco_varejo": str(l["preco_varejo"])} for l in dia(300)]
    r = cc.conferir("A", antes, dia(300))
    assert r.base == 300 and r.sumiram == 0 and r.mudaram_muito == 0


def teste_modo_do_ambiente():
    assert cc.MODOS == ("bloquear", "so_avisar", "desligada")
    for valor, esperado in ((None, "bloquear"), ("", "bloquear"), ("   ", "bloquear"), ("bloquear", "bloquear"), ("so_avisar", "so_avisar"), (" SO_AVISAR ", "so_avisar"),
                            ("desligada", "desligada"), ("Desligada", "desligada"), ("desligar", "bloquear"), ("sim", "bloquear"), ("0", "bloquear")):
        assert cc.modo_do_ambiente(valor) == esperado, valor


# ============================== a leitura do banco ==============================

class Resposta:
    def __init__(self, data):
        self.data = data


class ConsultaDeLeitura:
    def __init__(self, banco):
        self.banco, self.filtros, self.ordem, self.faixa = banco, [], [], None

    def select(self, colunas):
        self.colunas = colunas
        return self

    def eq(self, coluna, valor):
        self.filtros.append((coluna, valor))
        return self

    def order(self, coluna):
        self.ordem.append(coluna)
        return self

    def range(self, a, b):
        self.faixa = (a, b)
        return self

    def execute(self):
        self.banco.leituras.append((self.colunas, tuple(self.filtros), tuple(self.ordem), self.faixa))
        a, b = self.faixa
        return Resposta(self.banco.linhas[a:b + 1])


class BancoDeLeitura:
    def __init__(self, linhas):
        self.linhas, self.leituras, self.tabelas = linhas, [], []

    def table(self, nome):
        self.tabelas.append(nome)
        return ConsultaDeLeitura(self)


def teste_le_o_mercado_em_paginas_de_mil_na_ordem_do_id():
    banco = BancoDeLeitura(dia(2300))
    assert cc.ler_produtos_do_mercado(banco, "Atacadao") == banco.linhas
    assert [l[3] for l in banco.leituras] == [(0, 999), (1000, 1999), (2000, 2999)]
    assert all(l[0] == "nome,preco_varejo,id_origem,termo" and l[1] == (("supermercado", "Atacadao"),) and l[2] == ("id",) for l in banco.leituras)
    assert set(banco.tabelas) == {"produtos"}
    assert len(cc.ler_produtos_do_mercado(BancoDeLeitura(dia(1000)), "A")) == 1000           # 1.000 certos: uma 2ª consulta (vazia) fecha a conta
    assert cc.ler_produtos_do_mercado(BancoDeLeitura([]), "A") == []


def teste_sem_as_colunas_novas_le_so_o_nome_e_o_preco():
    banco = BancoDeLeitura(dia(10))
    cc.ler_produtos_do_mercado(banco, "Atacadao", com_colunas_novas=False)
    assert banco.leituras[0][0] == "nome,preco_varejo"


# ============================== o gancho na carga (alimentar_banco.gravar_coletas) ==============================

class ConsultaDaCarga:
    def __init__(self, banco, tabela):
        self.banco, self.tabela, self.op, self.colunas, self.filtros, self.faixa = banco, tabela, None, "", [], (0, 999)

    def select(self, colunas):
        self.op, self.colunas = "select", colunas
        return self

    def insert(self, linhas):
        self.op, self.dados = "insert", linhas
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, coluna, valor):
        self.filtros.append((coluna, valor))
        return self

    def lt(self, coluna, valor):
        return self

    def or_(self, filtro):
        return self

    def limit(self, n):
        return self

    def order(self, coluna):
        return self

    def range(self, a, b):
        self.faixa = (a, b)
        return self

    def execute(self):
        if self.op in ("insert", "delete"):
            self.banco.escritas.append((self.tabela, self.op))
            mercado = self.dados[0]["supermercado"] if self.op == "insert" else dict(self.filtros)["supermercado"]
            self.banco.gravados.add(mercado)
            return Resposta([])
        self.banco.leituras.append((self.tabela, self.colunas, self.faixa[0]))
        if "ean" in self.colunas and not self.banco.tem_colunas_novas:
            raise ErroDeColuna("column produtos.ean does not exist")
        if self.banco.erro_de_leitura and self.colunas.startswith("nome"):
            raise RuntimeError("banco fora do ar")
        if self.colunas.startswith("nome"):                                       # a leitura da conferência
            mercado = dict(self.filtros)["supermercado"]
            a, b = self.faixa
            return Resposta(self.banco.produtos.get(mercado, [])[a:b + 1])
        return Resposta([])                                                       # colunas_existem: tem tudo


class ErroDeColuna(Exception):
    code = "42703"


class BancoDaCarga:
    def __init__(self, produtos=None, erro_de_leitura=False, tem_colunas_novas=True):
        self.produtos, self.erro_de_leitura, self.escritas, self.leituras, self.gravados = produtos or {}, erro_de_leitura, [], [], set()
        self.tem_colunas_novas = tem_colunas_novas

    def table(self, nome):
        return ConsultaDaCarga(self, nome)

    def leituras_da_conferencia(self):
        """Uma por conferência: a leitura da 1ª página de `produtos` com as colunas da conferência (cada mercado grande leva várias páginas)."""
        return [l for l in self.leituras if l[1].startswith("nome") and l[2] == 0]


def coleta_de(mercado, linhas, falhos=(), total=100):
    produtos = [{"supermercado": mercado, "uf_cobertura": "MG", "preco_atacado": None, "quantidade_atacado": 1, **l} for l in linhas]
    return ab.Coleta(mercado, produtos, total, list(falhos), [f"'{t}': caiu" for t in falhos])


def rodar(banco, coletas, **opcoes):
    """gravar_coletas com o histórico trocado por um que anota as chamadas. -> (situações, chamadas ao histórico, o que foi escrito na tela)"""
    chamadas, anterior = [], ab.anotar_historico
    ab.anotar_historico = lambda banco, mercado, dia, produtos=None, falha=None, status="ok": chamadas.append((mercado, "ok" if falha is None else "falha", falha))
    saida = io.StringIO()
    try:
        with contextlib.redirect_stdout(saida):
            situacoes = ab.gravar_coletas(banco, coletas, "inicio", None, **opcoes)
    finally:
        ab.anotar_historico = anterior
    return situacoes, chamadas, saida.getvalue()


def teste_carga_normal_confere_e_grava():
    banco = BancoDaCarga({"Atacadao": dia(2000)})
    coletas = {"Atacadao": coleta_de("Atacadao", dia(2000))}
    situacoes, historico, tela = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and coletas["Atacadao"].status == "ok" and not coletas["Atacadao"].barrada
    assert "🔎 Atacadao: 2000 itens agora, 2000 de ontem (0,0% sumiram)" in tela and "::warning" not in tela
    assert ("produtos", "insert") in banco.escritas and ("produtos", "delete") in banco.escritas and historico == [("Atacadao", "ok", None)]
    assert len(banco.leituras_da_conferencia()) == 1


def teste_mercado_com_preco_absurdo_e_barrado_e_os_outros_seguem():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes, "Supernosso": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", com_preco_trocado(antes, 24, 1 / 6.8)), "Supernosso": coleta_de("Supernosso", antes)}
    situacoes, historico, tela = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "falhou", "Supernosso": "atualizado"}
    atacadao = coletas["Atacadao"]
    assert atacadao.status == "falhou" and atacadao.barrada and "barrou" in atacadao.motivos[0] and "24 preço(s) mudaram 3 vezes ou mais" in atacadao.motivos[0]
    assert not coletas["Supernosso"].barrada
    assert banco.gravados == {"Supernosso"}, "só o Supernosso foi gravado (inserido e depois o antigo apagado); o Atacadão nem foi tocado"
    assert banco.escritas.count(("produtos", "insert")) == len(antes) // ab.TAMANHO_LOTE and banco.escritas.count(("produtos", "delete")) == 1
    assert historico == [("Atacadao", "falha", atacadao.motivos[0]), ("Supernosso", "ok", None)], "o dia fica como lacuna no histórico (não como queda de preço)"
    assert f"⛔ Atacadao: {atacadao.motivos[0]}. Os dados antigos desse mercado foram mantidos." in tela


def teste_o_motivo_da_conferencia_vem_antes_dos_das_falhas_de_termo():
    antes = dia(1000, termo="arroz") + dia(1000, termo="feijao", inicio=1000)
    banco = BancoDaCarga({"Atacadao": antes})
    coleta = coleta_de("Atacadao", com_preco_trocado(dia(1000, termo="feijao", inicio=1000), 20, 5), falhos=["arroz"])        # parcial, e com 20 preços absurdos
    situacoes, historico, _ = rodar(banco, {"Atacadao": coleta}, modo="bloquear")
    assert situacoes == {"Atacadao": "falhou"} and coleta.barrada
    assert coleta.motivos[0].startswith("a conferência da carga barrou: ") and coleta.motivos[1] == "'arroz': caiu", coleta.motivos
    assert historico == [("Atacadao", "falha", coleta.motivos[0])]


def teste_barrado_nao_escreve_nada_nem_apaga_os_dados_antigos():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    rodar(banco, {"Atacadao": coleta_de("Atacadao", antes[1000:])}, modo="bloquear")          # metade dos itens sumiu
    assert banco.escritas == []


def teste_so_avisar_grava_e_avisa():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", com_preco_trocado(antes, 24, 1 / 6.8))}
    situacoes, historico, tela = rodar(banco, coletas, modo="so_avisar")
    assert situacoes == {"Atacadao": "atualizado"} and coletas["Atacadao"].status == "ok" and not coletas["Atacadao"].barrada
    assert "::warning title=Conferência da carga (Atacadao): mudança grande, gravada mesmo assim::24 preço(s) mudaram 3 vezes ou mais" in tela
    assert ("produtos", "insert") in banco.escritas and historico == [("Atacadao", "ok", None)]


def teste_desligada_nem_le_o_banco():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", antes[1000:])}
    situacoes, _, tela = rodar(banco, coletas, modo="desligada")
    assert situacoes == {"Atacadao": "atualizado"} and banco.leituras_da_conferencia() == [] and "🔎" not in tela


def teste_modo_padrao_vem_da_configuracao_do_ambiente():
    antes = dia(2000)
    anterior = ab.CONFERENCIA
    try:
        for configurado, esperado in (("bloquear", "falhou"), ("so_avisar", "atualizado"), ("desligada", "atualizado")):
            ab.CONFERENCIA = configurado
            assert rodar(BancoDaCarga({"Atacadao": antes}), {"Atacadao": coleta_de("Atacadao", antes[1000:])})[0] == {"Atacadao": esperado}, configurado
    finally:
        ab.CONFERENCIA = anterior
    assert anterior in cc.MODOS


def teste_aviso_nao_barra():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", antes[150:])}                      # sumiram 7,5%: abaixo do aviso
    situacoes, _, tela = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and "::warning" not in tela
    banco = BancoDaCarga({"Atacadao": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", antes[240:])}                      # 12%: aviso
    situacoes, _, tela = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and "::warning title=Conferência da carga (Atacadao)::240 de 2000 itens de ontem (12,0%) sumiram" in tela


def teste_coleta_que_ja_falhou_nao_e_conferida():
    banco = BancoDaCarga({"Atacadao": dia(2000)})
    coletas = {"Atacadao": coleta_de("Atacadao", [])}
    situacoes, _, tela = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "falhou"} and not coletas["Atacadao"].barrada and banco.leituras_da_conferencia() == [] and "🔎" not in tela


def teste_banco_sem_as_colunas_novas_le_so_nome_e_preco_e_ainda_confere():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": sem_id(antes)}, tem_colunas_novas=False)
    situacoes, _, tela = rodar(banco, {"Atacadao": coleta_de("Atacadao", antes)}, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and "🔎 Atacadao: 2000 itens agora, 2000 de ontem (0,0% sumiram)" in tela
    assert [l[1] for l in banco.leituras if l[1].startswith("nome")][0] == "nome,preco_varejo"
    banco = BancoDaCarga({"Atacadao": sem_id(antes)}, tem_colunas_novas=False)
    assert rodar(banco, {"Atacadao": coleta_de("Atacadao", com_preco_trocado(antes, 24, 1 / 6.8))}, modo="bloquear")[0] == {"Atacadao": "falhou"}


def teste_coleta_parcial_confere_so_os_termos_que_vieram():
    antes = dia(1000, termo="arroz") + dia(1000, termo="feijao", inicio=1000)
    banco = BancoDaCarga({"Atacadao": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", dia(1000, termo="feijao", inicio=1000), falhos=["arroz"])}
    situacoes, _, _ = rodar(banco, coletas, modo="bloquear")
    assert situacoes == {"Atacadao": "parcial"} and not coletas["Atacadao"].barrada


def teste_mercado_sem_historico_no_banco_grava_sem_conferir():
    situacoes, _, tela = rodar(BancoDaCarga({}), {"Atacadao": coleta_de("Atacadao", dia(500))}, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and "conferência não feita: o banco tem só 0 itens do mercado" in tela


def teste_se_a_leitura_falhar_a_carga_grava_como_antes():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes}, erro_de_leitura=True)
    situacoes, historico, tela = rodar(banco, {"Atacadao": coleta_de("Atacadao", antes[1000:])}, modo="bloquear")
    assert situacoes == {"Atacadao": "atualizado"} and "::warning title=Conferência da carga não feita (Atacadao)::" in tela and "banco fora do ar" in tela
    assert ("produtos", "insert") in banco.escritas and historico == [("Atacadao", "ok", None)]


def teste_sem_gravar_a_conferencia_le_pelo_leitor_e_nunca_escreve():
    antes = dia(2000)
    leitor = BancoDaCarga({"Atacadao": antes, "Supernosso": antes})
    coletas = {"Atacadao": coleta_de("Atacadao", com_preco_trocado(antes, 24, 1 / 6.8)), "Supernosso": coleta_de("Supernosso", antes)}
    situacoes, historico, tela = rodar(None, coletas, leitor=leitor, modo="bloquear")
    assert situacoes == {"Atacadao": "falhou", "Supernosso": "nao_gravado"}, "o teste mostra o que a carga de verdade faria: barraria o Atacadão"
    assert leitor.escritas == [] and historico == [], "sem gravar, nada é escrito: nem no banco, nem no histórico"
    assert "🔎 Atacadao: 2000 itens agora, 2000 de ontem" in tela and "(SEM_GRAVAR) Supernosso: 2000 itens não foram gravados." in tela


def teste_sem_gravar_e_sem_acesso_ao_banco_avisa_que_nao_conferiu():
    antes = dia(2000)
    situacoes, _, tela = rodar(None, {"Atacadao": coleta_de("Atacadao", antes[1000:])}, modo="bloquear")
    assert situacoes == {"Atacadao": "nao_gravado"} and "conferência não feita (sem acesso de leitura ao banco)" in tela


def teste_o_proprio_banco_vale_como_leitor_quando_se_grava():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    outro = BancoDaCarga({"Atacadao": dia(2000, preco=lambda i: 99.0)})                   # um leitor diferente, com outro retrato do mercado
    rodar(banco, {"Atacadao": coleta_de("Atacadao", antes)}, modo="bloquear")
    assert len(banco.leituras_da_conferencia()) == 1 and outro.leituras_da_conferencia() == []
    situacoes, _, _ = rodar(banco, {"Atacadao": coleta_de("Atacadao", antes)}, leitor=outro, modo="bloquear")
    assert situacoes == {"Atacadao": "falhou"} and len(outro.leituras_da_conferencia()) == 1, "se há leitor, é ele que a conferência usa"


# ============================== o ambiente e o workflow ==============================

def modo_em_outro_processo(valor):
    import os
    import subprocess
    ambiente = {k: v for k, v in os.environ.items() if k != "CONFERENCIA_DA_CARGA"}
    if valor is not None:
        ambiente["CONFERENCIA_DA_CARGA"] = valor
    saida = subprocess.run([sys.executable, "-c", "import alimentar_banco as ab; print(ab.CONFERENCIA)"], capture_output=True, text=True, encoding="utf-8",
                           cwd=str(Path(__file__).resolve().parent.parent), env={**ambiente, "PYTHONUTF8": "1"}, timeout=120)
    assert saida.returncode == 0, saida.stderr[-500:]
    return saida.stdout.strip().splitlines()[-1]


def teste_o_modo_vem_da_variavel_de_ambiente_conferencia_da_carga():
    for valor, esperado in ((None, "bloquear"), ("", "bloquear"), ("so_avisar", "so_avisar"), ("desligada", "desligada"), ("lixo", "bloquear")):
        assert modo_em_outro_processo(valor) == esperado, valor


def teste_o_workflow_da_carga_oferece_os_mesmos_modos_e_passa_a_variavel():
    import re
    texto = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "main.yml").read_text(encoding="utf-8").replace("\r\n", "\n")
    campo = re.search(r"\n      conferencia:\n(.*?)(?=\n      \w+:\n|\nenv:|\n\w)", texto, re.S)
    assert campo, "o disparo manual tem o campo `conferencia`"
    assert re.findall(r"^          - (\w+)$", campo.group(1), re.M) == list(cc.MODOS), "as opções do botão são as do código"
    assert "default: bloquear" in campo.group(1)
    assert "CONFERENCIA_DA_CARGA: ${{ github.event.inputs.conferencia }}" in texto, "a variável chega ao programa"
    assert 'conferencia' not in texto.split("run-name:")[1].splitlines()[0], "o título da execução (que a guarda da carga lê) não muda"


# ============================== a carga inteira (popular_banco) ==============================

def rodar_a_carga(coletas, banco, gravar, chave):
    guardado = {n: getattr(ab, n) for n in ("coletar_tudo", "create_client", "GRAVAR", "SUPABASE_KEY", "mercados_da_carga", "anotar_historico", "CONFERENCIA")}

    async def coletar_tudo(mercados):
        return coletas

    ab.coletar_tudo, ab.create_client, ab.GRAVAR, ab.SUPABASE_KEY = coletar_tudo, lambda url, k: banco, gravar, chave
    ab.mercados_da_carga, ab.CONFERENCIA = lambda: {m: "MG" for m in coletas}, "bloquear"
    ab.anotar_historico = lambda *a, **k: None
    saida = io.StringIO()
    try:
        with contextlib.redirect_stdout(saida):
            codigo = asyncio.run(ab.popular_banco())
    finally:
        for nome, valor in guardado.items():
            setattr(ab, nome, valor)
    return codigo, saida.getvalue()


def teste_carga_barrada_fica_vermelha_e_diz_como_seguir():
    antes = dia(2000)
    coletas = {"Atacadao": coleta_de("Atacadao", com_preco_trocado(antes, 24, 1 / 6.8)), "Supernosso": coleta_de("Supernosso", antes)}
    codigo, tela = rodar_a_carga(coletas, BancoDaCarga({"Atacadao": antes, "Supernosso": antes}), gravar=True, chave="x")
    assert codigo == 1 and "CARGA INCOMPLETA" in tela
    assert "::error title=Carga barrada pela conferência (Atacadao)::a conferência da carga barrou: 24 preço(s) mudaram 3 vezes ou mais" in tela
    assert 'Se a mudança é de verdade, rode a carga de novo com o campo "conferencia" = so_avisar (docs/carga_diaria.md).' in tela and "Falha na coleta do Atacadao" not in tela
    assert "Supernosso: 2000 itens coletados, 0 termo(s) com falha de 100 - banco atualizado" in tela and "Atacadao: 2000 itens coletados, 0 termo(s) com falha de 100 - NÃO atualizado" in tela


def teste_carga_normal_termina_bem_e_sem_gravar_a_chave_so_serve_de_leitura():
    antes = dia(2000)
    banco = BancoDaCarga({"Atacadao": antes})
    codigo, tela = rodar_a_carga({"Atacadao": coleta_de("Atacadao", antes)}, banco, gravar=True, chave="x")
    assert codigo == 0 and "MISSÃO CUMPRIDA" in tela

    leitura = BancoDaCarga({"Atacadao": antes})
    codigo, tela = rodar_a_carga({"Atacadao": coleta_de("Atacadao", antes)}, leitura, gravar=False, chave="x")
    assert codigo == 0 and leitura.escritas == [] and "🔎 Atacadao: 2000 itens agora, 2000 de ontem" in tela, "SEM_GRAVAR com chave: confere (só lê)"
    assert len(leitura.leituras_da_conferencia()) == 1
    codigo, tela = rodar_a_carga({"Atacadao": coleta_de("Atacadao", antes)}, leitura, gravar=False, chave=None)
    assert codigo == 0 and "conferência não feita (sem acesso de leitura ao banco)" in tela, "SEM_GRAVAR sem chave segue sem precisar dela"


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
