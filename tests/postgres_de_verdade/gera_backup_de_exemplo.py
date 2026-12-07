"""Gera um backup de exemplo (com os casos difíceis) em uma pasta, com o backup_do_banco.py de verdade e um banco de mentira. Usado por testa_restauracao_do_backup.mjs.

Uso:  python tests/postgres_de_verdade/gera_backup_de_exemplo.py PASTA
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))
import backup_do_banco as bk  # noqa: E402
from test_backup_do_banco import BancoFalso  # noqa: E402

NOMES = ['Leite, integral "UHT" 1L', "Linha 1\nLinha 2", "Açúcar Cristal (café) — 1kg", "Produto simples 500g"]
CATALOGO = [{"id": 10 + i, "supermercado": "Atacadao", "chave_origem": f"v:{i}", "nome": nome, "ean": None if i % 2 else f"789000000000{i}", "marca": None, "categoria": "Mercearia > Grãos",
             "primeiro_dia": "2026-11-04", "ultimo_dia": "2026-12-07", "ativo": i != 3} for i, nome in enumerate(NOMES)]
PRECOS = [{"catalogo_id": 10, "praca": "betim", "desde": "2026-11-04", "ate": "2026-11-20", "preco_varejo": 12.9, "preco_atacado": 11.5, "quantidade_atacado": 6, "disponivel": True},
          {"catalogo_id": 10, "praca": "betim", "desde": "2026-11-21", "ate": None, "preco_varejo": 13.49, "preco_atacado": None, "quantidade_atacado": None, "disponivel": True},
          {"catalogo_id": 13, "praca": "betim", "desde": "2026-12-01", "ate": None, "preco_varejo": 7.0, "preco_atacado": 7.0, "quantidade_atacado": 1, "disponivel": False}]
COLETAS = [{"dia": "2026-12-07", "supermercado": "Atacadao", "praca": "betim", "status": "ok", "itens": 2330, "erro": None},
           {"dia": "2026-12-07", "supermercado": "Super ABC", "praca": "betim", "status": "falhou", "itens": 0, "erro": "o servidor, \"fora do ar\"\nsem resposta"}]

bk.exportar(BancoFalso({"catalogo": CATALOGO, "precos": PRECOS, "coletas": COLETAS}), Path(sys.argv[1]))
