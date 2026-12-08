// Testes do "Encontrou um erro?" (os detalhes do produto que a pessoa copia e o assunto do e-mail), que ficam dentro de site/index.html.
// Rodar com:  node tests/test_erro.js
// A janela do produto mostra os "Detalhes do produto" (produto, preço de cada mercado e a data dos preços) para a pessoa copiar e colar no e-mail dela.
// O site não envia nada, e o CEP e a cidade nunca entram nos detalhes.
const fs = require("fs");
const path = require("path");
const html = fs.readFileSync(path.join(__dirname, "..", "site", "index.html"), "utf8");

const a = html.indexOf("/* @erro-inicio */"), b = html.indexOf("/* @erro-fim */");
if (a < 0 || b < 0) throw new Error("marcadores @erro-inicio / @erro-fim não encontrados em site/index.html");
const bloco = html.slice(a, b);
const { detalhesDoErro } = new Function(bloco + "; return { detalhesDoErro };")();

let ok = 0; const erros = [];
const confere = (cond, texto) => { if (cond) ok++; else erros.push(texto); };
const igual = (obtido, esperado, texto) => confere(JSON.stringify(obtido) === JSON.stringify(esperado), `${texto}\n      obtido:   ${JSON.stringify(obtido)}\n      esperado: ${JSON.stringify(esperado)}`);

const EMAIL = "contato@exemplo.test";
const linhas = [
  { mercado: "Atacadão", preco: "R$ 24,90", nome: "" },
  { mercado: "Apoio Entrega", preco: "R$ 26,10", nome: "" },
  { mercado: "Super ABC", preco: "", nome: "" },
];

// ---- sem produto (o link do rodapé): não há detalhes, só o assunto geral e o endereço ----
{
  const d = detalhesDoErro({}, EMAIL);
  igual(d.assunto, "Econolista: encontrei um erro", "assunto sem produto");
  igual(d.junto, [], "sem produto, não há detalhes");
  igual(d.copia, "", "sem produto, não há o que copiar");
  igual(d.mailto, "mailto:" + EMAIL + "?subject=" + encodeURIComponent("Econolista: encontrei um erro"), "o link de e-mail leva só o endereço e o assunto");
  igual(detalhesDoErro(undefined, EMAIL).junto, [], "sem contexto nenhum (undefined)");
  igual(detalhesDoErro(null, EMAIL).assunto, "Econolista: encontrei um erro", "contexto null");
  igual(detalhesDoErro({ produto: "   " }, EMAIL).assunto, "Econolista: encontrei um erro", "produto só de espaços conta como sem produto");
}

// ---- com produto (a bandeirinha do cartão): os detalhes são o que estava na tela ----
{
  const d = detalhesDoErro({ produto: "Arroz Branco Tipo 1 5kg", equivalente: false, linhas, precosDe: "07/12 às 08:00" }, EMAIL);
  igual(d.assunto, "Econolista: erro em Arroz Branco Tipo 1 5kg", "assunto com o produto");
  igual(d.junto, ["Produto: Arroz Branco Tipo 1 5kg", "Atacadão: R$ 24,90", "Apoio Entrega: R$ 26,10", "Super ABC: não vende", "Preços de 07/12 às 08:00"], "os detalhes: produto, cada mercado (com preço ou \"não vende\") e a data");
  igual(d.copia, d.junto.join("\n"), "o que se copia é exatamente o que a janela mostra, uma linha por detalhe");
  igual(d.copia, "Produto: Arroz Branco Tipo 1 5kg\nAtacadão: R$ 24,90\nApoio Entrega: R$ 26,10\nSuper ABC: não vende\nPreços de 07/12 às 08:00", "o texto copiado, por extenso");
  igual(d.mailto, "mailto:" + EMAIL + "?subject=" + encodeURIComponent("Econolista: erro em Arroz Branco Tipo 1 5kg"), "o link de e-mail leva o endereço e o assunto, sem corpo (a pessoa cola os detalhes)");
  confere(!/body=/.test(d.mailto), "o link de e-mail não leva corpo: o texto é copiado pela pessoa");
}
{
  const d = detalhesDoErro({ produto: "Arroz", equivalente: true, linhas: [{ mercado: "Atacadão", preco: "R$ 5,00/kg", nome: "Arroz Camil Tipo 1 5Kg" }, { mercado: "Supernosso", preco: "", nome: "  " }] }, EMAIL);
  igual(d.junto, ["Produto: Arroz (qualquer marca)", "Atacadão: R$ 5,00/kg (Arroz Camil Tipo 1 5Kg)", "Supernosso: não vende"], "no produto equivalente: diz \"qualquer marca\" e o nome que cada mercado entra; sem data, a linha não aparece");
}
{
  const d = detalhesDoErro({ produto: "Leite", precosDe: "07/12 às 08:00" }, EMAIL);
  igual(d.junto, ["Produto: Leite", "Preços de 07/12 às 08:00"], "produto sem nenhum mercado: só o produto e a data");
}

// ---- assunto: nome longo é cortado, quebra de linha e espaço duplo viram um espaço ----
{
  const setenta = "A".repeat(70), setentaeum = "B".repeat(71);
  igual(detalhesDoErro({ produto: setenta }, EMAIL).assunto, "Econolista: erro em " + setenta, "70 caracteres: inteiro");
  igual(detalhesDoErro({ produto: setentaeum }, EMAIL).assunto, "Econolista: erro em " + "B".repeat(69) + "…", "71 caracteres: 69 e reticências");
  igual(detalhesDoErro({ produto: "Leite\n  Integral\t1L " }, EMAIL).junto[0], "Produto: Leite Integral 1L", "espaços e quebras de linha do nome viram um espaço só");
  igual(detalhesDoErro({ produto: "A".repeat(68) + " " + "B".repeat(10) }, EMAIL).assunto, "Econolista: erro em " + "A".repeat(68) + "…", "o corte não deixa espaço pendurado antes das reticências");
  igual(detalhesDoErro({ produto: "Mercado\nAtacadão", linhas: [{ mercado: " Super\nABC ", preco: " R$ 1,00\n", nome: "" }] }, EMAIL).junto, ["Produto: Mercado Atacadão", "Super ABC: R$ 1,00"], "o mercado e o preço também perdem quebras de linha e espaços das pontas");
}

// ---- o assunto no link: tudo codificado, e ao decodificar volta exatamente o assunto ----
{
  const d = detalhesDoErro({ produto: "Café & Chá 500g: 100% + 50% = #1? “promoção” 🧀" }, EMAIL);
  const assunto = d.mailto.slice(("mailto:" + EMAIL + "?subject=").length);
  confere(d.mailto.startsWith("mailto:" + EMAIL + "?subject="), "o link começa com o endereço e o assunto");
  igual(decodeURIComponent(assunto), d.assunto, "o assunto decodificado é o assunto");
  confere(!/[\s"<>&#?]/.test(assunto), "no assunto codificado não sobra espaço, aspas, &, # nem ? (o & e o ? do nome do produto não viram separadores)");
  confere(d.mailto.split("?").length === 2 && !d.mailto.includes("&"), "o link tem um só ? e nenhum &");
}

// ---- o CEP e a cidade não entram, mesmo que alguém os ponha no contexto ----
{
  const d = detalhesDoErro({ produto: "Arroz", cep: "30130010", cidade: "Belo Horizonte/MG", linhas, precosDe: "07/12", usuario: { cep: "32607600" } }, EMAIL);
  const tudo = [d.assunto, d.copia, d.mailto, d.junto.join(" ")].join(" ");
  confere(!/30130010|30130-010|32607600|Belo%20Horizonte|Belo Horizonte|cep|cidade/i.test(tudo), "o CEP e a cidade que vierem no contexto não saem nos detalhes nem no link");
  confere(tudo.includes("Arroz") && tudo.includes("Atac"), "a checagem do CEP olha o texto certo (o produto e os mercados estão nele)");
}

// ---- o bloco não traz o endereço de e-mail (ele é montado fora, no script) e a tela monta o contexto sem CEP ----
confere(!/@econolista|contato@|mailto:[^"'+]*@/.test(bloco), "o bloco não escreve o e-mail do projeto");
const script = html.slice(html.indexOf("<script>"), html.lastIndexOf("</script>"));
const contexto = (script.match(/const contextoDoProduto = \(g\) => \(\{[\s\S]*?\n  \}\);/) || [""])[0];
confere(contexto.length > 200 && /S\.mercadosAtivos\(\)/.test(contexto) && /U\.dataHora\(S\.estado\.busca\.atualizadoEm\)/.test(contexto), "a tela monta o contexto com o produto, os mercados e a data dos preços");
confere(!/\bcep\b|cidade|localStorage|estado\.cep/i.test(contexto), "o contexto da tela não lê o CEP nem a cidade");

// ---- a janela: sem caixa de texto, com os dois textos (rodapé e produto) e o aviso de que o CEP não entra fora dela ----
const janela = html.slice(html.indexOf('<dialog id="janelaErro"'), html.indexOf("</dialog>", html.indexOf('<dialog id="janelaErro"')));
confere(/<h3 class="campo">Detalhes do produto<\/h3>/.test(janela), "a janela tem o título \"Detalhes do produto\"");
confere(/Conte o que viu de errado: um preço diferente do site do mercado, produtos misturados, uma tela que não funciona\./.test(janela), "a janela do rodapé traz a frase \"Conte o que viu de errado: ...\"");
confere(!/<textarea|<input|<form|<select/.test(janela), "a janela não tem caixa de texto nem formulário");
confere(!/CEP|cidade|aparelho/i.test(janela.replace(/<[^>]*>/g, " ")), "a janela não fala de CEP, cidade nem de dados do aparelho");

console.log(`${ok} verificações passaram, ${erros.length} falharam`);
if (erros.length) { for (const e of erros) console.log("  ✗ " + e); process.exit(1); }
