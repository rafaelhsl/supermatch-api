"""Conferência de sanidade da carga diária (docs/carga_diaria.md): antes de gravar um mercado, compara o que acabou de ser coletado com o que
está no banco (a carga de ontem) e barra a gravação se a mudança for grande demais para ser verdade.

Por quê: uma coleta pode "dar certo" (sem erro, com itens) e vir ERRADA. Em 25/11/2026 o Atacadão passou a mandar o preço de frutas e verduras por outra
unidade (banana de R$ 3,79 para R$ 0,56) e o site mostrou isso por um dia, sem nenhuma falha na carga. Nenhuma outra checagem pega isso.

Os três sinais, e de onde vêm os limites (medidos no histórico real de 04/11 a 06/12/2026, backup de 07/12; docs/carga_diaria.md):

| Sinal                                         | Num dia normal            | Aviso                  | Barra a gravação      |
| itens de ontem que sumiram                    | até uns 3%                | 10% ou mais            | 25% ou mais           |
| preços que mudaram 3x ou mais (ou 1/3 ou menos) | até 5 itens (0,19%)    | 8 itens e 0,3%         | 15 itens e 0,8%       |
| preços que mudaram mais de 30%                | até 4,3% (Black Friday 6,9%) | 10% ou mais       | (só avisa)            |

No dia do erro do Atacadão foram 24 itens (1,07%) com preço 3x diferente: barraria. A mudança de preço "pequena e geral" (o mercado reajusta tudo em 5%)
não é sinal de erro e não conta. Quem decide o que fazer com o resultado é alimentar_banco.py; este arquivo só compara (sem rede, sem banco).
"""
from dataclasses import dataclass, field

from historico import chave_do_produto, chave_origem

MINIMO_PARA_COMPARAR = 200       # com menos itens de ontem (ou em comum) a conta não diz nada: não compara
SUMIRAM_AVISO, SUMIRAM_GRAVE = 0.10, 0.25
ABSURDO_AVISO = (8, 0.003)       # (itens, fração dos itens em comum): preço 3x maior ou 3x menor
ABSURDO_GRAVE = (15, 0.008)
RAZAO_ABSURDA = 3
MUDOU_MUITO = 0.30               # variação de mais de 30% para cima ou para baixo
MUDARAM_MUITO_AVISO = 0.10
MODOS = ("bloquear", "so_avisar", "desligada")


@dataclass
class Conferencia:
    mercado: str
    comparou: bool = False
    porque_nao: str = ""
    base: int = 0               # itens de ontem que valem para comparar (dos termos que foram coletados)
    agora: int = 0
    sumiram: int = 0
    em_comum: int = 0
    absurdos: int = 0
    mudaram_muito: int = 0
    avisos: list = field(default_factory=list)
    graves: list = field(default_factory=list)

    def linha(self):
        if not self.comparou:
            return f"conferência não feita: {self.porque_nao}"
        partes = [f"{self.agora} itens agora, {self.base} de ontem ({_pct(self.sumiram, self.base)} sumiram)"]
        if self.em_comum >= MINIMO_PARA_COMPARAR:
            partes.append(f"{self.absurdos} preço(s) mudaram {RAZAO_ABSURDA}x ou mais")
            partes.append(f"{_pct(self.mudaram_muito, self.em_comum)} mudaram mais de {round(MUDOU_MUITO * 100)}%")
        else:
            partes.append(f"só {self.em_comum} itens em comum: preços não comparados")
        return "; ".join(partes)


def _pct(parte, total):
    return f"{parte / total * 100:.1f}%".replace(".", ",") if total else "0,0%"


def _itens(produtos, termos_fora=()):
    """{chave do produto: (menor preço de varejo, chave pelo nome)}. Ignora o que não tem nome ou preço válido e os termos que falharam nesta carga.

    A chave pelo nome existe para o produto que ontem não tinha id do mercado (modo antigo, ou antes de um coletor novo) e hoje tem, e vice-versa: o
    histórico (historico.py) também o reencontra pelo nome.
    """
    fora = set(termos_fora)
    itens = {}
    for p in produtos:
        if p.get("termo") in fora:          # (linha sem termo, do modo antigo, tem termo None e nunca está em `fora`)
            continue
        try:
            preco = round(float(p["preco_varejo"]), 2)
        except (KeyError, TypeError, ValueError):
            continue
        if preco <= 0 or not str(p.get("nome") or "").strip():
            continue
        chave = chave_do_produto(p)
        if chave not in itens or preco < itens[chave][0]:
            itens[chave] = (preco, chave_origem(p["nome"]))
    return itens


def conferir(mercado, antigos, novos, termos_falhos=()):
    """Compara as linhas de ontem (`antigos`, as de `produtos` no banco) com as de agora (`novos`, a coleta). -> Conferencia.

    Termos que falharam nesta carga ficam fora da conta dos dois lados: o banco mantém as linhas antigas deles, e o que não foi coletado não "sumiu".
    """
    resultado = Conferencia(mercado)
    antes = _itens(antigos, termos_falhos)
    agora = _itens(novos)
    agora_pelo_nome = {}
    for preco, pelo_nome in agora.values():
        agora_pelo_nome[pelo_nome] = min(preco, agora_pelo_nome.get(pelo_nome, preco))
    resultado.base, resultado.agora = len(antes), len(agora)
    if len(antes) < MINIMO_PARA_COMPARAR:
        resultado.porque_nao = f"o banco tem só {len(antes)} itens do mercado (menos que {MINIMO_PARA_COMPARAR}), pouco para comparar"
        return resultado
    resultado.comparou = True

    comuns = []                                      # (preço de ontem, preço de hoje) dos itens que existem nos dois dias
    for chave, (preco_de_ontem, pelo_nome) in antes.items():
        achado = agora[chave][0] if chave in agora else agora_pelo_nome.get(pelo_nome)
        if achado is None:
            resultado.sumiram += 1
        else:
            comuns.append((preco_de_ontem, achado))
    fracao = resultado.sumiram / len(antes)
    texto = f"{resultado.sumiram} de {len(antes)} itens de ontem ({_pct(resultado.sumiram, len(antes))}) sumiram"
    if fracao >= SUMIRAM_GRAVE:
        resultado.graves.append(texto)
    elif fracao >= SUMIRAM_AVISO:
        resultado.avisos.append(texto)

    resultado.em_comum = len(comuns)
    if len(comuns) < MINIMO_PARA_COMPARAR:
        return resultado
    resultado.absurdos = sum(1 for velho, novo in comuns if novo / velho >= RAZAO_ABSURDA or novo / velho <= 1 / RAZAO_ABSURDA)
    resultado.mudaram_muito = sum(1 for velho, novo in comuns if abs(novo - velho) / velho > MUDOU_MUITO)
    fracao_absurda = resultado.absurdos / len(comuns)
    texto = f"{resultado.absurdos} preço(s) mudaram {RAZAO_ABSURDA} vezes ou mais, para cima ou para baixo ({_pct(resultado.absurdos, len(comuns))} dos itens em comum)"
    if resultado.absurdos >= ABSURDO_GRAVE[0] and fracao_absurda >= ABSURDO_GRAVE[1]:
        resultado.graves.append(texto)
    elif resultado.absurdos >= ABSURDO_AVISO[0] and fracao_absurda >= ABSURDO_AVISO[1]:
        resultado.avisos.append(texto)
    if resultado.mudaram_muito / len(comuns) >= MUDARAM_MUITO_AVISO:
        resultado.avisos.append(f"{_pct(resultado.mudaram_muito, len(comuns))} dos preços mudaram mais de {round(MUDOU_MUITO * 100)}% de ontem para hoje")
    return resultado


def modo_do_ambiente(valor):
    """O que vale para CONFERENCIA_DA_CARGA: vazio = "bloquear". Valor que ninguém conhece também (na dúvida, a conferência fica ligada e barrando)."""
    valor = (valor or "").strip().lower()
    return valor if valor in MODOS else "bloquear"


def ler_produtos_do_mercado(banco, mercado, com_colunas_novas=True):
    """As linhas de `produtos` do mercado (o que o site mostra hoje), 1.000 por consulta. Só leitura."""
    colunas = "nome,preco_varejo" + (",id_origem,termo" if com_colunas_novas else "")
    linhas, inicio = [], 0
    while True:
        pagina = banco.table("produtos").select(colunas).eq("supermercado", mercado).order("id").range(inicio, inicio + 999).execute().data
        linhas.extend(pagina)
        if len(pagina) < 1000:
            return linhas
        inicio += 1000
