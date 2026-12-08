import sys
import os
import re
import time
import threading
import logging
import uvicorn
import urllib.parse
import urllib.request
import json
from collections import namedtuple
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client, Client

from busca import buscar_detalhado, indexar, sem_acento
from cache_das_buscas import CacheDasBuscas, chave_da_busca
from Comparador_inteligente import cruzar_multiplos_produtos
from equivalencia import com_equivalencia, familias_equivalentes
from historico import chave_do_produto, hoje_em_brasilia
from limite_de_pedidos import LimiteDePedidos, limite_do_ambiente, segundos_para_esperar, visitante_do_pedido
from medidor_de_uso import (MedidorDeUso, EVENTO_ABERTURA, EVENTO_ATUALIZACAO_DA_LISTA, EVENTO_BUSCA, EVENTO_BUSCA_SEM_RESULTADO, EVENTO_HISTORICO,
                            ORIGEM_DA_LISTA, ORIGEM_DO_SITE)
from quedas import QuedasDoHistorico
from secoes import com_secao
from serie_de_precos import CacheDeSeries, PedidoInvalido, interpretar

# --- 1. CONFIGURAÇÃO SEGURA DO BANCO ---
SUPABASE_URL = "https://gtdvgdfalpsrnefzyfgu.supabase.co"

# A MÁGICA: O Python vai procurar a senha escondida no Servidor da Nuvem!
SUPABASE_KEY = os.environ.get("SUPABASE_KEY") 

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

@asynccontextmanager
async def ciclo_de_vida(_app):
    aquecer_catalogo(UF_DA_REGIAO, contexto="servidor iniciando")     # o servidor acabou de acordar: já começa a carregar o catálogo
    _medidor.ligar(_gravar_uso)         # a medição de uso só liga com o servidor de verdade: os testes, que chamam as funções direto, nunca falam com o banco por causa dela
    try:
        yield
    finally:
        _medidor.desligar(esperar=2.0)  # o servidor vai desligar: dá um instante para as somas que ainda estão na fila saírem


app = FastAPI(title="Motor de Comparação de Supermercados API", lifespan=ciclo_de_vida)

# Limite de pedidos por visitante (limite_de_pedidos.py, docs/seguranca_da_api.md). A cota é larga: uma pessoa usando o site fica muito abaixo; o que ela barra é o jorro de um endereço só.
# Dá para mudar no Render, sem mexer no código, pelas variáveis de ambiente LIMITE_DE_BUSCAS_POR_MINUTO e LIMITE_DE_HISTORICOS_POR_MINUTO (0 desliga).
_limite_de_buscas = LimiteDePedidos(limite_do_ambiente("LIMITE_DE_BUSCAS_POR_MINUTO", 240))
_limite_de_historicos = LimiteDePedidos(limite_do_ambiente("LIMITE_DE_HISTORICOS_POR_MINUTO", 120))
_barrados = {"quantos": 0, "avisado_em": float("-inf")}


def _limitar(limite):
    """Dependência do FastAPI: deixa o pedido passar ou responde 429 (a resposta de erro ainda passa pelo CORS, então o navegador a lê). Os pedidos barrados não entram na medição de uso."""
    def dependencia(request: Request):
        quem = visitante_do_pedido(request.headers, request.client.host if request.client else "")
        liberado, espera = limite.tentar(quem)
        if liberado:
            return
        _barrados["quantos"] += 1
        agora = time.monotonic()
        if agora - _barrados["avisado_em"] >= 60:       # uma linha por minuto no máximo: um laço de pedidos não pode inundar o log
            print(f"⛔ Limite de pedidos: {_barrados['quantos']} pedido(s) barrado(s) desde o último aviso (cota de {limite.maximo} por minuto por visitante)")
            _barrados["quantos"], _barrados["avisado_em"] = 0, agora
        raise HTTPException(status_code=429, detail="Muitos pedidos em pouco tempo. Espere um minuto e tente de novo.", headers={"Retry-After": segundos_para_esperar(espera)})
    return dependencia

# CORS aberto de propósito (o site é só um dos clientes possíveis; não há login nem cookie), mas só para o que a API faz: ler (GET). POST, PUT e DELETE nem existem aqui, então não há por que o
# navegador de outro site ser autorizado a tentá-los.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["*"],
)

def cep_para_o_log(cep) -> str:
    """Só os 5 primeiros dígitos do CEP vão para o log do servidor ("30130-***"). O CEP inteiro, junto com o IP que o provedor registra,
    localiza uma casa; os 5 primeiros apontam um trecho da cidade. O parâmetro é livre (qualquer um pode chamar a API): o que não for
    CEP não é escrito no log. Veja o aviso de privacidade em site/index.html e docs/privacidade.md."""
    digitos = re.sub(r"\D", "", str(cep))
    return f"{digitos[:5]}-***" if len(digitos) >= 5 else "(CEP inválido)"


def termo_para_o_log(item) -> str:
    """O que a pessoa buscou, para o log: numa linha só e com no máximo 80 caracteres. O parâmetro é livre (qualquer um chama a API): com quebra de linha ou caractere de controle,
    quem chamasse poderia forjar linhas no log do Render (como a do limite de pedidos) ou mandar um texto de 16 mil caracteres para ele."""
    limpo = "".join(c for c in " ".join(str(item).split()) if c.isprintable())
    return limpo if len(limpo) <= 80 else limpo[:79] + "…"


class EsconderCepDoLogDeAcesso(logging.Filter):
    """O uvicorn registra cada chamada com o endereço inteiro ("GET /comparar?cep=30130010&item=arroz"): troca o CEP por "30130-***"."""

    def filter(self, registro):
        argumentos = registro.args
        if isinstance(argumentos, tuple) and len(argumentos) >= 3 and isinstance(argumentos[2], str):
            novo = re.sub(r"(?i)\bcep=([^&\s]*)", lambda m: "cep=" + cep_para_o_log(urllib.parse.unquote(m.group(1))), argumentos[2])
            registro.args = argumentos[:2] + (novo,) + argumentos[3:]
        return True


logging.getLogger("uvicorn.access").addFilter(EsconderCepDoLogDeAcesso())


def obter_uf_pelo_cep(cep: str):
    digitos = re.sub(r"\D", "", str(cep))
    if len(digitos) != 8:                       # o parâmetro é livre: não vira endereço de consulta
        return "BR"
    try:
        url = f"https://viacep.com.br/ws/{digitos}/json/"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=3) as response:
            dados = json.loads(response.read().decode())
            return dados.get("uf", "BR")
    except:
        return "BR"

# --- 2. CATÁLOGO EM MEMÓRIA ---
# Os preços só mudam na carga diária. Por isso o catálogo de cada UF fica em memória e a busca é feita aqui, ignorando
# acentos. Antes, a busca trocava cada vogal por um curinga SQL ("óleo" virava "_l__") e trazia produtos sem relação.
#
# Com cerca de 8 mil produtos, baixar o catálogo leva uns 6 s. Por isso:
# - depois de CATALOGO_VALIDADE_SEGUNDOS a busca responde NA HORA com o catálogo que tem e a atualização roda em segundo
#   plano (só a primeira busca depois de o servidor acordar, sem catálogo nenhum, precisa esperar);
# - só uma atualização por UF acontece por vez, mesmo com várias buscas chegando juntas;
# - se a atualização falhar, o catálogo anterior continua valendo;
# - o servidor carrega o catálogo ao iniciar e, se ainda não tiver nenhum, quando alguém chama /saude; assim a primeira
#   busca já o encontra pronto. /saude NUNCA recarrega um catálogo que já existe (ver o próximo parágrafo).
#
# Os preços só mudam na carga diária, então 1 hora é folga de sobra. Cada recarga baixa cerca de 3,5 MB do Supabase; recarregando
# a cada 10 minutos isso dá uns 15 GB por mês, mais que a cota de saída de dados do plano gratuito. Com 1 hora, no pior caso
# (busca o dia todo) são uns 2,5 GB. Um monitor externo chamando /saude a cada 5 minutos para manter o Render acordado (ver
# docs/banco_de_dados.md) não pode, portanto, disparar recargas: por isso /saude só carrega o que falta.
#
# O selo "caiu X% em 7 dias" também lê o banco (o histórico de preços, em quedas.py), mas só uma vez por dia de carga e
# só os produtos que mudaram de preço (uns 600 KB): recarregar o catálogo no mesmo dia reaproveita o que já foi lido.
CATALOGO_VALIDADE_SEGUNDOS = 3600
TAMANHO_PAGINA = 1000  # limite de linhas por consulta do Supabase
UF_DA_REGIAO = "MG"    # Belo Horizonte e região metropolitana
# Só as colunas que a API devolve ou usa na busca e no agrupamento (fica de fora `texto_original`, o texto bruto do robô).
COLUNAS_SEM_UNIDADE = ("id,supermercado,nome,marca,ean,categoria,id_origem,termo,"
                       "preco_varejo,preco_atacado,quantidade_atacado,uf_cobertura,atualizado_em")
# `unidade` ("kg" = o preço é por quilo; docs/hortifruti.md) vem de docs/sql/coluna_unidade.sql. Se o banco não a tiver, a API segue sem ela
# em vez de cair: o catálogo é o coração do site.
COLUNAS_DO_CATALOGO = COLUNAS_SEM_UNIDADE + ",unidade"
_catalogos = {}   # uf -> (momento em que foi carregado, catálogo indexado)
_quedas = QuedasDoHistorico()   # preços de 7 dias antes, para o selo de queda
_series = CacheDeSeries()       # séries de preço de produtos, para o gráfico "histórico de preços" (/historico)
_buscas = CacheDasBuscas()      # a conta de cada busca (/comparar) por alguns minutos: a repetida sai de graça (cache_das_buscas.py, docs/seguranca_da_api.md)
_travas = {}      # uf -> trava: uma atualização por vez
_travas_das_travas = threading.Lock()


def _gravar_uso(evento: str, quantidade: int):
    """Soma `quantidade` no contador do dia (função `registrar_uso` do banco, docs/sql/uso_do_site.sql). SÓ o nome do evento (de uma lista
    fechada) e esse número saem daqui: nada de CEP, estado, termo buscado, IP ou horário."""
    supabase.rpc("registrar_uso", {"p_evento": evento, "p_qtd": quantidade}).execute()


_medidor = MedidorDeUso()   # medição de uso SEM rastrear ninguém: só somas por dia (medidor_de_uso.py, docs/uso_do_site.md). Nasce DESLIGADO: `ciclo_de_vida` o liga


def _trava_da_uf(uf: str):
    with _travas_das_travas:
        return _travas.setdefault(uf, threading.Lock())


def _vencido(guardado) -> bool:
    return time.monotonic() - guardado[0] >= CATALOGO_VALIDADE_SEGUNDOS


def _coluna_ausente(erro) -> bool:
    """O banco respondeu que uma coluna pedida não existe (e não, por exemplo, que a rede caiu)."""
    return "does not exist" in str(erro) or getattr(erro, "code", "") in ("42703", "PGRST204")


def baixar_catalogo(uf: str):
    """Lê do banco todos os produtos da UF (e do Brasil todo), de 1000 em 1000, e devolve o catálogo indexado."""
    produtos, inicio, colunas = [], 0, COLUNAS_DO_CATALOGO
    while True:
        try:
            pagina = supabase.table('produtos') \
                .select(colunas) \
                .in_('uf_cobertura', [uf, 'BR']) \
                .order('id') \
                .range(inicio, inicio + TAMANHO_PAGINA - 1) \
                .execute().data
        except Exception as erro:
            if colunas != COLUNAS_SEM_UNIDADE and _coluna_ausente(erro):
                print("⚠️ A tabela produtos não tem a coluna `unidade` (docs/sql/coluna_unidade.sql): sigo sem ela.")
                colunas, produtos, inicio = COLUNAS_SEM_UNIDADE, [], 0
                continue
            raise
        produtos.extend(pagina)
        if len(pagina) < TAMANHO_PAGINA:
            break
        inicio += TAMANHO_PAGINA
    # `chave_historico`: a chave que o histórico de preços usa para este produto (historico.chave_do_produto). O site a manda para /historico
    # quando a pessoa abre o gráfico. O produto sem nome (não deveria existir) fica sem ela, e o site não oferece o gráfico para ele.
    for produto in produtos:
        try:
            produto["chave_historico"] = chave_do_produto(produto)
        except (KeyError, TypeError):
            pass
    # Selo "caiu X% em 7 dias": marca os produtos cujo preço caiu em relação ao de 7 dias antes (quedas.py). Se o histórico
    # falhar, o catálogo segue sem selos.
    _quedas.anotar(supabase, produtos)
    # A chave de equivalência ("mesmo tipo e tamanho, qualquer marca") sai pronta daqui, junto com o produto: o site só agrupa
    # pelas chaves (ver equivalencia.py). Calcular o catálogo todo leva menos de 1 s.
    return indexar(com_secao(com_equivalencia(produtos)))


def _motivo_da_carga(contexto: str, guardado) -> str:
    """Para o log: quem pediu a carga e a idade do catálogo que ela substitui."""
    if guardado is None:
        return f"{contexto}, sem catálogo na memória"
    return f"{contexto}; o catálogo anterior tinha {(time.monotonic() - guardado[0]) / 60:.0f} min"


def atualizar_catalogo(uf: str, contexto: str = "atualização"):
    """Baixa e guarda o catálogo. Quem chega durante uma atualização espera por ela e usa o resultado, em vez de baixar de novo.

    `contexto` diz quem pediu ("primeira busca", "servidor iniciando"...). Cada carga vai para o log com o motivo e a duração,
    para entender no log do Render por que o catálogo foi baixado naquela hora e quanto o banco demorou."""
    with _trava_da_uf(uf):
        guardado = _catalogos.get(uf)
        if guardado and not _vencido(guardado):
            return guardado[1]
        motivo = _motivo_da_carga(contexto, guardado)
        inicio = time.monotonic()
        try:
            catalogo = baixar_catalogo(uf)
        except Exception as erro:
            print(f"⚠️ Catálogo de {uf}+BR: a carga falhou após {time.monotonic() - inicio:.1f} s ({motivo}): {erro!r}")
            raise
        print(f"📦 Catálogo de {uf}+BR carregado do banco em {time.monotonic() - inicio:.1f} s: {len(catalogo)} produtos ({motivo})")
        _catalogos[uf] = (time.monotonic(), catalogo)
        return catalogo


def atualizar_em_segundo_plano(uf: str, contexto: str = "segundo plano"):
    if _trava_da_uf(uf).locked():     # já há uma atualização em andamento
        return

    def trabalho():
        try:
            atualizar_catalogo(uf, contexto)
        except Exception:
            print(f"⚠️ Sigo com o catálogo anterior de {uf}.")      # o motivo da falha já foi para o log

    threading.Thread(target=trabalho, daemon=True).start()


def carregar_catalogo(uf: str):
    guardado = _catalogos.get(uf)
    if guardado is None:
        return atualizar_catalogo(uf, "primeira busca")         # primeira vez: não há o que mostrar, então espera
    if _vencido(guardado):
        atualizar_em_segundo_plano(uf, "busca com catálogo vencido")        # responde já com o catálogo que tem
    return guardado[1]


def aquecer_catalogo(uf: str, tambem_se_vencido: bool = True, contexto: str = "aquecimento"):
    """Deixa o catálogo carregando em segundo plano, se ainda não existe (ou, com `tambem_se_vencido`, se já venceu)."""
    guardado = _catalogos.get(uf)
    if guardado is None or (tambem_se_vencido and _vencido(guardado)):
        atualizar_em_segundo_plano(uf, contexto)


@app.api_route("/saude", methods=["GET", "HEAD"])
def saude(origem: str = ""):
    # Resposta leve, sem esperar o banco. Serve para acordar o servidor: o plano gratuito do Render "dorme" após
    # 15 minutos sem uso e a primeira chamada depois disso leva cerca de 1 minuto. Se o servidor acabou de acordar e
    # não tem catálogo, já o deixa carregando, assim a primeira busca depois de abrir o site não paga o download.
    # Catálogo vencido NÃO é recarregado aqui: um monitor chamando /saude de 5 em 5 minutos (para o servidor não dormir)
    # baixaria o catálogo do Supabase sem ninguém buscar nada. Quem recarrega o vencido é a próxima busca de verdade.
    # Aceita HEAD porque é o que vários monitores gratuitos enviam.
    aquecer_catalogo(UF_DA_REGIAO, tambem_se_vencido=False, contexto="chamada a /saude")
    # O site chama /saude ao abrir (para acordar o servidor) e acrescenta origem=site: só essas chamadas contam como "abertura".
    # Os monitores (que chamam /saude de 5 em 5 minutos) não mandam isso e não entram na conta.
    if origem == ORIGEM_DO_SITE:
        _medidor.contar(EVENTO_ABERTURA)
    return {"status": "ok"}

@app.get("/historico", dependencies=[Depends(_limitar(_limite_de_historicos))])
def historico_de_precos(chaves: str):
    """Os intervalos de preço (varejo) de até 8 produtos, para o gráfico do site.

    `chaves` = "Mercado|chave,Mercado|chave": o mercado e a `chave_historico` que a própria API pôs em cada produto de /comparar. A resposta traz,
    para cada um, `intervalos` = [{"desde", "ate" (vazio = vale até hoje), "preco"}] e o `hoje` de Brasília. Não recebe CEP nem nada pessoal.
    """
    try:
        pares = interpretar(chaves)
    except PedidoInvalido as erro:
        raise HTTPException(status_code=400, detail=str(erro))
    try:
        series = _series.obter(supabase, pares)
    except Exception as erro:
        print(f"⚠️ Histórico de preços indisponível: {erro!r}")
        raise HTTPException(status_code=503, detail="O histórico de preços está indisponível agora.")
    _medidor.contar(EVENTO_HISTORICO)
    return {"hoje": hoje_em_brasilia().isoformat(), "produtos": [{"mercado": m, "chave": k, "intervalos": series[(m, k)]} for m, k in pares]}


BuscaGuardada = namedtuple("BuscaGuardada", "produtos ocultos resto")    # quantos produtos, quantos ficaram de fora, e o resto da resposta (só leitura: é compartilhado)


def _calcular_busca(catalogo, item: str, todos: bool) -> BuscaGuardada:
    """A parte da resposta de /comparar que só depende da busca e do catálogo (nada de quem pediu): é isto que `_buscas` guarda.

    O que sai daqui é compartilhado entre todos os pedidos iguais: ninguém pode alterá-lo depois (a resposta o lê e o FastAPI o converte, sem mexer)."""
    # Produtos "principais" da busca; os que só citam a palavra no meio do nome ficam de fora quando há principais
    # suficientes (ver busca.py), a menos que se peça `todos=1`.
    busca = buscar_detalhado(catalogo, item, incluir_so_citam=todos)
    produtos_encontrados = busca.produtos
    ocultos = busca.ocultos_so_citam + busca.ocultos_pelo_limite
    relatorio_final = cruzar_multiplos_produtos([produtos_encontrados])
    # Grupos vendidos em mais mercados primeiro (são os que permitem comparar), depois ordem alfabética
    relatorio_final.sort(key=lambda g: (-len(g['opcoes_de_compra']), sem_acento(g['produto_base'])))
    mercados_acionados = list(set([p['supermercado'] for p in produtos_encontrados]))
    resto = {
        "mercados_consultados": mercados_acionados,
        "ocultos": ocultos,
        "ocultos_so_citam": busca.ocultos_so_citam,
        "ocultos_pelo_limite": busca.ocultos_pelo_limite,
        "so_citam_por_mercado": busca.so_citam_por_mercado,
        # Presente = os produtos trazem `chave_equivalencia`/`rotulo_equivalencia` (o site usa as chaves da API e não as suas).
        "equivalencia_familias": familias_equivalentes(),
        "carrinho_comparativo": relatorio_final
    }
    return BuscaGuardada(len(produtos_encontrados), ocultos, resto)


@app.get("/comparar", dependencies=[Depends(_limitar(_limite_de_buscas))])
def buscar_e_comparar(cep: str, item: str, todos: bool = False, origem: str = ""):
    print(f"\n📡 API Recebeu pedido ULTRA-RÁPIDO! Item: '{termo_para_o_log(item)}' | CEP: '{cep_para_o_log(cep)}'")

    uf_cliente = obter_uf_pelo_cep(cep)
    catalogo = carregar_catalogo(uf_cliente)

    # A conta pesada (a busca e o agrupamento) é a mesma para quem busca o mesmo, então fica guardada por alguns minutos (cache_das_buscas.py).
    # O que é de quem pediu (o CEP, a UF e o texto digitado) é montado de novo a cada pedido e NUNCA entra no que fica guardado.
    guardada, repetida = _buscas.obter(chave_da_busca(uf_cliente, item, todos), catalogo, lambda: _calcular_busca(catalogo, item, todos))
    print(f"🔍 '{termo_para_o_log(item)}': {guardada.produtos} produtos encontrados ({guardada.ocultos} ficaram de fora)" + (" [resposta guardada]" if repetida else ""))
    # Medição de uso (nada do pedido vai junto, só o nome do que aconteceu). `origem=lista` é o site renovando sozinho os preços da lista de
    # compras: não é uma busca de alguém, então não entra na conta de buscas. Conta também quando a resposta vem da memória: é uma busca de alguém.
    if origem == ORIGEM_DA_LISTA:
        _medidor.contar(EVENTO_ATUALIZACAO_DA_LISTA)
    else:
        _medidor.contar(EVENTO_BUSCA)
        if not guardada.produtos and not guardada.ocultos:
            _medidor.contar(EVENTO_BUSCA_SEM_RESULTADO)

    return {
        "status": "sucesso",
        "cep": cep,
        "uf": uf_cliente,
        "item": item,
        **guardada.resto,
    }

if __name__ == "__main__":
    print("🚀 API de Alta Velocidade Iniciada!")
    uvicorn.run(app, host="127.0.0.1", port=8000)
