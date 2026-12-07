# Segurança da API: limite de pedidos

A API (`api_supabase.py`, no Render) é pública: aceita pedidos de qualquer endereço (CORS aberto), porque o site é só um dos clientes possíveis. O servidor gratuito do Render é pequeno. Um visitante, ou um robô, disparando centenas de buscas por segundo o deixaria lento para todos. Desde 07/12/2026 cada visitante tem uma **cota de pedidos por minuto**; passou dela, recebe `429 Muitos pedidos` e, no cabeçalho `Retry-After`, quantos segundos esperar. (Os cabeçalhos de segurança do site estão em [`seguranca.md`](seguranca.md).)

## A cota

| Endereço | Cota por visitante | Observação |
|---|---|---|
| `GET /comparar` | **240 por minuto** | a busca e a renovação dos preços da lista |
| `GET /historico` | **120 por minuto** | o gráfico de preços |
| `GET /saude` | sem limite | o monitor que mantém o servidor acordado e a abertura do site não podem ser barrados |

**A cota é larga de propósito.** Uma pessoa usando o site (buscas, a lista que se renova sozinha, os gráficos) fica muito abaixo: uma lista de 100 itens se renova com 100 pedidos de uma vez. O que o limite barra é o **jorro**: um laço de pedidos de um endereço só. Uma rede em que muita gente divide o mesmo endereço (uma empresa, uma escola) tem a mesma cota para todos; 240 por minuto é 4 por segundo, e esse caso é raro.

**O que não é:** não é uma defesa contra um ataque de verdade (para isso é preciso uma camada na frente do servidor, como um CDN com proteção), e quem consegue trocar de endereço a cada pedido passa por ele. É o cinto de segurança contra o acidente comum.

## Como funciona

[`limite_de_pedidos.py`](../limite_de_pedidos.py): uma **janela deslizante** em memória. Cada visitante guarda os instantes dos pedidos do último minuto; com 240 deles na janela, o seguinte é barrado até o mais antigo sair. Detalhes que contam:

- **Quem é o visitante.** Atrás do proxy do Render o endereço direto é o do proxy; o do visitante vem no cabeçalho `cf-connecting-ip` (o Cloudflare, que o Render usa na frente, o escreve), e, sem ele, no primeiro item de `x-forwarded-for`. Quem escrever esses cabeçalhos por conta própria só troca a própria identificação, o que o limite já não impede.
- **Privacidade.** O IP **nunca é gravado, nem vai para o log**. Na memória fica só um **código embaralhado** (`blake2b` com um sal aleatório que muda a cada reinício), por no máximo 1 minuto. O Render, por conta própria, já guarda o IP nos registros dele por 7 dias (o aviso de privacidade diz isso). Veja [`privacidade.md`](privacidade.md).
- **A memória tem um fim.** A tabela de visitantes tem teto (20.000): ao entrar um novo com a tabela cheia, saem primeiro os que já não têm pedido na janela e, depois, os mais antigos (que ganham a cota de volta se reaparecerem).
- **Pedido barrado não gasta nada:** não consulta o catálogo, não entra na medição de uso e **não vai para o log** um a um (uma linha por minuto no máximo: "⛔ Limite de pedidos: N pedido(s) barrado(s)...", sem dizer quem).
- **Pedido inválido também gasta cota** (um `/historico` com chave errada, por exemplo): senão o limite não protegeria dos pedidos-lixo.
- **A recusa chega ao navegador:** a resposta 429 passa pelo CORS, então o site a lê. Ele mostra "Muitas buscas em pouco tempo. Espere um minuto e busque de novo." (e não "confira a conexão").

## Mudar a cota sem mexer no código

No painel do Render, em **Environment** do serviço, crie (ou mude) as variáveis `LIMITE_DE_BUSCAS_POR_MINUTO` e `LIMITE_DE_HISTORICOS_POR_MINUTO`. **`0` desliga** o limite daquele endereço; um valor que não é número vale o padrão. O serviço reinicia sozinho ao salvar.

**Quando mexer:** se, depois do lançamento, aparecer a mensagem "⛔ Limite de pedidos" no log do Render **sem** haver abuso (uma rede grande dividindo um endereço), suba a cota. Se um robô estiver derrubando o servidor e a cota atual não bastar, desça.

## Testes

- `tests/test_limite_de_pedidos.py` (16 testes): a cota e a janela deslizante (com um relógio de teste), a tabela com teto, a trava entre linhas de execução (as 8 linhas juntas nunca passam da cota), quem é o visitante (e que o IP não aparece no código), a variável de ambiente e, na API de verdade (pedidos HTTP simulados, sem servidor): o 429 com `Retry-After` e CORS, outro visitante não afetado, `/saude` sem limite, o pedido barrado fora da medição de uso e o IP fora do log. Nele um erro real foi achado e corrigido (a poda da tabela cheia apagava o visitante novo antes de ele gastar o primeiro pedido).
- 17 mutações do módulo (tirar a trava, errar `>=`, derrubar o visitante errado, não embaralhar o IP...) foram feitas à mão; todas reprovaram.
- `tests/navegador/test_site_limite.py`: a mensagem do site no 429 (e que ela não aparece no 500).
