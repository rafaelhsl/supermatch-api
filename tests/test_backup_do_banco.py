"""Testes do backup do histórico (backup_do_banco.py), sem rede e sem banco.

Rodar com:  python tests/test_backup_do_banco.py
"""
import csv
import gzip
import hashlib
import io
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import backup_do_banco as bk  # noqa: E402


class Resposta:
    def __init__(self, data=None, count=None):
        self.data, self.count = data, count


class ConsultaFalsa:
    def __init__(self, banco, tabela):
        self.banco, self.tabela, self.ordem, self.contar, self.faixa = banco, tabela, [], False, None

    def select(self, colunas, count=None):
        self.contar = count == "exact"
        return self

    def order(self, coluna):
        self.ordem.append(coluna)
        return self

    def range(self, a, b):
        self.faixa = (a, b)
        return self

    def execute(self):
        linhas = self.banco.tabelas[self.tabela]
        self.banco.chamadas.append((self.tabela, tuple(self.ordem), self.faixa, self.contar))
        if self.contar:
            return Resposta([], count=self.banco.contagens(self.tabela, len(linhas)))
        ordenadas = sorted(linhas, key=lambda l: tuple(l[c] for c in self.ordem)) if self.ordem else list(linhas)
        a, b = self.faixa
        return Resposta(ordenadas[a:b + 1])


class BancoFalso:
    def __init__(self, tabelas, contagem=None):
        self.tabelas, self.chamadas, self._contagem, self.leituras_de_contagem = tabelas, [], contagem, 0

    def table(self, nome):
        return ConsultaFalsa(self, nome)

    def contagens(self, tabela, real):
        self.leituras_de_contagem += 1
        return self._contagem(tabela, real, self.leituras_de_contagem) if self._contagem else real


def catalogo(n):
    return [{"id": i, "supermercado": "Atacadao", "chave_origem": f"v:{i}", "nome": f"Produto {i}", "ean": None if i % 3 else f"789{i:010d}", "marca": None, "categoria": "", "primeiro_dia": "2026-11-04",
             "ultimo_dia": "2026-12-07", "ativo": i % 7 != 0} for i in range(1, n + 1)]


def lido(pasta, tabela):
    with gzip.open(pasta / f"{tabela}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def teste_exporta_tudo_em_paginas_e_o_arquivo_le_de_volta():
    banco = BancoFalso({"catalogo": catalogo(2500), "precos": [{"catalogo_id": 1, "praca": "betim", "desde": "2026-11-04", "ate": None, "preco_varejo": 12.9, "preco_atacado": 11.5, "quantidade_atacado": 6, "disponivel": True}],
                        "coletas": [{"dia": "2026-12-07", "supermercado": "Atacadao", "praca": "betim", "status": "ok", "itens": 2330, "erro": None}]})
    with tempfile.TemporaryDirectory() as t:
        pasta = Path(t) / "backup"
        manifesto = bk.exportar(banco, pasta, agora=datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc))
        assert manifesto["tabelas"]["catalogo"]["linhas"] == 2500 and manifesto["tabelas"]["precos"]["linhas"] == 1 and manifesto["tabelas"]["coletas"]["linhas"] == 1
        assert manifesto["gerado_em"] == "2026-12-07T12:00:00+00:00"
        linhas = lido(pasta, "catalogo")
        assert linhas[0] == ["id", "supermercado", "chave_origem", "nome", "ean", "marca", "categoria", "primeiro_dia", "ultimo_dia", "ativo"], linhas[0]
        assert len(linhas) == 2501 and [int(l[0]) for l in linhas[1:]] == list(range(1, 2501)), "todas as linhas, na ordem da chave, sem repetir nem faltar entre as páginas"
        assert linhas[3][4] == "7890000000003" and linhas[1][4] == "" and linhas[1][9] == "true" and linhas[7][9] == "false", "NULL vira vazio; booleano vira true/false"
        assert lido(pasta, "precos")[1] == ["1", "betim", "2026-11-04", "", "12.9", "11.5", "6", "true"]
        for tabela, info in manifesto["tabelas"].items():
            assert info["sha256"] == hashlib.sha256((pasta / info["arquivo"]).read_bytes()).hexdigest() and info["colunas"] == lido(pasta, tabela)[0], tabela
        assert json.loads((pasta / "manifesto.json").read_text(encoding="utf-8")) == manifesto


def teste_le_a_tabela_em_paginas_de_mil_na_ordem_da_chave_primaria():
    banco = BancoFalso({"catalogo": catalogo(2300), "precos": [], "coletas": []})
    with tempfile.TemporaryDirectory() as t:
        bk.exportar(banco, Path(t))
    leituras = [(c[1], c[2]) for c in banco.chamadas if c[0] == "catalogo" and not c[3]]
    assert [c[1] for c in leituras] == [(0, 999), (1000, 1999), (2000, 2999)], leituras
    assert all(c[0] == ("id",) for c in leituras), "ordena pela chave: sem isso uma linha pode se repetir ou faltar entre as páginas"
    precos = [c for c in banco.chamadas if c[0] == "precos" and not c[3]]
    assert precos[0][1] == ("catalogo_id", "praca", "desde"), "a chave de `precos` tem três colunas"
    assert [c for c in banco.chamadas if c[0] == "coletas" and not c[3]][0][1] == ("dia", "supermercado", "praca")


def teste_textos_dificeis_voltam_iguais():
    dificeis = ['Leite, integral "UHT" 1L', "Linha 1\nLinha 2", "Açúcar Cristal (café) — 1kg", "tab\taqui", "", "só espaços  ", "emoji 🧀 sem problema"]
    banco = BancoFalso({"catalogo": [{**catalogo(1)[0], "id": i, "nome": nome} for i, nome in enumerate(dificeis, 1)], "precos": [], "coletas": []})
    with tempfile.TemporaryDirectory() as t:
        bk.exportar(banco, Path(t))
        volta = [l[3] for l in lido(Path(t), "catalogo")[1:]]
    assert volta == dificeis, volta


def teste_tabela_vazia_gera_arquivo_e_manifesto_sem_quebrar():
    banco = BancoFalso({"catalogo": [], "precos": [], "coletas": []})
    with tempfile.TemporaryDirectory() as t:
        manifesto = bk.exportar(banco, Path(t))
        assert manifesto["tabelas"]["precos"]["linhas"] == 0 and manifesto["tabelas"]["precos"]["colunas"] == []
        assert lido(Path(t), "precos") == [], "sem linhas não há cabeçalho para escrever"


def teste_falha_se_o_banco_tem_mais_linhas_do_que_o_backup_leu():
    # a contagem diz 2.600, mas só 2.500 chegaram (uma página perdida): o backup NÃO pode passar por bom
    banco = BancoFalso({"catalogo": catalogo(2500), "precos": [], "coletas": []}, contagem=lambda tabela, real, n: real + 100 if tabela == "catalogo" else real)
    with tempfile.TemporaryDirectory() as t:
        try:
            bk.exportar(banco, Path(t))
        except bk.BackupNaoConfere as erro:
            assert "catalogo" in str(erro) and "2600" in str(erro) and "2500" in str(erro), erro
        else:
            raise AssertionError("devia recusar um backup incompleto")


def teste_falha_se_o_backup_leu_mais_do_que_o_banco_diz_ter():
    banco = BancoFalso({"catalogo": catalogo(10), "precos": [], "coletas": []}, contagem=lambda tabela, real, n: real - 3 if tabela == "catalogo" else real)
    with tempfile.TemporaryDirectory() as t:
        try:
            bk.exportar(banco, Path(t))
        except bk.BackupNaoConfere:
            return
    raise AssertionError("uma contagem que não bate, para qualquer lado, tem de falhar")


def teste_linhas_que_entram_durante_a_leitura_nao_derrubam_o_backup():
    # uma carga gravou 40 linhas enquanto o backup lia: a contagem do fim é maior que a do começo, e o backup tem entre as duas
    vistas = {}

    def contagem(tabela, real, n):
        vistas[tabela] = vistas.get(tabela, 0) + 1
        return real + 40 if tabela == "catalogo" and vistas[tabela] > 1 else real       # a 2ª contagem do catálogo (a do fim) já tem as 40 novas

    banco = BancoFalso({"catalogo": catalogo(1200), "precos": [], "coletas": []}, contagem=contagem)
    with tempfile.TemporaryDirectory() as t:
        assert bk.exportar(banco, Path(t))["tabelas"]["catalogo"]["linhas"] == 1200


def teste_o_mesmo_conteudo_gera_o_mesmo_arquivo():
    import time
    banco = BancoFalso({"catalogo": catalogo(50), "precos": [], "coletas": []})
    relogio, instantes = time.time, iter(range(1_700_000_000, 1_700_001_000))
    time.time = lambda: next(instantes)                                  # cada vez que o gzip olha o relógio, é outro segundo
    try:
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            bk.exportar(banco, Path(a))
            bk.exportar(banco, Path(b))
            assert (Path(a) / "catalogo.csv.gz").read_bytes() == (Path(b) / "catalogo.csv.gz").read_bytes(), "sem data dentro do .gz: dá para comparar dois backups pelo SHA-256"
    finally:
        time.time = relogio


class Guardar:
    """Guarda o que o programa escreve na saída e no erro, para o teste conferir."""
    def __enter__(self):
        self.antes = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
        return sys.stdout, sys.stderr

    def __exit__(self, *_):
        sys.stdout, sys.stderr = self.antes


def teste_a_linha_de_comando_devolve_0_se_deu_certo_e_1_se_o_backup_nao_confere():
    import os
    import types
    guardada, modulo = os.environ.get("SUPABASE_KEY"), sys.modules.get("supabase")
    os.environ["SUPABASE_KEY"] = "chave-falsa"
    try:
        for contagem, esperado in ((None, 0), (lambda tabela, real, n: real + 1, 1)):                # na 2ª, a contagem do banco nunca bate com o que foi lido
            banco = BancoFalso({"catalogo": catalogo(5), "precos": [], "coletas": []}, contagem=contagem)
            sys.modules["supabase"] = types.SimpleNamespace(create_client=lambda url, chave, banco=banco: banco)
            with tempfile.TemporaryDirectory() as t, Guardar() as (saida, erro):
                codigo = bk.principal(["--pasta", str(Path(t) / "b")])
                existe = (Path(t) / "b" / "manifesto.json").exists()
            assert codigo == esperado, (esperado, codigo, erro.getvalue())
            assert existe == (esperado == 0), "o manifesto só existe se o backup conferiu"
            assert esperado == 0 or "NÃO confere" in erro.getvalue()
    finally:
        if modulo is None:
            sys.modules.pop("supabase", None)
        else:
            sys.modules["supabase"] = modulo
        if guardada is None:
            os.environ.pop("SUPABASE_KEY", None)
        else:
            os.environ["SUPABASE_KEY"] = guardada


def teste_so_leitura_e_sem_a_tabela_da_medicao_de_uso():
    fonte = (Path(__file__).resolve().parent.parent / "backup_do_banco.py").read_text(encoding="utf-8")
    assert not any(f".{verbo}(" in fonte for verbo in ("insert", "update", "delete", "upsert", "rpc")), "o backup só lê"
    assert set(bk.TABELAS) == {"catalogo", "precos", "coletas"}, "uso_diario fica de fora (números de acesso; o artefato de um repositório público é visível)"


def teste_sem_a_chave_nao_tenta_nada():
    import os
    guardada = os.environ.pop("SUPABASE_KEY", None)
    try:
        saida, antigo = io.StringIO(), sys.stderr
        sys.stderr = saida
        try:
            assert bk.principal(["--pasta", "nao-deve-criar"]) == 2 and "SUPABASE_KEY" in saida.getvalue()
        finally:
            sys.stderr = antigo
        assert not Path("nao-deve-criar").exists()
    finally:
        if guardada is not None:
            os.environ["SUPABASE_KEY"] = guardada


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_") and callable(v)]
    for t in testes:
        t()
    print(f"ok: {len(testes)} testes passaram")
