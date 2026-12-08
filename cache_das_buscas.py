"""Guarda por alguns minutos a resposta de cada busca (`/comparar`), para a mesma busca repetida sair de graça (docs/seguranca_da_api.md).

Por que existe: a cota de pedidos (limite_de_pedidos.py) conta pedidos, não o custo de cada um. A busca de uma ou duas letras ("a") é a mais pesada que há (400 grupos,
cerca de 290 KB) e levava de 1,7 a 1,8 s no Render. Os preços só mudam uma vez por dia e o número de buscas pesadas diferentes é pequeno, então guardar o resultado
tira quase todo o custo dos pedidos repetidos.

O que guarda: só o que **não é de quem pediu**. O CEP, a UF e o texto digitado que a API devolve no começo da resposta NUNCA entram aqui (a resposta de uma pessoa não pode
sair para outra): quem guarda monta a parte da pessoa de novo a cada pedido. A chave é a busca já "limpa" (as palavras que valem, a UF e o `todos`): "Arroz", " arroz " e
"arroz arroz" são a mesma chave. Nada do pedido (nem o IP) fica na memória.

Quando vale: a entrada só vale enquanto o catálogo for o mesmo objeto da memória (quando a API baixa um catálogo novo, toda busca guardada com o antigo deixa de valer
sozinha: a comparação é por identidade, `is`) e por no máximo `validade` segundos. A tabela tem teto (`limite`; sai primeiro a que está há mais tempo sem uso).
"""
import threading
import time
from collections import OrderedDict

from busca import palavras_da_busca

VALIDADE_SEGUNDOS = 300     # 5 minutos: o catálogo só muda de hora em hora e os preços, uma vez por dia
LIMITE_DE_BUSCAS = 100      # cada resposta pesada tem uns 300 KB: no pior caso são 30 MB (a busca devolve no máximo 400 produtos)

_NADA = object()


def chave_da_busca(uf, item, todos):
    """O que decide o resultado de uma busca: a UF, as palavras que valem (sem acento, sem repetidas, na ordem: a primeira conta) e o `todos`."""
    return (uf, tuple(palavras_da_busca(item)), bool(todos))


class CacheDasBuscas:
    def __init__(self, validade=VALIDADE_SEGUNDOS, limite=LIMITE_DE_BUSCAS, relogio=time.monotonic):
        self.validade, self.limite, self._relogio = validade, limite, relogio
        self._guardado = OrderedDict()      # chave -> (quando, catálogo, valor); do que está há mais tempo sem uso para o mais recente
        self._calculando = {}               # chave -> [trava, quantos esperam ou calculam]: a mesma busca não é calculada duas vezes ao mesmo tempo
        self._trava = threading.Lock()      # protege as duas tabelas, por instantes (nunca durante uma conta)

    def _ler(self, chave, catalogo):
        with self._trava:
            entrada = self._guardado.get(chave)
            if entrada is None:
                return _NADA
            quando, catalogo_guardado, valor = entrada
            if catalogo_guardado is not catalogo or self._relogio() - quando >= self.validade:
                del self._guardado[chave]
                return _NADA
            self._guardado.move_to_end(chave)
            return valor

    def _guardar(self, chave, catalogo, valor):
        with self._trava:
            agora = self._relogio()
            for velha in [c for c, (quando, _, _) in self._guardado.items() if agora - quando >= self.validade]:
                del self._guardado[velha]       # o vencido sai (e, com ele, a referência a um catálogo antigo)
            self._guardado[chave] = (agora, catalogo, valor)
            self._guardado.move_to_end(chave)
            while len(self._guardado) > self.limite:
                self._guardado.popitem(last=False)

    def _entrar_na_fila(self, chave):
        with self._trava:
            fila = self._calculando.setdefault(chave, [threading.Lock(), 0])
            fila[1] += 1
            return fila[0]

    def _sair_da_fila(self, chave):
        with self._trava:
            fila = self._calculando[chave]
            fila[1] -= 1
            if fila[1] == 0:
                del self._calculando[chave]

    def obter(self, chave, catalogo, calcular):
        """(valor, veio_da_memoria). `calcular()` só roda se não houver uma resposta guardada e válida para `chave` NESTE `catalogo`; se ela falhar, nada é guardado.

        Várias pessoas pedindo a mesma busca ao mesmo tempo: uma calcula e as outras esperam e usam o resultado dela. Buscas diferentes não esperam umas pelas outras."""
        valor = self._ler(chave, catalogo)
        if valor is not _NADA:
            return valor, True
        trava = self._entrar_na_fila(chave)
        try:
            with trava:
                valor = self._ler(chave, catalogo)      # quem estava na minha frente pode ter acabado de calcular
                if valor is not _NADA:
                    return valor, True
                valor = calcular()
                self._guardar(chave, catalogo, valor)
                return valor, False
        finally:
            self._sair_da_fila(chave)

    def __len__(self):
        with self._trava:
            return len(self._guardado)
