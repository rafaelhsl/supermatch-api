# Segurança do site

Esta página explica os cabeçalhos de segurança que o Netlify manda em toda página do site (configurados em [`netlify.toml`](../netlify.toml)), o `robots.txt`, o `sitemap.xml` e a página 404. Eles entraram em 07/12/2026, antes do lançamento. A parte da API (limite de pedidos por visitante) está em [`seguranca_da_api.md`](seguranca_da_api.md).

## Por que isto importa para o Econolista

O aviso de privacidade promete que o site **não tem rastreadores, não usa o Google e só conversa com três endereços**. Os cabeçalhos fazem o navegador **cumprir** essa promessa: mesmo que alguém consiga injetar um script na página (ou que um dia uma letra ou uma imagem de fora seja posta no HTML por engano), o navegador **se recusa** a carregá-lo ou a enviar dados a qualquer endereço fora da lista.

## Os cabeçalhos

| Cabeçalho | Valor | O que faz |
|---|---|---|
| `Content-Security-Policy` | veja abaixo | A lista do que o site pode carregar e com quem pode falar. O que não está na lista é barrado. |
| `X-Frame-Options` | `DENY` | Ninguém pode pôr o site dentro de outra página (golpe do "clique escondido"). Vale para navegadores antigos; o `frame-ancestors` da política faz o mesmo nos novos. |
| `X-Content-Type-Options` | `nosniff` | O navegador não "adivinha" o tipo de um arquivo: um texto não vira script. |
| `Referrer-Policy` | `no-referrer` | O navegador não diz de que página veio quando fala com a API, a BrasilAPI ou o ViaCEP. |
| `Permissions-Policy` | geolocalização, câmera, microfone, pagamento e USB desligados | O site não usa nada disso; fica proibido caso um código estranho tente. |
| `Cross-Origin-Opener-Policy` | `same-origin` | Isola a aba de outras janelas que a abram. |
| `Strict-Transport-Security` | `max-age=31536000` | **Já vinha do Netlify** (o navegador só usa HTTPS neste domínio por 1 ano). |

## A política de conteúdo (CSP), diretiva a diretiva

| Diretiva | Valor | Por quê |
|---|---|---|
| `default-src` | `'none'` | Tudo que não for liberado abaixo é barrado. |
| `script-src` | `'self' 'unsafe-inline'` | Só o JavaScript do próprio site, que fica **dentro** do `index.html`. |
| `style-src` | `'self' 'unsafe-inline'` | Idem para o CSS (e para os `style=""` que o site escreve, como a cor de cada mercado). |
| `img-src` | `'self' data:` | Só imagens do próprio site e o ícone da aba (que é um `data:`). |
| `font-src` | `'self'` | **As letras são hospedadas aqui** (`site/fonts/`); nada do Google. |
| `connect-src` | `'self'` + a nossa API (`supermatch-api.onrender.com`), `brasilapi.com.br` e `viacep.com.br` | **Os únicos endereços com quem o site conversa.** O CEP só pode ir para eles. |
| `form-action` | `'self'` | Um formulário só envia para o próprio site. |
| `base-uri` | `'none'` | Ninguém muda de onde os endereços relativos partem. |
| `frame-ancestors` | `'none'` | O site não pode ser mostrado dentro de outra página. |
| `object-src` | `'none'` | Sem plugins. |
| `upgrade-insecure-requests` | | Nenhum pedido sai em `http`. |

**O que a política NÃO faz:** `'unsafe-inline'` em script e estilo é uma concessão. O site é um arquivo só, sem etapa de montagem, e o JavaScript e o CSS estão escritos dentro do HTML; para tirar o `'unsafe-inline'` seria preciso um número de uso único ou um hash por mudança, o que exige uma etapa de montagem (e um hash errado derrubaria o site no ar). O ganho que fica é grande mesmo assim: **nada de fora roda, e nada fala com um endereço que não esteja na lista**. Um ataque que consiga escrever HTML na página ainda poderia rodar um script dentro dela, mas não conseguiria mandar nada para fora.

## Como se garante que a política está certa

Uma política **larga demais** não protege; **justa demais** derruba o site no ar (uma conexão que ela não deixa, e a busca para de funcionar). Por isso há três camadas:

1. **`tests/test_cabecalhos.py`** confere a política contra o que o `site/index.html` **realmente chama**: o `connect-src` tem de ser exatamente os endereços `https://` que o script usa. Se o site passar a chamar um endereço novo (ou deixar de chamar um), o teste falha e diz qual.
2. **Todos os testes de navegador (`tests/navegador/`) servem o site com estes mesmos cabeçalhos** (`tests/navegador/_comum.py` lê o `netlify.toml`). Uma violação aparece como erro de teste, e não só no ar.
3. **`tests/navegador/test_site_cabecalhos.py`** prova que o navegador **aplica** a política: tenta carregar de `example.com` um `fetch`, um XHR, um script, uma imagem, uma moldura e um estilo, e todos são barrados; a API, a BrasilAPI e o ViaCEP passam; as letras do próprio site carregam.

## Para mudar a política (quando o site passar a falar com um endereço novo)

1. Escreva o endereço no `connect-src` (ou na diretiva certa) em `netlify.toml`.
2. `python tests/test_cabecalhos.py` e os testes de navegador devem passar.
3. **Atualize também o aviso de privacidade** (`site/index.html` e `docs/privacidade.md`): `tests/test_privacidade.js` falha se o site falar com um endereço que o aviso não cita.
4. Depois de publicar, confira no ar: `curl -sI https://econolista.com.br/` deve mostrar os cabeçalhos da tabela, e a busca precisa seguir funcionando.

**Prévias de PR do Netlify:** a barra de comentários do Netlify (o "drawer") carrega um script de fora e é barrada pela política nas prévias. É esperado e não afeta o site.

## robots.txt, sitemap.xml e a página 404

- **`site/robots.txt`:** deixa tudo aberto aos buscadores e aponta o mapa do site.
- **`site/sitemap.xml`:** lista a única página, `https://econolista.com.br/` (a mesma do `canonical`).
- **`site/404.html`:** o Netlify a mostra para qualquer endereço que não existe (com status 404), no visual do site, com um botão de volta ao início; `noindex`, para não entrar nas buscas. Os caminhos dela começam por `/` porque ela aparece em qualquer profundidade (`/a/b/c`).
