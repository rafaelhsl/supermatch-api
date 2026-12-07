# Backup do histórico de preços

O plano gratuito do Supabase **não faz cópia de segurança**. Das tabelas do projeto, só o histórico de preços não se refaz: ele existe porque cada dia foi registrado, e um dia perdido não volta. Por isso, uma vez por semana um trabalho do GitHub lê essas tabelas e guarda uma cópia.

## O que entra e o que fica de fora

| Tabela | No backup? | Por quê |
|---|---|---|
| `catalogo` | sim | os produtos com identidade estável ([`historico_de_precos.md`](historico_de_precos.md)) |
| `precos` | sim | o preço de cada produto ao longo do tempo: **o que não se refaz** |
| `coletas` | sim | o que cada carga fez (sem ela, um dia sem coleta pareceria queda de preço) |
| `produtos` | não | a foto do dia; a carga a apaga e a recria todo dia |
| `uso_diario` | não | são as somas de acesso ao site, e o artefato do GitHub de um repositório público é visível a qualquer pessoa com conta no GitHub. Perder isso custa só a estatística |

Os três arquivos têm o mesmo conteúdo que já é público no site (nomes e preços de produtos de supermercado). Nenhum dado de visitante entra.

## Quando roda e onde ficam os arquivos

- **Todo domingo, 02:23 de Brasília**, e a qualquer hora pelo botão: GitHub → aba **Actions** → **Backup do histórico de preços** → **Run workflow**. O GitHub pode atrasar a execução agendada em algumas horas; tudo bem.
- O arquivo [`.github/workflows/backup-historico.yml`](../.github/workflows/backup-historico.yml) roda [`backup_do_banco.py`](../backup_do_banco.py), que **só lê** o banco (com a chave secreta `SUPABASE_KEY`, a mesma da carga) e grava, numa pasta:
  - `catalogo.csv.gz`, `precos.csv.gz` e `coletas.csv.gz`: uma tabela cada, em CSV com cabeçalho, comprimido;
  - `manifesto.json`: quando foi gerado, quantas linhas e quais colunas tem cada tabela, e o SHA-256 de cada arquivo.
- A pasta fica como **artefato** da execução (no fim da página da execução, em "Artifacts"), com o nome `backup-do-historico-<número da execução>`, por **90 dias**.
- **Tamanho:** o histórico cresce uns 60 MB por ano no banco, e em CSV comprimido ocupa bem menos. O primeiro backup de verdade (07/12/2026) tinha 13.556 produtos, 27.502 preços e 132 coletas, em uns **585 KB** compactados. O tamanho real de cada backup aparece ao lado do nome do artefato, na página da execução: vale olhar de vez em quando.
- **Fila:** o backup tem fila própria (não divide a da carga diária, para nunca cancelar uma carga que espera a vez). Se os dois rodarem juntos, o backup aguenta: aceita linhas que entram durante a leitura.

## Como o backup se vigia

O script **falha** (a execução fica vermelha e o GitHub manda e-mail) se:

- o número de linhas lidas é **menor** que o que o banco diz ter antes da leitura, ou **maior** que o que ele diz ter depois (uma página perdida ou repetida);
- falta a chave secreta;
- o banco não responde.

Linhas que entram **durante** a leitura (uma carga gravando) não derrubam o backup: ele aceita qualquer número entre a contagem do começo e a do fim. Um backup que passa por bom e está incompleto seria pior que nenhum, por isso a conferência é rígida.

**Se a execução ficar vermelha:** abra a execução, leia a linha `⛔ O backup NÃO confere` (ou o erro) e rode de novo pelo botão. Se repetir, o banco ou a chave têm problema, e a carga diária também deve estar falhando.

## Uma cópia fora do GitHub (uma vez por mês, uns 2 minutos)

Os artefatos somem em 90 dias e moram no mesmo lugar do código. Uma vez por mês, baixe o backup mais recente e guarde num lugar seu (OneDrive, HD externo):

1. GitHub → **Actions** → **Backup do histórico de preços** → a última execução verde → em **Artifacts**, clique em `backup-do-historico-…`. Baixa um `.zip`.
2. Guarde o `.zip` com a data no nome (por exemplo `backup-2026-12.zip`).

Pela linha de comando, com o `gh`: `gh run list --workflow backup-historico.yml --limit 3` e depois `gh run download <número da execução> --dir backup-2026-12`.

## Como restaurar

O que se restaura é o histórico (`catalogo`, `precos` e `coletas`). A tabela `produtos` não precisa: a próxima carga a recria em minutos.

**Não restaure por cima de um banco que está funcionando** sem ter certeza do que está fazendo: o `COPY` não aceita linhas repetidas e falha no meio. O caminho seguro é restaurar num **projeto Supabase novo** (e ensaiar uma vez, antes de precisar). Se for mesmo trocar de projeto, depois é preciso trocar o `SUPABASE_KEY` na carga e na API (veja [`render.md`](render.md)) e a URL do projeto no código.

### Passo a passo

1. **Projeto novo e tabelas vazias.** No SQL Editor do projeto novo, rode os scripts de [`sql/`](sql): [`historico_precos.sql`](sql/historico_precos.sql) (as três tabelas do backup), [`colunas_do_coletor.sql`](sql/colunas_do_coletor.sql), [`coluna_unidade.sql`](sql/coluna_unidade.sql) e [`uso_do_site.sql`](sql/uso_do_site.sql). A tabela `produtos` vem do script de [`banco_de_dados.md`](banco_de_dados.md).
2. **Descompacte os arquivos** (`gunzip *.csv.gz` no Mac, Linux ou Git Bash; no Windows, o 7-Zip ou "Extrair tudo"). Confira com o `manifesto.json` que o número de linhas de cada arquivo é o esperado (o arquivo tem uma linha a mais: o cabeçalho).
3. **Conecte com o `psql`** pelo banco: no Supabase, **Project Settings → Database → Connection string**, e use a **Session pooler** (funciona em redes sem IPv6). A senha é a do banco, e não a chave `SUPABASE_KEY`. O `psql` entra como o dono do banco e ignora o RLS, que só barra a API.
4. **Importe nesta ordem** (`catalogo` antes de `precos`, que aponta para ele). As colunas vão escritas porque o `COPY` não lê os nomes do cabeçalho: ele só pula a primeira linha, e a ordem tem de ser a do arquivo.

   ```
   \copy catalogo (id, supermercado, chave_origem, nome, ean, marca, categoria, primeiro_dia, ultimo_dia, ativo) from 'catalogo.csv' with (format csv, header true)
   \copy precos (catalogo_id, praca, desde, ate, preco_varejo, preco_atacado, quantidade_atacado, disponivel) from 'precos.csv' with (format csv, header true)
   \copy coletas (dia, supermercado, praca, status, itens, erro) from 'coletas.csv' with (format csv, header true)
   ```

   Se o banco tiver colunas a mais ou em outra ordem (alguma mudança futura), a linha de cabeçalho de cada arquivo e o `manifesto.json` dizem a ordem certa do backup.
5. **Ajuste a numeração do `catalogo`.** O `id` volta com os mesmos números, mas a numeração automática do projeto novo recomeça do 1 e, sem este passo, o primeiro produto novo repetiria um `id` que já existe:

   ```
   select setval(pg_get_serial_sequence('catalogo', 'id'), (select max(id) from catalogo));
   ```
6. **Confira** as contagens (`select count(*) from catalogo;` e as outras duas) contra o `manifesto.json`, e rode a carga uma vez (Actions → **Carga diária de preços** → **Run workflow**, com `gravar` = `sim`): ela religa o que já existe e continua o histórico de onde parou.

### O que o ensaio garantiu

[`tests/postgres_de_verdade/testa_restauracao_do_backup.mjs`](../tests/postgres_de_verdade/testa_restauracao_do_backup.mjs) gera um backup de exemplo com os casos difíceis (vírgula, aspas e quebra de linha no nome, acentos, campos vazios, `false`, preço sem data final), cria as tabelas com [`historico_precos.sql`](sql/historico_precos.sql) num Postgres de verdade e importa **do jeito deste documento** (`COPY … CSV HEADER`, na ordem do passo 4). Confere que voltaram as mesmas linhas, os mesmos `id`, os campos vazios como `NULL` e os índices aceitando tudo, e que o passo 5 é necessário (sem ele a primeira inclusão nova bate numa chave repetida). Foi feito à mão; veja [`testes.md`](testes.md).

## Limites

- **O backup é de uma foto semanal.** Se o banco se perder no sábado, perdem-se até 6 dias de histórico: eles não voltam, mas a carga seguinte recomeça de onde a restauração parou (o buraco aparece no histórico como dia sem coleta).
- **O arquivo não é criptografado.** Não precisa: só tem dados públicos de preço.
- **Não substitui a conferência diária.** Se uma carga gravar dados errados, o backup da semana copia o erro. Quem tenta impedir que o dado errado entre é a [conferência de sanidade da carga](carga_diaria.md#conferência-de-sanidade-a-coleta-veio-mas-veio-certa).
