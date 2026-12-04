// Testes dos filtros de categoria e de mercado (as contas puras do bloco @filtros de site/index.html).
// Rodar com:  node tests/test_filtros.js
// A API manda `secao` em cada produto (o grupo do termo da lista de onde ele veio); o site conta quantos produtos há em cada categoria e em cada mercado, filtra e escreve a frase do título.
const fs = require("fs");
const path = require("path");
const html = fs.readFileSync(path.join(__dirname, "..", "site", "index.html"), "utf8");

const a = html.indexOf("/* @filtros-inicio */"), b = html.indexOf("/* @filtros-fim */");
if (a < 0 || b < 0) throw new Error("marcadores @filtros-inicio / @filtros-fim não encontrados em site/index.html");
const { SEM_SECAO, secaoDaOpcao, secoesDosGrupos, filtrarPorSecoes, secoesEfetivas, listaEmPalavras, contarSecoes, mercadosEfetivos, contarMercados, filtrarPorMercados } =
  new Function(html.slice(a, b) + "; return { SEM_SECAO, secaoDaOpcao, secoesDosGrupos, filtrarPorSecoes, secoesEfetivas, listaEmPalavras, contarSecoes, mercadosEfetivos, contarMercados, filtrarPorMercados };")();

let ok = 0; const erros = [];
const confere = (cond, texto) => { if (cond) ok++; else erros.push(texto); };
const igual = (obtido, esperado, texto) => confere(JSON.stringify(obtido) === JSON.stringify(esperado), `${texto}\n      obtido:   ${JSON.stringify(obtido)}\n      esperado: ${JSON.stringify(esperado)}`);

const op = (mercado, nome, secao, extra = {}) => ({ supermercado: mercado, nome, preco_varejo: 5, ...(secao === undefined ? {} : { secao }), ...extra });
const g = (nome, ...opcoes) => ({ produto_base: nome, opcoes_de_compra: opcoes });

// "tomate": o tomate é Hortifrúti; o extrato e o molho são Mercearia (o exemplo do pedido)
const TOMATE = g("Tomate Italiano Quilo", op("Atacadao", "Tomate Italiano Quilo", "Hortifrúti"), op("Supernosso", "Tomate Italiano 500g", "Hortifrúti"));
const CEREJA = g("Tomate Cereja 300g", op("Supernosso", "Tomate Cereja 300g", "Hortifrúti"));
const EXTRATO = g("Extrato de Tomate Elefante 300g", op("Super ABC", "Extrato de Tomate Elefante 300g", "Mercearia"), op("Atacadao", "Extrato de Tomate Elefante 300g", "Mercearia"));
const MOLHO1 = g("Molho de Tomate Heinz 340g", op("Supernosso", "Molho de Tomate Heinz 340g", "Mercearia"));
const MOLHO2 = g("Molho de Tomate Pomarola 340g", op("Apoio Entrega", "Molho de Tomate Pomarola 340g", "Mercearia"));
const BUSCA = [EXTRATO, MOLHO1, TOMATE, MOLHO2, CEREJA];

// ---- a categoria de um produto ----
igual(secaoDaOpcao(op("Atacadao", "x", "Hortifrúti")), "Hortifrúti", "a seção que a API mandou");
igual(secaoDaOpcao(op("Atacadao", "x")), "Outros", "sem `secao` (API antiga ou termo que saiu da lista): Outros");
igual(secaoDaOpcao(op("Atacadao", "x", "")), "Outros", "`secao` vazia também é Outros");
igual(secaoDaOpcao(null), "Outros", "opção vazia não quebra");
igual(SEM_SECAO, "Outros", "o nome da categoria dos sem seção");

// ---- quantos produtos em cada categoria ----
igual(secoesDosGrupos(BUSCA), [{ nome: "Hortifrúti", total: 2 }, { nome: "Mercearia", total: 3 }], "tomate: 2 em Hortifrúti (os cartões), 3 em Mercearia; ordem alfabética");
igual(secoesDosGrupos([]), [], "sem resultados, sem categorias");
igual(secoesDosGrupos([MOLHO1, MOLHO2]), [{ nome: "Mercearia", total: 2 }], "uma categoria só (o site não mostra o filtro)");
igual(secoesDosGrupos([g("A", op("Atacadao", "A")), g("B", op("Atacadao", "B"))]), [{ nome: "Outros", total: 2 }], "API antiga: tudo em Outros, uma categoria só");
const MISTO = g("Misto", op("Atacadao", "Misto 1", "Hortifrúti"), op("Supernosso", "Misto 2", "Mercearia"), op("Apoio Entrega", "Misto 3", "Mercearia"));
igual(secoesDosGrupos([MISTO]), [{ nome: "Hortifrúti", total: 1 }, { nome: "Mercearia", total: 1 }], "um cartão com duas categorias conta uma vez em cada, e as opções repetidas não contam em dobro");
igual(secoesDosGrupos([g("Sem", op("Atacadao", "Sem")), g("Com", op("Atacadao", "Com", "Limpeza"))]), [{ nome: "Limpeza", total: 1 }, { nome: "Outros", total: 1 }], "Outros vem por último");
igual(secoesDosGrupos(["Mercearia", "Hortifrúti", "Café, chá e matinais", "Bebidas", "Bebê", "Carnes e congelados", "Pet", "Limpeza", "Higiene", "Laticínios e frios", "Outros"].map((s) => g(s, op("Atacadao", s, s)))).map((s) => s.nome),
  ["Bebê", "Bebidas", "Café, chá e matinais", "Carnes e congelados", "Higiene", "Hortifrúti", "Laticínios e frios", "Limpeza", "Mercearia", "Pet", "Outros"], "as dez categorias da lista, em ordem alfabética do português (Bebê antes de Bebidas), Outros por último");

// ---- filtrar ----
const entrada = JSON.stringify(BUSCA);
igual(filtrarPorSecoes(BUSCA, new Set(["Hortifrúti"])).map((x) => x.produto_base), ["Tomate Italiano Quilo", "Tomate Cereja 300g"], "só Hortifrúti: os dois tomates, na ordem em que vieram");
igual(filtrarPorSecoes(BUSCA, new Set(["Mercearia"])).map((x) => x.produto_base), ["Extrato de Tomate Elefante 300g", "Molho de Tomate Heinz 340g", "Molho de Tomate Pomarola 340g"], "só Mercearia");
igual(filtrarPorSecoes(BUSCA, new Set(["Hortifrúti", "Mercearia"])).length, 5, "as duas categorias: tudo");
confere(filtrarPorSecoes(BUSCA, new Set()) === BUSCA, "nenhuma escolhida: nada é filtrado (a mesma lista)");
confere(filtrarPorSecoes(BUSCA, undefined) === BUSCA, "sem conjunto: nada é filtrado");
igual(filtrarPorSecoes(BUSCA, new Set(["Pet"])), [], "uma categoria que não há na busca esvazia");
const filtrado = filtrarPorSecoes([MISTO], new Set(["Mercearia"]));
igual(filtrado.length === 1 && filtrado[0].opcoes_de_compra.map((o) => o.nome), ["Misto 2", "Misto 3"], "o cartão misto fica só com as opções da categoria escolhida");
igual(filtrarPorSecoes([MISTO], new Set(["Hortifrúti"]))[0].opcoes_de_compra.map((o) => o.nome), ["Misto 1"], "e o outro lado do cartão misto");
igual(filtrado[0].produto_base, "Misto", "o resto do cartão (nome, ids) segue igual");
igual(JSON.stringify(BUSCA), entrada, "filtrar não altera a lista original");
igual(filtrarPorSecoes([g("Antigo", op("Atacadao", "Antigo"))], new Set(["Outros"])).length, 1, "Outros também pode ser escolhido");

// ---- o que vale de fato ----
const disponiveis = secoesDosGrupos(BUSCA);
igual([...secoesEfetivas(new Set(["Hortifrúti"]), disponiveis)], ["Hortifrúti"], "uma escolhida que existe vale");
igual([...secoesEfetivas(new Set(["Hortifrúti", "Pet"]), disponiveis)], ["Hortifrúti"], "a que não está nesta busca (ou neste modo) é descartada");
igual([...secoesEfetivas(new Set(["Pet"]), disponiveis)], [], "se nenhuma existe, é como se não houvesse filtro");
igual([...secoesEfetivas(undefined, disponiveis)], [], "sem escolha, nada");
igual([...secoesEfetivas(new Set(["Hortifrúti"]), [])], [], "sem categorias na busca, nada vale");

// ---- a frase do título ----
igual(listaEmPalavras(["Hortifrúti"]), "Hortifrúti", "uma categoria");
igual(listaEmPalavras(["Hortifrúti", "Mercearia"]), "Hortifrúti e Mercearia", "duas");
igual(listaEmPalavras(["Bebidas", "Limpeza", "Pet"]), "Bebidas, Limpeza e Pet", "três");
igual(listaEmPalavras([]), "", "nenhuma");


// ---- contar as categorias levando em conta o outro filtro ----
const todasAsSecoes = secoesDosGrupos(BUSCA);
igual(contarSecoes(todasAsSecoes, BUSCA), [{ nome: "Hortifrúti", total: 2 }, { nome: "Mercearia", total: 3 }], "sem outro filtro, as contagens de sempre");
igual(contarSecoes(todasAsSecoes, [TOMATE, CEREJA]), [{ nome: "Hortifrúti", total: 2 }, { nome: "Mercearia", total: 0 }], "se o filtro de mercado deixou só os tomates, a Mercearia fica com 0 (e continua na lista)");
igual(contarSecoes(todasAsSecoes, []), [{ nome: "Hortifrúti", total: 0 }, { nome: "Mercearia", total: 0 }], "tudo escondido: todas com 0, nenhuma some");

// ---- filtro de mercado ----
const ATIVOS = [{ id: "Apoio Entrega", nome: "Apoio Entrega", cor: "#2a78d6" }, { id: "Atacadao", nome: "Atacadão", cor: "#eb6834" }, { id: "Supernosso", nome: "Supernosso", cor: "#6250d6" }, { id: "Super ABC", nome: "Super ABC", cor: "#1baf7a" }];
// BUSCA: TOMATE (Atacadão, Supernosso), CEREJA (Supernosso), EXTRATO (Super ABC, Atacadão), MOLHO1 (Supernosso), MOLHO2 (Apoio Entrega)
igual(contarMercados(ATIVOS, BUSCA).map((m) => [m.id, m.total]), [["Apoio Entrega", 1], ["Atacadao", 2], ["Supernosso", 3], ["Super ABC", 1]], "quantos cartões cada mercado vende, na ordem do site");
igual(contarMercados(ATIVOS, BUSCA)[1], { id: "Atacadao", nome: "Atacadão", cor: "#eb6834", total: 2 }, "cada mercado leva nome e cor para o botão");
igual(contarMercados(ATIVOS.slice(0, 3), BUSCA).map((m) => m.id), ["Apoio Entrega", "Atacadao", "Supernosso"], "só os mercados que entregam na cidade têm botão");
igual(contarMercados(ATIVOS, []).map((m) => m.total), [0, 0, 0, 0], "sem cartões, tudo 0");
igual(contarMercados(ATIVOS, [g("Dois", op("Atacadao", "a", "X"), op("Atacadao", "b", "X"))]).map((m) => m.total), [0, 1, 0, 0], "duas opções do mesmo mercado no cartão contam uma vez");

igual(filtrarPorMercados(BUSCA, new Set(["Atacadao"])).map((x) => x.produto_base), ["Extrato de Tomate Elefante 300g", "Tomate Italiano Quilo"], "só o que o Atacadão vende, na ordem em que veio");
igual(filtrarPorMercados(BUSCA, new Set(["Apoio Entrega"])).map((x) => x.produto_base), ["Molho de Tomate Pomarola 340g"], "só o que o Apoio vende");
igual(filtrarPorMercados(BUSCA, new Set(["Apoio Entrega", "Super ABC"])).map((x) => x.produto_base), ["Extrato de Tomate Elefante 300g", "Molho de Tomate Pomarola 340g"], "dois mercados marcados: o que um OU o outro vende");
confere(filtrarPorMercados(BUSCA, new Set()) === BUSCA, "nenhum marcado: nada é filtrado (a mesma lista)");
confere(filtrarPorMercados(BUSCA, undefined) === BUSCA, "sem conjunto: nada é filtrado");
const atacadao = filtrarPorMercados(BUSCA, new Set(["Atacadao"]));
igual(atacadao.find((x) => x.produto_base.startsWith("Extrato")).opcoes_de_compra.map((o) => o.supermercado), ["Super ABC", "Atacadao"], "o cartão que fica mantém o preço de TODOS os mercados (a comparação), e não só o do marcado");
igual(filtrarPorMercados(BUSCA, new Set(["Mercado Que Nao Existe"])), [], "um mercado sem nenhum produto esvazia");
igual(JSON.stringify(BUSCA), entrada, "filtrar por mercado não altera a lista original");

igual([...mercadosEfetivos(new Set(["Atacadao", "Supernosso"]), ATIVOS)], ["Atacadao", "Supernosso"], "os marcados que entregam na cidade valem");
igual([...mercadosEfetivos(new Set(["Atacadao", "Super ABC"]), ATIVOS.slice(0, 3))], ["Atacadao"], "o marcado que a cidade nova não atende é descartado");
igual([...mercadosEfetivos(undefined, ATIVOS)], [], "sem escolha, nada");

// ---- os dois filtros juntos: categoria primeiro (nas opções), mercado depois (nos cartões) ----
const duasEtapas = filtrarPorMercados(filtrarPorSecoes(BUSCA, new Set(["Mercearia"])), new Set(["Apoio Entrega", "Atacadao"]));
igual(duasEtapas.map((x) => x.produto_base), ["Extrato de Tomate Elefante 300g", "Molho de Tomate Pomarola 340g"], "Mercearia vendida no Apoio ou no Atacadão: o extrato e o molho Pomarola");
igual(filtrarPorMercados(filtrarPorSecoes(BUSCA, new Set(["Hortifrúti"])), new Set(["Apoio Entrega"])), [], "Hortifrúti vendido no Apoio: nada (o Apoio não vende tomate), e o site avisa que os filtros escondem tudo");

// ---- o desenho está no arquivo, acessível ----
confere(/<fieldset class="secoes"><legend>Categoria<\/legend>/.test(html), "o filtro é um grupo (fieldset) com a legenda Categoria");
confere(/<input type="checkbox" \$\{atributos\}/.test(html) && /data-secao="\$\{U\.esc\(s\.nome\)\}" data-foco="sec-\$\{i\}"/.test(html), "cada categoria é uma caixa de marcar de verdade, com o nome escapado e o foco guardado");
confere(/<legend>Vendido em<\/legend>/.test(html) && /data-filtro-mercado="\$\{U\.esc\(m\.id\)\}" data-foco="mer-\$\{i\}"/.test(html), "o filtro de mercado é outro grupo (fieldset), com a legenda Vendido em, e cada mercado é uma caixa de marcar");
confere(/b\.mercados\.length > 1/.test(html), "o filtro de mercado só aparece quando há mais de um mercado na cidade");
confere(/!marcada && total === 0 \? " disabled"/.test(html), "a opção sem nenhum produto fica desabilitada, a menos que já esteja marcada");
confere(!/localStorage[^;]*mercadosEscolhidos|guardar\(\s*"mercados?/i.test(html), "o mercado escolhido também não é guardado no aparelho");
confere(/\.secao input:focus-visible \+ span \{ outline: 3px solid/.test(html), "o foco do teclado aparece na categoria");
confere(/b\.secoes\.length > 1/.test(html), "o filtro só aparece quando há mais de uma categoria");
confere(!/localStorage[^;]*secao/i.test(html) && !/guardar\(\s*"secoes?/.test(html), "a categoria escolhida não é guardada no aparelho (cada busca começa sem filtro)");

console.log(`${ok} verificações passaram, ${erros.length} falharam`);
if (erros.length) { for (const e of erros) console.log("  ✗ " + e); process.exit(1); }
