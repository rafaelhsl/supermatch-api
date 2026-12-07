"""Backup do histórico de preços: exporta as tabelas que NÃO se refazem (docs/backup.md).

O Supabase gratuito não faz cópia de segurança. A tabela `produtos` não precisa de backup (a carga a recria todo dia), mas o histórico de preços sim: ele só existe porque cada dia foi
registrado, e um dia perdido não volta. Este script lê `catalogo`, `precos` e `coletas` pela API do Supabase (só leitura, com a chave secreta) e grava, numa pasta:

    catalogo.csv.gz, precos.csv.gz, coletas.csv.gz  (CSV com cabeçalho, comprimido: o formato que o `\\copy` do psql lê de volta)
    manifesto.json                                  (quando foi gerado, quantas linhas e quais colunas de cada tabela, e o SHA-256 de cada arquivo)

Se o número de linhas lidas não bate com o que o banco diz ter, o script FALHA (sai com erro, o GitHub avisa por e-mail): backup que não confere não é backup.

Uso:  SUPABASE_KEY=... python backup_do_banco.py --pasta backup
`uso_diario` (as somas da medição de uso) fica de fora de propósito: são números de acesso do site e o artefato do GitHub de um repositório público é visível; veja docs/backup.md.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# tabela -> colunas da chave primária (a ordem estável que a leitura em páginas precisa: sem ela, uma linha poderia se repetir ou faltar entre uma página e outra)
TABELAS = {
    "catalogo": ["id"],
    "precos": ["catalogo_id", "praca", "desde"],
    "coletas": ["dia", "supermercado", "praca"],
}
TAMANHO_DA_PAGINA = 1000        # o teto do PostgREST/Supabase por consulta


class BackupNaoConfere(Exception):
    pass


def _valor_do_csv(valor):
    """None vira campo vazio sozinho (o csv escreve None como vazio, e no `\\copy ... csv` vazio sem aspas é NULL); booleano vira true/false; o resto, o texto que o banco devolveu."""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (dict, list)):
        return json.dumps(valor, ensure_ascii=False)
    return valor


def _contar(banco, tabela):
    return banco.table(tabela).select(TABELAS[tabela][0], count="exact").range(0, 0).execute().count


def exportar_tabela(banco, tabela, destino: Path):
    """Lê a tabela inteira, em páginas, e grava `destino` (CSV comprimido). Devolve {"linhas", "colunas", "sha256"}; levanta BackupNaoConfere se as linhas lidas não batem com a contagem."""
    antes = _contar(banco, tabela)
    colunas, linhas, inicio = None, 0, 0
    with open(destino, "wb") as arquivo, gzip.GzipFile(filename="", mode="wb", fileobj=arquivo, mtime=0) as bruto:     # mtime 0: o mesmo conteúdo dá o mesmo arquivo
        saida = io.TextIOWrapper(bruto, encoding="utf-8", newline="")
        escritor = csv.writer(saida, lineterminator="\n")
        while True:
            consulta = banco.table(tabela).select("*")
            for coluna in TABELAS[tabela]:
                consulta = consulta.order(coluna)
            pagina = consulta.range(inicio, inicio + TAMANHO_DA_PAGINA - 1).execute().data
            if not pagina:
                break
            if colunas is None:
                colunas = list(pagina[0].keys())
                escritor.writerow(colunas)
            for linha in pagina:
                escritor.writerow([_valor_do_csv(linha.get(c)) for c in colunas])
            linhas += len(pagina)
            if len(pagina) < TAMANHO_DA_PAGINA:
                break
            inicio += TAMANHO_DA_PAGINA
        saida.flush()
        saida.detach()
    depois = _contar(banco, tabela)
    # entre a 1ª e a última contagem podem entrar linhas (uma carga em andamento); nunca podem faltar
    if not antes <= linhas <= depois:
        raise BackupNaoConfere(f"{tabela}: o banco tem {antes} linha(s) antes e {depois} depois, e o backup leu {linhas}")
    return {"linhas": linhas, "colunas": colunas or [], "sha256": hashlib.sha256(destino.read_bytes()).hexdigest()}


def exportar(banco, pasta: Path, agora=None):
    """Exporta as três tabelas para `pasta` e escreve o manifesto. Devolve o manifesto."""
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = {"gerado_em": (agora or datetime.now(timezone.utc)).isoformat(timespec="seconds"), "formato": "csv.gz, com cabeçalho; vazio sem aspas = NULL", "tabelas": {}}
    for tabela in TABELAS:
        arquivo = f"{tabela}.csv.gz"
        manifesto["tabelas"][tabela] = {"arquivo": arquivo, **exportar_tabela(banco, tabela, pasta / arquivo)}
        print(f"💾 {tabela}: {manifesto['tabelas'][tabela]['linhas']} linhas", flush=True)
    (pasta / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifesto


def principal(argv=None):
    if hasattr(sys.stdout, "reconfigure"):          # o console do Windows (cp1252) quebra com os emojis; um teste que troca a saída por um texto não tem isto
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Backup do histórico de preços (só leitura).")
    parser.add_argument("--pasta", default="backup", help="onde gravar os arquivos (padrão: backup)")
    args = parser.parse_args(argv)
    chave = os.environ.get("SUPABASE_KEY")
    if not chave:
        print("⛔ Falta a variável de ambiente SUPABASE_KEY.", file=sys.stderr)
        return 2
    from supabase import create_client
    banco = create_client("https://gtdvgdfalpsrnefzyfgu.supabase.co", chave)
    try:
        exportar(banco, Path(args.pasta))
    except BackupNaoConfere as erro:
        print(f"⛔ O backup NÃO confere: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal())
