"""Limite de pedidos por visitante da API (docs/seguranca_da_api.md).

A API é pública e aceita pedidos de qualquer endereço (CORS aberto, o site é só um dos clientes). O servidor gratuito do Render é pequeno: um único visitante, ou um robô, disparando
centenas de buscas por segundo o deixaria lento para todos. Aqui cada visitante tem uma cota por minuto; passou dela, recebe "429 Muitos pedidos" e a espera em `Retry-After`.

A cota é GENEROSA de propósito: uma pessoa usando o site (busca, atualização dos preços da lista, gráficos) fica muito abaixo dela. O que ela barra é o jorro: um laço de pedidos de
um endereço só. Não é uma defesa contra um ataque de verdade (para isso é preciso uma camada na frente do servidor), e quem consegue trocar de endereço a cada pedido passa por ela.

Privacidade: o endereço IP do visitante vive só na memória do servidor, por no máximo uma janela (1 minuto), **embaralhado** com um sal aleatório que muda a cada reinício; nunca é gravado,
nem escrito no log, nem mandado a ninguém. O Render, por conta própria, já guarda o IP nos registros dele por 7 dias (o aviso de privacidade diz isso).
"""
import hashlib
import math
import os
import threading
import time
from collections import OrderedDict, deque


class LimiteDePedidos:
    """Janela deslizante: no máximo `maximo` pedidos por `janela` segundos para cada visitante. Em memória, seguro para várias linhas de execução."""

    def __init__(self, maximo: int, janela: float = 60.0, relogio=time.monotonic, max_visitantes: int = 20000):
        self.maximo, self.janela, self.relogio, self.max_visitantes = maximo, janela, relogio, max_visitantes
        self._pedidos = OrderedDict()           # visitante -> instantes dos pedidos que ainda estão na janela
        self._trava = threading.Lock()

    def tentar(self, visitante: str):
        """(True, 0) se o pedido pode seguir; (False, segundos até poder de novo) se a cota acabou. `maximo` 0 ou menos desliga o limite."""
        if self.maximo <= 0:
            return True, 0.0
        agora = self.relogio()
        with self._trava:
            instantes = self._pedidos.get(visitante)
            if instantes is None:
                self._podar(agora)              # antes de o novo entrar, para abrir o lugar dele (e não tirá-lo da tabela sem querer)
                instantes = self._pedidos[visitante] = deque()
            else:
                self._pedidos.move_to_end(visitante)
            while instantes and agora - instantes[0] >= self.janela:
                instantes.popleft()
            if len(instantes) >= self.maximo:
                return False, instantes[0] + self.janela - agora
            instantes.append(agora)
            return True, 0.0

    def _podar(self, agora):
        """Chamada antes de entrar um visitante novo: sem isto a tabela cresceria para sempre. Com a tabela no teto, tira os que já não têm pedido na janela e, se ainda for
        preciso, os mais antigos (que ganham a cota de volta se reaparecerem: é o preço de a memória ter um fim)."""
        if len(self._pedidos) < self.max_visitantes:
            return
        for visitante in [v for v, q in self._pedidos.items() if not q or agora - q[-1] >= self.janela]:
            del self._pedidos[visitante]
        while len(self._pedidos) >= self.max_visitantes:
            self._pedidos.popitem(last=False)

    def visitantes(self) -> int:
        return len(self._pedidos)


_SAL = os.urandom(16)           # muda a cada reinício: o mesmo IP vira outra identificação depois de um reinício


def visitante_do_pedido(cabecalhos, endereco_direto: str, sal: bytes = _SAL) -> str:
    """Quem fez o pedido, como um código curto e irreversível (o IP nunca fica guardado). Atrás do proxy do Render o endereço direto é o do proxy; o do visitante vem num cabeçalho.

    Prefere `cf-connecting-ip` (o Cloudflare que o Render usa na frente o escreve e sobrescreve o que o visitante mandar); sem ele, o primeiro de `x-forwarded-for`; sem os dois,
    o endereço direto (testes e uso local). Um visitante que escreva esses cabeçalhos por conta própria só consegue trocar a própria identificação, o que o limite já não impede."""
    ip = (cabecalhos.get("cf-connecting-ip") or "").strip()
    if not ip:
        ip = (cabecalhos.get("x-forwarded-for") or "").split(",")[0].strip()
    ip = (ip or endereco_direto or "desconhecido")[:64]
    return hashlib.blake2b(ip.encode("utf-8"), key=sal, digest_size=8).hexdigest()


def segundos_para_esperar(espera: float) -> str:
    """Valor do cabeçalho `Retry-After`: segundos inteiros, no mínimo 1."""
    return str(max(1, math.ceil(espera)))


def limite_do_ambiente(nome: str, padrao: int) -> int:
    """O limite por minuto, que se pode mudar no Render sem mexer no código (a variável de ambiente `nome`); 0 desliga; valor ilegível vale o padrão."""
    try:
        return int(os.environ.get(nome, padrao))
    except ValueError:
        return padrao
