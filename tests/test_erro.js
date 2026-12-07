// Testes do "Encontrou um erro?" (o e-mail que a pessoa envia), que fica dentro de site/index.html.
// Rodar com:  node tests/test_erro.js
// O botão abre o programa de e-mail da pessoa com um texto pronto: o que ela escreveu e o que estava na tela (produto, preços, data deles).
// Nada sai do aparelho até ela enviar, e o CEP e a cidade nunca vão junto.
const fs = require("fs");
const path = require("path");
const html = fs.readFileSync(path.join(__dirname, "..", "site", "index.html"), "utf8");

const a = html.indexOf("/* @erro-inicio */"), b = html.indexOf("/* @erro-fim */");
if (a < 0 || b < 0) throw new Error("marcadores @erro-inicio / @erro-fim não encontrados em site/index.html");
const bloco = html.slice(a, b);
const { mensagemDeErro, erroPronto, ERRO_MAXIMO } = new Function(bloco + "; return { mensagemDeErro, erroPronto, ERRO_MAXIMO };")();

let ok = 0; const erros = [];
const confere = (cond, texto) => { if (cond) ok++; else erros.push(texto); };
const igual = (obtido, esperado, texto) => confere(JSON.stringify(obtido) === JSON.stringify(esperado), `${texto}\n      obtido:   ${JSON.stringify(obtido)}\n      esperado: ${JSON.stringify(esperado)}`);

const EMAIL = "contato@exemplo.test";
const CORTE = "\n\n---\nDados que estavam na tela (sem o seu CEP):\n";
const linhas = [
  { mercado: "Atacadão", preco: "R$ 24,90", nome: "" },
  { mercado: "Apoio Entrega", preco: "R$ 26,10", nome: "" },
  { mercado: "Super ABC", preco: "", nome: "" },
];

// ---- quando o botão libera: a mensagem precisa dizer alguma coisa ----
igual(ERRO_MAXIMO, 600, "a pessoa pode escrever até 600 caracteres");
for (const [texto, esperado, rotulo] of [["", false, "vazio"], [null, false, "null"], [undefined, false, "undefined"], ["   \n\t ", false, "só espaços"], ["ab", false, "2 letras"], ["  ab  ", false, "2 letras com espaços em volta"],
  ["abc", true, "3 letras"], [" a b ", true, "3 caracteres com espaço no meio"], ["a\n\nb", true, "uma linha em branco no meio"], ["x".repeat(600), true, "600 letras"], ["x".repeat(900), true, "900 letras"]]) {
  igual(erroPronto(texto), esperado, `erroPronto: ${rotulo}`);
}

// ---- sem produto (o link do rodapé): só o texto da pessoa, sem nada junto ----
{
  const m = mensagemDeErro({}, "  O site não abriu.  ", EMAIL);
  igual(m.assunto, "Econolista: encontrei um erro", "assunto sem produto");
  igual(m.corpo, "O site não abriu.", "o corpo é só o texto da pessoa, sem espaços nas pontas e sem separador");
  igual(m.junto, [], "nada vai junto");
  igual(m.copia, "Para: " + EMAIL + "\nAssunto: Econolista: encontrei um erro\n\nO site não abriu.", "o texto de copiar traz para quem, assunto e corpo");
  igual(mensagemDeErro(undefined, "oi aí", EMAIL).corpo, "oi aí", "sem contexto nenhum (undefined)");
  igual(mensagemDeErro(null, "oi aí", EMAIL).assunto, "Econolista: encontrei um erro", "contexto null");
}

// ---- com produto (a bandeirinha do cartão): o que estava na tela vai junto ----
{
  const m = mensagemDeErro({ produto: "Arroz Branco Tipo 1 5kg", equivalente: false, linhas, precosDe: "07/12 às 08:00" }, "O preço do Atacadão está errado.", EMAIL);
  igual(m.assunto, "Econolista: erro em Arroz Branco Tipo 1 5kg", "assunto com o produto");
  igual(m.junto, ["Produto: Arroz Branco Tipo 1 5kg", "Atacadão: R$ 24,90", "Apoio Entrega: R$ 26,10", "Super ABC: não vende", "Preços de 07/12 às 08:00"], "o que vai junto: produto, cada mercado (com preço ou \"não vende\") e a data");
  igual(m.corpo, "O preço do Atacadão está errado." + CORTE + m.junto.join("\n"), "o corpo é o texto, o corte e as linhas");
  igual(m.copia, "Para: " + EMAIL + "\nAssunto: " + m.assunto + "\n\n" + m.corpo, "copiar leva tudo");
}
{
  const m = mensagemDeErro({ produto: "Arroz", equivalente: true, linhas: [{ mercado: "Atacadão", preco: "R$ 5,00/kg", nome: "Arroz Camil Tipo 1 5Kg" }, { mercado: "Supernosso", preco: "", nome: "  " }] }, "Misturou produtos.", EMAIL);
  igual(m.junto, ["Produto: Arroz (qualquer marca)", "Atacadão: R$ 5,00/kg (Arroz Camil Tipo 1 5Kg)", "Supernosso: não vende"], "no produto equivalente: diz \"qualquer marca\" e o nome que cada mercado entra; sem data, a linha não aparece");
}

// ---- assunto: nome longo é cortado, quebra de linha e espaço duplo viram um espaço ----
{
  const setenta = "A".repeat(70), setentaeum = "B".repeat(71);
  igual(mensagemDeErro({ produto: setenta }, "xyz", EMAIL).assunto, "Econolista: erro em " + setenta, "70 caracteres: inteiro");
  igual(mensagemDeErro({ produto: setentaeum }, "xyz", EMAIL).assunto, "Econolista: erro em " + "B".repeat(69) + "…", "71 caracteres: 69 e reticências");
  igual(mensagemDeErro({ produto: "Leite\n  Integral\t1L " }, "xyz", EMAIL).junto[0], "Produto: Leite Integral 1L", "espaços e quebras de linha do nome viram um espaço só");
  igual(mensagemDeErro({ produto: "   " }, "xyz", EMAIL).assunto, "Econolista: encontrei um erro", "produto só de espaços conta como sem produto");
  igual(mensagemDeErro({ produto: "A".repeat(68) + " " + "B".repeat(10) }, "xyz", EMAIL).assunto, "Econolista: erro em " + "A".repeat(68) + "…", "o corte não deixa espaço pendurado antes das reticências");
}

// ---- o texto da pessoa: limite de 600, fim de linha padronizado ----
{
  const longo = "y".repeat(700);
  igual(mensagemDeErro({}, longo, EMAIL).corpo, "y".repeat(600), "700 letras: ficam 600");
  igual(mensagemDeErro({}, "x".repeat(599) + " " + "z".repeat(10), EMAIL).corpo, "x".repeat(599), "o corte nos 600 não deixa espaço no fim");
  igual(mensagemDeErro({}, "linha 1\r\nlinha 2\rlinha 3", EMAIL).corpo, "linha 1\nlinha 2\nlinha 3", "\\r\\n e \\r viram \\n");
}

// ---- o link mailto: tudo codificado, e ao decodificar volta exatamente o texto ----
{
  const texto = "Preço R$ 4,99 & “promoção” #1? 100% + 50% = 150%\nsegunda linha: ação 🧀";
  const m = mensagemDeErro({ produto: "Café & Chá 500g", linhas: [{ mercado: "Apoio Entrega", preco: "R$ 9,90", nome: "" }], precosDe: "07/12 às 08:00" }, texto, EMAIL);
  confere(m.mailto.startsWith("mailto:" + EMAIL + "?subject="), "o mailto começa com o endereço e o assunto");
  const [parteAssunto, parteCorpo] = m.mailto.slice(("mailto:" + EMAIL + "?subject=").length).split("&body=");
  igual(decodeURIComponent(parteAssunto), m.assunto, "o assunto decodificado é o assunto");
  igual(decodeURIComponent(parteCorpo), m.corpo.replace(/\n/g, "\r\n"), "o corpo decodificado é o corpo, com quebras de linha CRLF (como pede o padrão do mailto)");
  confere(!/[\s"<>]/.test(m.mailto), "o link não tem espaço, quebra de linha nem aspas");
  confere(m.mailto.split("&").length === 2 && m.mailto.split("?").length === 2, "o & e o ? do texto não viram separadores: só há um & e um ?");
  confere(!/#/.test(m.mailto), "o # do texto não vira âncora");
}

// ---- o tamanho do link: um texto de 600 letras em português e 4 mercados cabem folgado ----
{
  const frase = "No site do mercado o preço do produto é outro e a promoção já acabou, conforme a ação de ontem. ";
  const texto = frase.repeat(8).slice(0, 600);
  const quatro = ["Apoio Entrega", "Atacadão", "Supernosso", "Super ABC"].map((m) => ({ mercado: m, preco: "R$ 124,90", nome: "Arroz Branco Tipo 1 Camil Pacote 5kg" }));
  const m = mensagemDeErro({ produto: "Arroz Branco Tipo 1 Camil Pacote 5kg", equivalente: true, linhas: quatro, precosDe: "07/12 às 08:00" }, texto, EMAIL);
  confere(m.mailto.length < 2400, `o link com o texto máximo e 4 mercados fica abaixo de 2.400 caracteres (tem ${m.mailto.length}); acima disso alguns programas de e-mail cortam`);
}

// ---- o CEP e a cidade não entram, mesmo que alguém os ponha no contexto ----
{
  const m = mensagemDeErro({ produto: "Arroz", cep: "30130010", cidade: "Belo Horizonte/MG", linhas, precosDe: "07/12", usuario: { cep: "32607600" } }, "preço errado", EMAIL);
  // a frase do corte diz "sem o seu CEP" (no texto e, codificada, no link): tira essa frase antes de procurar o CEP de verdade
  const semAFrase = (s) => s.split("sem o seu CEP").join("").split(encodeURIComponent("sem o seu CEP")).join("");
  const tudo = semAFrase([m.assunto, m.corpo, m.mailto, m.copia, m.junto.join(" ")].join(" "));
  confere(!/30130010|30130-010|32607600|Belo%20Horizonte|Belo Horizonte|cep|cidade/i.test(tudo), "o CEP e a cidade que vierem no contexto não saem na mensagem");
  confere(tudo.includes("Arroz") && tudo.includes("preço"), "a checagem do CEP olha o texto certo (o produto e a mensagem estão nele)");
}

// ---- o bloco não traz o endereço de e-mail (ele é montado fora, no script) e a tela monta o contexto sem CEP ----
confere(!/@econolista|contato@|mailto:[^"'+]*@/.test(bloco), "o bloco não escreve o e-mail do projeto");
const script = html.slice(html.indexOf("<script>"), html.lastIndexOf("</script>"));
const contexto = (script.match(/const contextoDoProduto = \(g\) => \(\{[\s\S]*?\n  \}\);/) || [""])[0];
confere(contexto.length > 200 && /S\.mercadosAtivos\(\)/.test(contexto) && /U\.dataHora\(S\.estado\.busca\.atualizadoEm\)/.test(contexto), "a tela monta o contexto com o produto, os mercados e a data dos preços");
confere(!/\bcep\b|cidade|localStorage|estado\.cep/i.test(contexto), "o contexto da tela não lê o CEP nem a cidade");

console.log(`${ok} verificações passaram, ${erros.length} falharam`);
if (erros.length) { for (const e of erros) console.log("  ✗ " + e); process.exit(1); }
