"""Backtest da conferência da carga com o histórico real: quais dias ela teria sinalizado? (docs/carga_diaria.md, "Conferência de sanidade")

NÃO é um teste (o CI só roda `test_*.py`): é a régua para mexer nos limites de conferencia_da_carga.py. Antes de subir ou descer um limite, baixe um backup novo
(docs/backup.md: Actions > "Backup do histórico de preços" > o artefato) e rode:

    python tests/backtest_da_conferencia.py <pasta com catalogo.csv.gz, precos.csv.gz e coletas.csv.gz> [--tudo]

Para cada mercado e dia, compara a foto de ontem com a de hoje e mostra os dias com aviso ou grave (com --tudo, todos). Um bom limite sinaliza os incidentes
conhecidos (Atacadão em 25 e 26/11/2026, Super ABC em 24 a 27/11/2026) e nenhum dia normal.

A foto de um dia D é reconstruída do histórico: os produtos vistos em D (primeiro_dia <= D <= ultimo_dia) com o preço vigente em D. É uma aproximação (não sabe de
ausências no meio do caminho), e por isso o dia de uma coleta que falhou (Super ABC em 24/11) aparece com a foto do que o banco tinha.
"""
import csv
import gzip
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import conferencia_da_carga as cc  # noqa: E402


def ler(pasta, nome):
    with gzip.open(pasta / f"{nome}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def principal(argv):
    argumentos = [a for a in argv if not a.startswith("--")]
    if len(argumentos) != 1:
        print(__doc__)
        return 2
    pasta = Path(argumentos[0])
    catalogo = {int(c["id"]): c for c in ler(pasta, "catalogo")}
    precos = defaultdict(list)
    for p in ler(pasta, "precos"):
        precos[int(p["catalogo_id"])].append((date.fromisoformat(p["desde"]), date.fromisoformat(p["ate"]) if p["ate"] else None, float(p["preco_varejo"])))
    por_mercado = defaultdict(list)
    for i, c in catalogo.items():
        por_mercado[c["supermercado"]].append(i)
    dias = sorted({c["primeiro_dia"] for c in catalogo.values()})
    primeiro, ultimo = date.fromisoformat(dias[0]) + timedelta(days=2), max(date.fromisoformat(c["ultimo_dia"]) for c in catalogo.values())

    def foto(mercado, dia):
        linhas = []
        for i in por_mercado[mercado]:
            c = catalogo[i]
            if not (date.fromisoformat(c["primeiro_dia"]) <= dia <= date.fromisoformat(c["ultimo_dia"])):
                continue
            preco = next((pr for a, b, pr in precos[i] if a <= dia and (b is None or b >= dia)), None)
            if preco is not None:
                chave = c["chave_origem"]
                linhas.append({"nome": c["nome"], "preco_varejo": preco, "id_origem": chave[2:] if chave.startswith("v:") else None, "termo": None})
        return linhas

    sinalizados = combinacoes = 0
    for mercado in sorted(por_mercado):
        print(f"\n== {mercado}")
        dia = primeiro
        while dia <= ultimo:
            r = cc.conferir(mercado, foto(mercado, dia - timedelta(days=1)), foto(mercado, dia))
            combinacoes += 1
            marca = "GRAVE" if r.graves else ("aviso" if r.avisos else "")
            sinalizados += bool(marca)
            if marca or "--tudo" in argv:
                print(f"  {dia} {marca:5} {r.linha()}")
                for texto in r.graves + r.avisos:
                    print(f"           - {texto}")
            dia += timedelta(days=1)
    print(f"\ndias sinalizados: {sinalizados} de {combinacoes} combinações de mercado e dia")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(principal(sys.argv[1:]))
