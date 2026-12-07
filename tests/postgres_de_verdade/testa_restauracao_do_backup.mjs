// Prova que o backup (backup_do_banco.py) RESTAURA: gera um backup de exemplo com os casos difíceis, cria as tabelas de docs/sql/historico_precos.sql num Postgres de verdade
// (PGlite = Postgres em WebAssembly, sem instalar nada) e importa os arquivos do jeito que docs/backup.md manda (COPY ... CSV HEADER). Depois confere o que voltou.
// Um backup que nunca foi restaurado não é backup: este teste fecha isso.
//
// É feito à mão (o CI não roda: precisa de `npm install`). Quando mexer em backup_do_banco.py ou nas tabelas do histórico, rode:
//   cd tests/postgres_de_verdade && npm install && node testa_restauracao_do_backup.mjs
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";
import { PGlite } from "@electric-sql/pglite";

const pasta = join(mkdtempSync(join(tmpdir(), "backup-")), "b");
const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
execFileSync(python, [fileURLToPath(new URL("./gera_backup_de_exemplo.py", import.meta.url)), pasta], { env: { ...process.env, PYTHONUTF8: "1" }, stdio: "inherit" });

let ok = 0;
const falhas = [];
const confere = (cond, texto) => { if (cond) ok++; else falhas.push(texto); console.log((cond ? "OK    " : "FALHA ") + texto); };

const db = new PGlite();
await db.exec(readFileSync(new URL("../../docs/sql/historico_precos.sql", import.meta.url), "utf8"));       // as tabelas vazias, como num projeto novo

// 1) a importação, na ordem que docs/backup.md manda: catalogo antes de precos (a chave estrangeira)
const manifesto = JSON.parse(readFileSync(join(pasta, "manifesto.json"), "utf8"));
for (const tabela of ["catalogo", "precos", "coletas"]) {
  const csv = gunzipSync(readFileSync(join(pasta, manifesto.tabelas[tabela].arquivo)));
  const colunas = manifesto.tabelas[tabela].colunas.join(", ");
  await db.query(`COPY ${tabela} (${colunas}) FROM '/dev/blob' WITH (FORMAT csv, HEADER true)`, [], { blob: new Blob([csv]) });
  const { rows } = await db.query(`select count(*)::int as n from ${tabela}`);
  confere(rows[0].n === manifesto.tabelas[tabela].linhas, `${tabela}: voltaram ${rows[0].n} de ${manifesto.tabelas[tabela].linhas} linhas`);
}

// 2) o que voltou é igual ao que saiu (valores, nulos, tipos)
const c = (await db.query("select id, nome, ean, marca, ativo, primeiro_dia::text as dia from catalogo order by id")).rows;
confere(c.length === 4 && c[0].id === 10 && c[3].id === 13, "os ids do catálogo voltaram os mesmos (o COPY aceita o id mesmo sendo 'generated always')");
confere(c[0].nome === 'Leite, integral "UHT" 1L' && c[1].nome === "Linha 1\nLinha 2" && c[2].nome === "Açúcar Cristal (café) — 1kg", "vírgula, aspas, quebra de linha e acentos voltaram iguais");
confere(c[0].ean === "7890000000000" && c[1].ean === null && c[1].marca === null, "campo vazio voltou como NULL");
confere(c[0].ativo === true && c[2].ativo === true && c[3].ativo === false, "booleano true/false voltou como booleano");
confere(c[0].dia === "2026-11-04", "a data voltou como data");
const p = (await db.query("select catalogo_id, desde::text as desde, ate::text as ate, preco_varejo::float8 as v, preco_atacado::float8 as a, quantidade_atacado as q, disponivel from precos order by catalogo_id, desde")).rows;
confere(p.length === 3 && p[0].v === 12.9 && p[0].a === 11.5 && p[0].q === 6 && p[0].ate === "2026-11-20", "o preço (numeric), a quantidade e a data final voltaram iguais");
confere(p[1].ate === null && p[1].a === null && p[1].q === null && p[1].v === 13.49, "o preço vigente (sem data final) voltou com NULL no lugar certo");
confere(p[2].disponivel === false, "disponivel = false voltou");
const k = (await db.query("select dia::text as dia, supermercado, status, itens, erro from coletas order by supermercado")).rows;
confere(k.length === 2 && k[0].erro === null && k[1].erro === 'o servidor, "fora do ar"\nsem resposta' && k[1].status === "falhou", "as coletas voltaram, inclusive o erro com aspas e quebra de linha");
const unico = (await db.query("select count(*)::int as n from precos where ate is null")).rows[0].n;
confere(unico === 2, "os índices e as restrições aceitaram os dados (um preço vigente por produto)");

// 3) depois de restaurar, a numeração automática precisa continuar de onde parou (o passo de docs/backup.md)
await db.exec("select setval(pg_get_serial_sequence('catalogo', 'id'), (select max(id) from catalogo))");
const novo = (await db.query("insert into catalogo (supermercado, chave_origem, nome, primeiro_dia, ultimo_dia) values ('Atacadao', 'v:novo', 'Produto novo', '2026-12-08', '2026-12-08') returning id")).rows[0].id;
confere(novo === 14, `depois do setval, um produto novo ganha o id 14 (ganhou ${novo})`);
let repetiu = false;
{
  const outra = new PGlite();
  await outra.exec(readFileSync(new URL("../../docs/sql/historico_precos.sql", import.meta.url), "utf8"));
  await outra.query("COPY catalogo (id, supermercado, chave_origem, nome, ean, marca, categoria, primeiro_dia, ultimo_dia, ativo) FROM '/dev/blob' WITH (FORMAT csv, HEADER true)", [], { blob: new Blob([gunzipSync(readFileSync(join(pasta, "catalogo.csv.gz")))]) });
  try {
    for (let i = 0; i < 12; i++) await outra.query("insert into catalogo (supermercado, chave_origem, nome, primeiro_dia, ultimo_dia) values ('Atacadao', $1, 'Produto novo', '2026-12-08', '2026-12-08')", [`v:novo${i}`]);
  } catch (e) { repetiu = /duplicate key/.test(String(e.message)); }
}
confere(repetiu, "sem o setval, a numeração recomeça do 1 e, no 10º produto novo, bate no id 10 que já voltou do backup: por isso o passo está em docs/backup.md");

console.log(`\n${ok} verificações passaram, ${falhas.length} falharam`);
if (falhas.length) { for (const f of falhas) console.log("  ✗ " + f); process.exit(1); }
