"""Testes da equivalência de presunto, queijos mussarela e prato, bacon, carne moída e frango (as seis famílias da "oitava leva" de equivalencia.py), sem rede e sem banco.

Rodar com:  python tests/test_equivalencia_frios.py

Como o hortifrúti e os cortes de carne, estas famílias olham também a UNIDADE que o banco guarda ("kg": o preço é por quilo, qualquer que seja o peso do nome, que é o da porção;
"un": por pacote). Por isso cada nome vem com a unidade: (nome, unidade). Os nomes são REAIS, da coleta de 26/11/2026 e do catálogo de 01/12/2026 (Apoio, Atacadão, Supernosso e
Super ABC); os poucos que não existiam naqueles dias, e foram escritos para exercitar uma regra, estão marcados "adaptado".

O que estas famílias garantem: o preço por quilo vale "1 kg" e o embalado vale o peso do nome; a marca não conta; a forma (peça, fatiado, cubos...), o estado (congelado), o tempero e a
faixa de qualidade (pelo que o nome diz) contam; o que o nome não deixa classificar (peso, outro produto com o mesmo nome) fica sem chave.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import equivalencia as eq  # noqa: E402

ok, erros = 0, []
KG, UN = "kg", "un"


def confere(condicao, texto):
    global ok
    if condicao:
        ok += 1
    else:
        erros.append(texto)


def chave(item):
    nome, unidade = item
    r = eq.equivalencia(nome, unidade=unidade)
    return r.chave if r else None


def rotulo(item):
    nome, unidade = item
    r = eq.equivalencia(nome, unidade=unidade)
    return r.rotulo if r else None


def juntam(*itens):
    chaves = [chave(i) for i in itens]
    confere(chaves[0] is not None and all(c == chaves[0] for c in chaves), f"deveriam ser equivalentes: {itens}  ->  {chaves}")


def separam(a, b):
    ca, cb = chave(a), chave(b)
    confere(ca is not None and cb is not None and ca != cb, f"deveriam ser reconhecidos e diferentes: {a} -> {ca} | {b} -> {cb}")


def fora(item):
    confere(chave(item) is None, f"deveria ficar sem chave: {item} -> {chave(item)}")


def da_familia(item, familia):
    c = chave(item)
    confere(bool(c) and c.startswith(familia + "|"), f"deveria ser da família {familia}: {item} -> {c}")


# ============================== presunto ==============================
juntam(("Presunto Cozido Perdigão Sem capa gord Preço por quilo na peça", KG), ("Presunto Cozido Sem Capa De Gordura Perdigão 1Kg", KG), ("Presunto Rezende Coz S/G Peca 1Kg", KG),
       ("Presunto Cozido Magro Peça Oval Seara 4kg", KG), ("Presunto Cozido Sadia Sem capa gord Preço por quilo na peça", KG))        # o magro vale sem capa de gordura
juntam(("Presunto Cozido Nobre Preço por quilo na peça", KG), ("Presunto Cozido Pif Paf Peça 500g", KG), ("Presunto Seara Coz Peca 1Kg", KG), ("Presunto Sadia Cozido Kg", KG),
       ("Presunto Rezende Embalagem 300g", KG), ("Presunto Perdigão Cozido Fracionado 300g", KG))                                      # sem a forma no nome, o por quilo é a peça
juntam(("Presunto cozido fatiado Perdigão 200g", UN), ("Presunto Cozido Perdigão Fatiado 200g", UN), ("Presunto cozido fatiado Sadia Soltíssimo 200g", UN))
juntam(("Presunto Fatiado Sadia 180g", UN), ("Presunto Cozido Fatiado Sadia 180G", UN), ("Presunto Fatiado Seara 180g", UN), ("Presunto Fatiado 180g", UN))       # sem "cozido", o presunto é o cozido
juntam(("Presunto Cru Fatiado Italiano Ceratti 100g", UN), ("Presunto Italiano Villani Cru Fatiado 100 g", UN))
juntam(("Presunto de Parma Italiano Vito Balducci Premium Fatiado 100 g", UN), ("Presunto parma fatiado Sadia Speciale 100g", UN))                              # parma premium
separam(("Presunto Cozido Pif Paf Peça 500g", KG), ("Presunto Cozido Perdigão Sem capa gord Preço por quilo na peça", KG))                       # a capa de gordura muda o preço
separam(("Presunto Pamplona Fatiado 500g", UN), ("Presunto Cozido Pif Paf Peça 500g", UN))                                                        # adaptado: o 2º, embalado de peça
separam(("Presunto Fatiado Sadia 180g", UN), ("Presunto Cozido Perdigão Fatiado 200g", UN))                                                       # o tamanho conta
separam(("Presunto Rezende 300g Ralado", KG), ("Presunto Rezende Embalagem 300g", KG))                                                             # o ralado é outra forma
separam(("Presunto Cru Fatiado Italiano Ceratti 100g", UN), ("Presunto parma fatiado Sadia Speciale 100g", UN))                                    # cru, parma e serrano não se misturam
separam(("Presunto Cru Fatiado Italiano Ceratti 100g", UN), ("Presunto Serrano Espanhol Casa Basca Fatiado 100g", UN))
separam(("Presunto Cru Italiano Vito Balducci 100 g", UN), ("Presunto Cru Fatiado Italiano Ceratti 100g", UN))                                    # sem a palavra "fatiado", a forma não se sabe
separam(("Presunto cozido fatiado Perdigão 200g", UN), ("Presunto Fatiado Defumado Perdigão 200g", UN))                                            # adaptado: o defumado
separam(("Presunto Cru Fatiado Italiano Ceratti 100g", UN), ("Presunto Cru Fatiado Gourmet Seara 100g", UN))                                       # adaptado: o premium
separam(("Presunto Pamplona Fatiado 500g", UN), ("Presunto Cozido Pif Paf Peça 500g", KG))                                                        # embalado de 500 g e por quilo nunca se juntam
fora(("Presunto Cozido Fatiado Perdigão", UN))                                                                                                     # adaptado: sem peso e sem ser por quilo
fora(("Presunto Cozido Fatiado Perdigão 2 Unidades 400g", UN))                                                                                     # adaptado: multipacote
fora(("Presunto e Queijo Fatiado Sadia 150g", UN))                                                                                                 # adaptado: dois produtos
confere(rotulo(("Presunto Cozido Sem Capa De Gordura Perdigão 1Kg", KG)) == "Presunto cozido sem capa de gordura em peça, 1 kg", f"rótulo: {rotulo(('Presunto Cozido Sem Capa De Gordura Perdigão 1Kg', KG))}")
confere(rotulo(("Presunto cozido fatiado Perdigão 200g", UN)) == "Presunto cozido fatiado, 200 g", "rótulo do fatiado")
confere(rotulo(("Presunto parma fatiado Sadia Speciale 100g", UN)) == "Presunto de parma fatiado premium, 100 g", "rótulo do parma")
confere(rotulo(("Presunto Serrano Espanhol Casa Basca Fatiado 100g", UN)) == "Presunto serrano fatiado, 100 g", "rótulo do serrano")
confere(rotulo(("Presunto Rezende 300g Ralado", KG)) == "Presunto cozido ralado, 1 kg", "rótulo do ralado")

# ============================== queijo mussarela ==============================
juntam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Queijo Mussarela Porto Alegre F4 Preço por quilo na peça", KG), ("Muçarela Tradicional Porto Alegre Peça 1Kg", KG),
       ("Queijo Mussarela Président 1Kg", KG), ("Queijo Muçarela Mutumilk Peça 4 Kg", KG), ("Queijo Muçarela Pedaço Embalagem 300g", KG), ("Mussarela Cambuiense Barra 1Kg", KG),
       ("Muçarela Lanche Tirolez 400g", KG), ("Queijo Mussarela Mutumilk Kg Ped", KG))
juntam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Muçarela Fatiado Porto Alegre 150 G", UN), ("Muçarela Apreço Fatiada 150g", UN), ("Queijo Muçarela President 150g Fatiada", UN),
       ("Queijo Mussarela Camponesa Fatiado 150g", UN), ("Muçarela Supernosso fatiada 150g", UN), ("Queijo Mussarela Fatiada Tradicional Porto Alegre 150g", UN))
juntam(("Queijo Mussarela Fatiado Président 300g", UN), ("Queijo Mussarela Fatias Abc 300g", UN), ("Queijo Mussarela Galbani Fatiado 300g", UN), ("Queijo Mussarela Fatiado Itambé 300g", UN))
juntam(("Queijo Mussarela Zero Lactose Porto Alegre Fatiado 150g", UN), ("MUCARELA ITAMBE 150G-FAT ZERO LACT", UN), ("Queijo Muçarela Zero Lactose Porto Alegre Fatiado 150 G", UN))
juntam(("Queijo Mussarela Light Porto Alegre Fatiado 150g", UN), ("Queijo Muçarela Light Fatiado Porto Alegre 150 G", UN))
separam(("Queijo Mussarela Light Itambé 150g", UN), ("Queijo Mussarela Light Porto Alegre Fatiado 150g", UN))                                    # sem a palavra "fatiado", a forma não se sabe: na dúvida, não junta
juntam(("Queijo Muçarela Itambé 1kg Fatiado", UN), ("Queijo Mussarela Itambé Fatiado 1kg", UN), ("Queijo Muçarela Fatiado 300g", KG))                  # o pacote fatiado de 1 kg e o fatiado por quilo valem o mesmo
juntam(("Mucarela Paranaiba Tranca 1Kg", KG), ("Queijo Muçarela Cooperita Tranca Emabalagem 500g", KG))
juntam(("Queijo Mussarela De Búfala Lanche Bom Destino 1Kg", KG), ("Queijo Mussarela De Búfala Manta Bom Destino 400g", KG))
separam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Queijo Muçarela Fatiado 300g", KG))                                                        # a peça e o fatiado
separam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Queijo Muçarela Palito Sibele 400 G", KG))                                                 # a peça e o palito
separam(("Mucarela Paranaiba Tranca 1Kg", KG), ("Mussarela Paranaiba Palito Cond 1Kg", KG))                                                       # a trança e o palito (e o temperado)
separam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Mucarela Paranaiba Tranca 1Kg", KG))
separam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Mussarela Zero Lactose Porto Alegre Fatiado 150g", UN))                          # o zero lactose
separam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Mussarela Light Itambé 150g", UN))                                                  # o light
separam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Mussarela de Búfala Fatiado e Interfolhado Bom Destino 150g", UN))                # a búfala é outro queijo
separam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Queijo Mussarela De Búfala Lanche Bom Destino 1Kg", KG))
separam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Mussarela Fatiado Itambé 300g", UN))                                               # o tamanho conta
separam(("Queijo Mussarela Président Stick 150g", UN), ("Queijo Mussarela Itambé Fatiado 150g", UN))                                               # o palito e o fatiado
separam(("Queijo Mussarela Bolinha Scala 340g", UN), ("Queijo Mussarela Porto Alegre 500g Fracionado", UN))                                        # as bolinhas e o pedaço
separam(("Queijo Mussarela Itambé Fatiado 150g", UN), ("Queijo Muçarela Supernosso Peça 1Kg", KG))                                                # o embalado e o por quilo
separam(("Queijo Muçarela Supernosso Peça 1Kg", KG), ("Queijo Mussarela Defumada Peça 1Kg", KG))                                                  # adaptado: o defumado
fora(("Queijo Mussarela Alegrete Recheado C/ Requeijão 1Kg", KG))                                                                                  # o recheado é outro produto
fora(("Queijo Mussarela Fatiado Président", UN))                                                                                                   # sem peso
fora(("Queijo Mussarela Ralada Qualquer 100g", UN))                                                                                                # adaptado: ralada
fora(("Queijo Mussarela Vegano de Castanha 150g", UN))                                                                                             # adaptado: vegano
fora(("Queijo Mussarela Fatiado Itambé 2 Unidades 300g", UN))                                                                                      # adaptado: multipacote
fora(("Queijo Mussarela e Prato Fatiado Qualquer 150g", UN))                                                                                       # adaptado: os dois queijos
da_familia(("Queijo Mussarela Itambé Fatiado 150g", UN), "queijo_mussarela")
confere(rotulo(("Queijo Mussarela Itambé Fatiado 150g", UN)) == "Queijo mussarela fatiado, 150 g", "rótulo do fatiado")
confere(rotulo(("Queijo Muçarela Supernosso Peça 1Kg", KG)) == "Queijo mussarela em peça, 1 kg", "rótulo da peça")
confere(rotulo(("Queijo Mussarela Zero Lactose Porto Alegre Fatiado 150g", UN)) == "Queijo mussarela fatiado zero lactose, 150 g", "rótulo do zero lactose")
confere(rotulo(("Queijo Mussarela Light Itambé 150g", UN)) == "Queijo mussarela light, 150 g", "rótulo do light")
confere(rotulo(("Queijo Mussarela De Búfala Lanche Bom Destino 1Kg", KG)) == "Queijo mussarela em peça de búfala, 1 kg", "rótulo da búfala")
confere(rotulo(("Mucarela Paranaiba Tranca 1Kg", KG)) == "Queijo mussarela trança, 1 kg", "rótulo da trança")
confere(rotulo(("Queijo Mussarela Président Stick 150g", UN)) == "Queijo mussarela palito, 150 g", "rótulo do palito")
confere(rotulo(("Queijo Mussarela Bolinha Scala 340g", UN)) == "Queijo mussarela em bolinhas, 340 g", "rótulo das bolinhas")
confere(rotulo(("Mussarela Paranaiba Palito Cond 1Kg", KG)) == "Queijo mussarela palito temperado, 1 kg", "rótulo do temperado")

# ============================== queijo prato ==============================
juntam(("Queijo Prato Porto Alegre Peça 1Kg", KG), ("Queijo Prato Gardingo Preço por quilo na peça", KG), ("Queijo Prato Peça 4kg", KG), ("Queijo Prato Lanche Serro 500g", KG),
       ("Queijo Prato (Coboco) Aviacao Fracao 1Kg", KG))
juntam(("Queijo Prato Fatiado Président 150g", UN), ("Queijo Prato Itambé Fatiado 150g", UN), ("Queijo Prato President 150g Fatiada", UN), ("Queijo Prato Porto Alegre 150g Fatiado", UN))
juntam(("Queijo Prato Fatiado Itambé 300g", UN), ("Queijo Prato Fatias Abc 300g", UN), ("Queijo Prato Fatiado Président 300g", UN))
juntam(("Queijo Prato Maturado Président Gran Reserva 150g", UN), ("Queijo Prato President Gran Reserva 150g", UN))
separam(("Queijo Prato Fatiado Président 150g", UN), ("Queijo Prato Maturado Président Gran Reserva 150g", UN))                                 # o maturado
separam(("Queijo Prato Porto Alegre Peça 1Kg", KG), ("Queijo Prato Bola Tirolez 400g", KG))                                                       # a peça e a bola
separam(("Queijo Prato Bola Tirolez 400g", KG), ("Queijo Prato Cruzilia Esferico 140G", UN))                                                       # a bola, por quilo e embalada
separam(("Queijo Prato Fatiado Président 150g", UN), ("Queijo Prato Fatiado Président 300g", UN))
separam(("Queijo Prato Porto Alegre Peça 1Kg", KG), ("Queijo Prato Lanche Zero Lactose Verde Campo Lacfree 500g", KG))
separam(("Queijo Prato Fatiado Président 150g", UN), ("Queijo Mussarela Fatiado Président 150g", UN))                                             # o prato e a mussarela são queijos diferentes
fora(("Queijo Prato Processado Vigor Fatiado 2,24kg", UN))                                                                                         # o processado não é o queijo prato
confere(chave(("Queijo Processado Fatiado Prato Vigor 140g", UN)) is None, "o queijo processado sabor prato não é do queijo prato")
confere(chave(("Queijo Fatiado Sabor Prato Polenghi 170g", KG)) is None, "o queijo fatiado sabor prato não é do queijo prato")
da_familia(("Queijo Prato Itambé Fatiado 150g", UN), "queijo_prato")
confere(rotulo(("Queijo Prato Porto Alegre Peça 1Kg", KG)) == "Queijo prato em peça, 1 kg", "rótulo da peça do prato")
confere(rotulo(("Queijo Prato Maturado Président Gran Reserva 150g", UN)) == "Queijo prato maturado, 150 g", "rótulo do maturado")
confere(rotulo(("Queijo Prato Bola Tirolez 400g", KG)) == "Queijo prato em bola, 1 kg", "rótulo da bola")

# ============================== bacon ==============================
juntam(("Bacon Seara Manta Peca 1Kg", KG), ("Bacon Seara Pedaço 1kg", KG), ("Bacon Perdigão 1Kg", KG), ("Bacon Inteiro Defumado Sadia 500g", KG), ("Bacon Defumado Seara Preço por quilo na peça", KG),
       ("Bacon Manta Rezende 500g", KG), ("Bacon Cozinha Premiada Manta 3 Kg", KG), ("Bacon Sadia Embalagem 500g", KG), ("Bacon Fracionado Embalagem Cozinha Premiada 300g", KG))
juntam(("Bacon em fatias 250g Perdigão", UN), ("Bacon Defumado Fatiado 250g Perdigão", UN), ("Bacon Perdigão Defumado e Fatiado 250g", UN), ("Bacon em fatias 250g Sadia Na Receita", UN))
juntam(("Bacon Sadia Fatiado 750g", UN), ("Bacon Em Fatias Sadia Na Receita 750G", UN))
juntam(("Bacon Tropeira em Cubos 200g", UN), ("Bacon Cubos Tropeira 200g", UN), ("Bacon em Cubos Saudali 200g", UN))
juntam(("Bacon Cozinha Premiada 1kg Cubos", UN), ("Bacon de Cubos  Adeel 1Kg", UN), ("Bacon em Cubos Saudali 1kg", UN))
juntam(("Bacon Goumert Fatiado Seara 250 G", UN), ("Bacon fatias Seara Gourmet 250g", UN))                                                       # o premium escrito de dois jeitos
separam(("Bacon Seara Manta Peca 1Kg", KG), ("Bacon Sadia Fatiado 750g", UN))                                                                     # a manta e o fatiado
separam(("Bacon em fatias 250g Perdigão", UN), ("Bacon Perdigao 400g Cubos", UN))                                                                  # o fatiado e os cubos
separam(("Bacon em fatias 250g Perdigão", UN), ("Bacon Goumert Fatiado Seara 250 G", UN))                                                          # o premium nunca se junta com o comum
separam(("Bacon Fatiado Frimesa Congelado 1kg", UN), ("Bacon Sadia Fatiado 750g", UN))                                                            # adaptado: o congelado
separam(("Bacon em Cubos Frimesa Congelado 1kg", UN), ("Bacon em Cubos Saudali 1kg", UN))                                                         # o congelado
separam(("Bacon Seara Manta Peca 1Kg", KG), ("Bacon Pernil Tropeira Pedaço Bandeja 300g", KG))                                                   # o bacon de pernil
separam(("Bacon Seara Manta Peca 1Kg", KG), ("Bacon Extra Paleta Pif Paf Defumado Preço por quilo na peça", KG))                                 # o bacon de paleta
separam(("Bacon Paleta Premiada 250g", UN), ("Bacon em fatias 250g Perdigão", UN))
separam(("Bacon Seara Manta Peca 1Kg", KG), ("Bacon Seara Manta Temperado Pimenta 1Kg", KG))                                                     # adaptado: o temperado
separam(("Bacon em fatias 250g Perdigão", UN), ("Bacon Sadia Fatiado 750g", UN))                                                                  # o tamanho conta
fora(("Bacon Seara", UN))                                                                                                                          # adaptado: sem peso e sem ser por quilo
fora(("Bacon em Pó Yoki 100g", UN))                                                                                                                # adaptado: o tempero em pó
confere(chave(("Farofa de Mandioca Yoki Bacon 200g", UN)) is None or not chave(("Farofa de Mandioca Yoki Bacon 200g", UN)).startswith("bacon|"), "a farofa de bacon não é do bacon")
confere(rotulo(("Bacon Seara Manta Peca 1Kg", KG)) == "Bacon em peça, 1 kg", "rótulo da manta")
confere(rotulo(("Bacon Pernil Tropeira Pedaço Bandeja 300g", KG)) == "Bacon de pernil em peça, 1 kg", "rótulo do pernil")
confere(rotulo(("Bacon Goumert Fatiado Seara 250 G", UN)) == "Bacon fatiado premium, 250 g", "rótulo do premium")
confere(rotulo(("Bacon em Cubos Frimesa Congelado 1kg", UN)) == "Bacon em cubos congelado, 1 kg", "rótulo do congelado")
da_familia(("Bacon Seara Manta Peca 1Kg", KG), "bacon")

# ============================== carne moída ==============================
juntam(("Carne Moída Congelado Bovina Friboi 500g", UN), ("Carne Bovina Moída Friboi Congelada 500g", UN), ("Carne Bovina Moída Tudbom Congelada 500g", UN), ("Carne Moída Tudbom Congelada 500g", UN))
separam(("Carne Moída Tudbom Congelada 500g", UN), ("Carne Bovina Moída 450g", UN))                                                              # o congelado e o fresco, de pesos diferentes
separam(("Carne Moída Tudbom Congelada 500g", UN), ("Carne Moída Suína Pamplona Congelada 500g", UN))                                             # a bovina e a suína
separam(("Carne Moída Suína Pamplona Congelada 500g", UN), ("Carne Moída Suína Apreço Resfriada 450g", UN))
separam(("Carne Bovina Moída 450g", UN), ("Carne Bovina Moída Resfriada 500g", UN))                                                               # adaptado: o peso
separam(("Carne Bovina Moída Resfriada 500g", UN), ("Carne Bovina Moída Congelada 500g", UN))                                                     # adaptado: o estado
separam(("Carne Bovina Moída Congelada 500g", UN), ("Carne Bovina Moída de Patinho Congelada 500g", UN))                                          # adaptado: o patinho
separam(("Carne Bovina Moída Congelada 500g", UN), ("Carne Bovina Moída Angus Congelada 500g", UN))                                               # adaptado: o premium
juntam(("Carne Bovina Moída Resfriada Bandeja 1kg", UN), ("Carne Bovina Moída Resfriada 1Kg", KG))                                               # adaptado: o por quilo e a bandeja de 1 kg
fora(("Carne Moída com Purê de Batata e Arroz com Brócolis 300g", UN))                                                                             # o prato pronto
fora(("Carne Moída Tudbom Congelada", UN))                                                                                                         # adaptado: sem peso
confere(chave(("Patinho Moído Supernosso 450g", UN)) is not None and chave(("Patinho Moído Supernosso 450g", UN)).startswith("carnes_a_peso|"), "o patinho moído segue na família dos cortes")
confere(rotulo(("Carne Moída Tudbom Congelada 500g", UN)) == "Carne moída bovina congelada, 500 g", "rótulo da bovina congelada")
confere(rotulo(("Carne Moída Suína Apreço Resfriada 450g", UN)) == "Carne moída suína, 450 g", "rótulo da suína")
da_familia(("Carne Moída Tudbom Congelada 500g", UN), "carne_moida")

# ============================== frango ==============================
juntam(("Coxa Frango Sadia Congelado Pct 1kg", UN), ("Coxa Frango Bandeja Sadia 1Kg", UN), ("Coxa de Frango Seara Congelada IQF 1Kg", UN), ("Coxa de frango congelada Sadia 1kg", UN),
       ("Coxa De Frango Nat 1kg Iqf", KG))                                                                                                         # sem a palavra, o frango é congelado
juntam(("Filé de Peito de Frango Seara Congelado 1kg", UN), ("File Peito Frango Bandeja Sadia 1Kg", UN), ("Filé Peito Frango Sadia 1 Kg", UN), ("Filé De Peito De Frango Nat 1kg Iqf", KG),
       ("Filé De Peito Frango In Natura Congelado 2 Kg", KG))
juntam(("Filé de Peito de Frango Congelado Sadia 800g", UN), ("Filé Peito Frango Perdigão 800g", UN), ("Filé de Peito de Frango IQF Perdigão Cong 800g", UN))
juntam(("Sobrecoxa de Frango Congelada Bandeja Sadia 1kg", UN), ("Sobrecoxa Frango Sadia 1 Kg", UN), ("Sobrecoxa De Frango Nat 1kg Iqf", UN), ("Sobrecoxa de Frango Seara Congelada 1kg", UN))
juntam(("Coxa E Sobrecoxa De Frango Congelada Com Dorso 1Kg", KG), ("Coxa com Sobrecoxa de Frango Aurora Cong Preço por quilo no pct", KG), ("Coxa E Sobrecoxa De Frango Congelado In Natura Embalagem 2 Kg", KG))
juntam(("Coxinha da Asa de Frango Sadia Congelada 1kg", UN), ("Coxinha Da Asa De Frango Nat 1kg Iqf", UN), ("Coxinha da Asa de Frango Seara Congelada 1kg", UN))
juntam(("Meio Da Asa de Frango Seara 1kg", UN), ("Meio da asa de frango tulipa congelada Sadia 1kg", UN), ("Meio Da Asa De Frango Nat 1kg Iqf", UN))
juntam(("Asa de Frango Sadia Congelada 1kg", UN), ("Asa De Frango Congelado In Natura 1.2 Kg", KG))
juntam(("Moela de Frango Seara Congelada 1kg", UN), ("Moela Frango Perdigão 1kg", UN), ("Moela de Frango Sadia Congelada 1kg", UN))
juntam(("Fígado De Frango Congelado 1Kg", KG), ("Fígado De Frango Congelado 1kg", KG), ("Fígado de Frango Perdigão Congelado 1kg", UN))
juntam(("Frango a Passarinho Congelado Sadia 1kg", UN), ("Frango À Passarinho Seara 1kg", UN), ("Frango A Passarinho Nat 1kg Iqf", UN))
juntam(("Frango Inteiro Seara Com Miúdos Congelado 2.5Kg", KG), ("Frango Inteiro Com Miúdos Seara 2,5k", KG))
juntam(("Frango Inteiro Caipira Congelado Nhô Bento 2.5Kg", KG), ("Frango Inteiro Caipira Nhô Bento 3 Kg", KG))
juntam(("Frango Caipira Congelado Nhô Bento Cortado 2Kg", KG), ("Frango Caipira Nhô Bento Cortado 2,500 Kg", KG))
juntam(("Coxas de Frango Sadia Congelado Assa Fácil 800g", UN), ("Coxa temperada Frango Fácil 800g Sadia", UN))                                      # a linha "Assa Fácil" é temperada
juntam(("Filezinho de Peito de Frango Seara Congelado 1kg", UN), ("Filezinho Sassami de Frango Congelado Sadia 1kg", UN), ("Filezinho de frango sassami Seara IQF 1kg", UN))
juntam(("Coxinha da Asa de Frango Perdigão Cong Nabrasa Most 800g", UN), ("Coxinha da Asa de Frango Aurora Congelada Temperada 800g", UN))
separam(("Coxa Frango Bandeja Sadia 1Kg", UN), ("Sobrecoxa Frango Sadia 1 Kg", UN))                                                               # coxa, sobrecoxa e os dois juntos são cortes diferentes
separam(("Coxa Frango Bandeja Sadia 1Kg", UN), ("Coxa E Sobrecoxa De Frango Congelada Com Dorso 1Kg", KG))
separam(("Sobrecoxa Frango Sadia 1 Kg", UN), ("Coxa E Sobrecoxa De Frango Congelada Com Dorso 1Kg", KG))
separam(("Asa de Frango Sadia Congelada 1kg", UN), ("Coxinha da Asa de Frango Sadia Congelada 1kg", UN))                                         # a asa, a coxinha da asa e o meio da asa
separam(("Asa de Frango Sadia Congelada 1kg", UN), ("Meio Da Asa de Frango Seara 1kg", UN))
separam(("Coxinha da Asa de Frango Sadia Congelada 1kg", UN), ("Meio Da Asa de Frango Seara 1kg", UN))
separam(("Filé de Peito de Frango Seara Congelado 1kg", UN), ("Peito De Frango Congelado In Natura 2Kg", KG))                                     # o filé e o peito com osso
separam(("Filé de Peito de Frango Seara Congelado 1kg", UN), ("Filezinho de Peito de Frango Seara Congelado 1kg", UN))                            # o filé e o filezinho (sassami)
separam(("Sobrecoxa De Frango Resfriada 1Kg", KG), ("Sobrecoxa de Frango Congelada Sadia 1kg", UN))                                              # o resfriado e o congelado nunca se juntam
separam(("Filé De Peito De Frango Resfriado 1Kg", KG), ("Filé De Peito Frango In Natura Congelado 2 Kg", KG))
separam(("Coxinha Da Asa De Frango Super Nosso Temperado Resfriada 1Kg", KG), ("Coxinha da Asa de Frango Congelada Temperada Seara Suculentíssimo 1kg", UN))
separam(("Coxa de Frango Sadia Congelada 1kg", UN), ("Coxa temperada Frango Fácil 1kg Sadia", UN))                                                  # adaptado: o temperado
separam(("Coxinha da Asa de Frango Sadia Congelada 1kg", UN), ("Coxinha da Asa de Frango Congelada Temperada Seara Suculentíssimo 1kg", UN))
separam(("Frango Inteiro Seara Com Miúdos Congelado 2.5Kg", KG), ("Frango Inteiro Caipira Congelado Nhô Bento 2.5Kg", KG))                         # o caipira
separam(("Frango Inteiro Seara Com Miúdos Congelado 2.5Kg", KG), ("Frango Congelado In Natura 3,5 Kg", KG))                                       # com e sem miúdos
separam(("Frango Congelado In Natura 3,5 Kg", KG), ("Frango Congelado Sadia Supreme Temperado Com Miúdos Sem Pele 1Kg", KG))
separam(("Sobrecoxa de Frango Congelada Bandeja Sadia 1kg", UN), ("Sobrecoxa de Frango Congelada Seara DaGranja 1kg", UN))                         # a linha premium (DaGranja)
separam(("Filé de Peito de Frango Seara Congelado 1kg", UN), ("Filé de Peito de Frango Congelado Orgânico Seara 600g", UN))                       # o orgânico (e o tamanho)
separam(("Filé de Peito de Frango Seara Congelado 1kg", UN), ("Filé de Peito de Frango Seara Congelado Sem Osso Sem Pele 1kg", UN))              # adaptado: sem osso e sem pele
separam(("Filé De Peito De Frango Resfriado 1Kg", KG), ("Filé De Peito De Frango Bife Resfriado 1Kg", KG))                                       # o filé e o filé em bifes
separam(("Filé De Peito De Frango Bife Resfriado 1Kg", KG), ("Filé De Peito De Frango Em Cubos Para Strogonoff 450g", KG))
separam(("Coxa de Frango Congelada Seara DaGranja 600g", UN), ("Coxa de Frango Seara Congelada 1kg", UN))                                         # o tamanho conta
separam(("Frango Inteiro Seara Congelado 20kg", UN), ("Frango Congelado In Natura 3,5 Kg", KG))                                                  # o pacote de 20 kg e o quilo
separam(("Frango Congelado Perdigão Chester Temperado Com Miúdos Azeite E Ervas Sem Pele 3.5Kg", KG), ("Frango Congelado Sadia Supreme Temperado Com Miúdos Sem Pele 3.5Kg", KG))   # o chester
fora(("Filé de Peito de Frango Pif Paf Desfiado Cozido e Temperado Congelado 400g", UN))                                                          # o pronto
fora(("Filé de Peito de Frango Cozido em Cubos Congelado Sadia na Receita 400g", UN))
fora(("Peito De Frango Nat Desfiado 400g", UN))
fora(("Filé Peito Frango Avivar Desf 400g", UN))                                                                                                   # "desf" é desfiado
fora(("Peito de Frango Cozido Desfiado em Conserva Vapza Caixa 400g", UN))
fora(("Filezinho Frango Empanado Seara 400g", UN))
fora(("Frango Defumado Seara Gourmet 1Kg", KG))
fora(("Sobrecoxa Frango Seara", UN))                                                                                                               # sem peso
fora(("Sobrecoxa Frango Sadia Em Bandeja Kg", UN))                                                                                                 # "Kg" sem número, e não é por quilo
fora(("Coxa de Frango Sadia Congelada 2 Unidades 1kg", UN))                                                                                         # adaptado: multipacote
for nome in ("Coxinha De Frango Super Nosso Coquetel 400g", "Empanado de frango Sadia Nuggets Pacote 275g", "Steak de Frango Perdigão 100g", "Nuggets Frango 700g Sadia", "Iscas de Frango Tradicional Empanado Crocante Seara 300g",
             "Peito de Peru Sadia 200g"):
    confere(chave((nome, UN)) is None, f"não é do frango, fica sem chave: {nome} -> {chave((nome, UN))}")
confere((chave(("Salsicha de Frango Seara 500g", UN)) or "").startswith("salsicha|"), "a salsicha de frango é da salsicha")
confere((chave(("Caldo Knorr Galinha 114g", UN)) or "").startswith("caldo|"), "o caldo de galinha é do caldo")
confere((chave(("Hambúrguer de Frango Perdigão 672g", UN)) or "").startswith("hamburguer|"), "o hambúrguer de frango é do hambúrguer")
confere((chave(("Linguiça de Frango Sadia 500g", UN)) or "").startswith("linguica|"), "a linguiça de frango é da linguiça")
da_familia(("Coxa Frango Bandeja Sadia 1Kg", UN), "frango")
confere(rotulo(("Coxa de frango congelada Sadia 1kg", UN)) == "Coxa de frango congelada, 1 kg", f"rótulo da coxa: {rotulo(('Coxa de frango congelada Sadia 1kg', UN))}")
confere(rotulo(("Sobrecoxa De Frango Resfriada 1Kg", KG)) == "Sobrecoxa de frango resfriada, 1 kg", "rótulo do resfriado")
confere(rotulo(("Filé De Peito De Frango Super Nosso Temperado Resfriado 1Kg", KG)) == "Filé de peito de frango resfriado temperado, 1 kg", "rótulo do filé temperado resfriado")
confere(rotulo(("Filé De Peito De Frango Bife Resfriado 1Kg", KG)) == "Filé de peito de frango em bifes resfriado, 1 kg", "rótulo do bife")
confere(rotulo(("Frango Inteiro Seara Com Miúdos Congelado 2.5Kg", KG)) == "Frango inteiro congelado com miúdos, 1 kg", "rótulo do inteiro")
confere(rotulo(("Frango Congelado Sadia Supreme Temperado Com Miúdos Sem Pele 1Kg", KG)) == "Frango inteiro congelado temperado sem pele com miúdos premium, 1 kg", "rótulo do premium")
confere(rotulo(("Filé de Peito de Frango Congelado Orgânico Seara 600g", UN)) == "Filé de peito de frango congelado orgânico, 600 g", "rótulo do orgânico")
confere(rotulo(("Frango Caipira Nhô Bento Cortado 2,500 Kg", KG)) == "Frango cortado congelado caipira, 1 kg", "rótulo do cortado caipira")
confere(rotulo(("Coxinha Da Asa De Frango Super Nosso Temperado Resfriada 1Kg", KG)) == "Coxinha da asa de frango resfriada temperada, 1 kg", "rótulo da coxinha da asa")
confere(rotulo(("Moela de Frango Seara Congelada 1kg", UN)) == "Moela de frango congelada, 1 kg", "rótulo da moela")

# ============================== cada palavra que as regras leem tem um caso (os nomes reais primeiro, "adaptado" quando o mercado não tem um) ==============================
# separam(a, b): a palavra de `b` muda o produto em relação a `a`. juntam: duas palavras diferentes que dizem a mesma coisa.
PRESUNTO = ("Presunto Fatiado Sadia 180g", UN)
separam(PRESUNTO, ("Presunto Ibérico Fatiado Sadia 180g", UN))                                                                                    # adaptado
separam(PRESUNTO, ("Presunto Prosciutto Fatiado Sadia 180g", UN))                                                                                  # adaptado
separam(PRESUNTO, ("Presunto de Peru Fatiado Sadia 180g", UN))                                                                                     # adaptado: não é o presunto de porco
separam(PRESUNTO, ("Presunto de Frango Fatiado Sadia 180g", UN))                                                                                   # adaptado
separam(("Presunto Prosciutto Fatiado Sadia 180g", UN), ("Presunto de Peru Fatiado Sadia 180g", UN))
separam(("Presunto Italiano Villani Cru Fatiado 100 g", UN), ("Presunto Fatiado Sadia 100g", UN))                                                # o cru e o cozido, com o mesmo tamanho (o 2º é adaptado)
juntam(("PRESUNTO CRU ITAL SEARA GOURMET 80G FAT", UN), ("Presunto Cru Fatiado Gourmet Seara 80g", UN))                                          # adaptado: "FAT" é fatiado
juntam(("Presunto Cozido Fracionado 300g", UN), ("Presunto Cozido Peça 300g", UN))                                                                # adaptado: a peça e o fracionado
separam(PRESUNTO, ("Presunto Cozido Peça 180g", UN))                                                                                               # adaptado
separam(PRESUNTO, ("Presunto Fatiado Premium Sadia 180g", UN))                                                                                     # adaptado
separam(PRESUNTO, ("Presunto Fatiado Artesanal Sadia 180g", UN))                                                                                   # adaptado
separam(PRESUNTO, ("Presunto Fatiado Gourmet Sadia 180g", UN))                                                                                     # adaptado
fora(("Presunto e Queijo Fatiado Sadia 150g", UN))
fora(("Presunto Vegano Fatiado Vida Veg 150g", UN))                                                                                                # adaptado
fora(("Presunto Vegetal Fatiado Vida Veg 150g", UN))                                                                                               # adaptado
juntam(("Presunto Cozido Sem Capa 1kg", KG), ("Presunto Cozido S/G 1kg", KG), ("Presunto Cozido Magro 1kg", KG))                                  # adaptado: as três formas de dizer "sem capa de gordura"

QUEIJO = ("Queijo Mussarela Fatiado Itambé 150g", UN)
confere(rotulo(("Queijo Mussarela de Búfala Bola Cereja Bom Destino Peso Líquido 380g Peso Drenado 160g", UN)) == "Queijo mussarela em bolinhas de búfala, 380 g", "a bola cereja são bolinhas, e não uma bola")
confere(rotulo(("Queijo Prato Cruzilia Esferico 140G", UN)) == "Queijo prato em bola, 140 g", "o esférico é a bola")
separam(QUEIJO, ("Queijo Mussarela Fatiado Itambé Sem Lactose 150g", UN))                                                                         # adaptado
separam(QUEIJO, ("Queijo Mussarela Fatiado Itambé Lacfree 150g", UN))                                                                             # adaptado
separam(QUEIJO, ("Queijo Mussarela Fatiado Maturado 150g", UN))                                                                                    # adaptado
separam(QUEIJO, ("Queijo Mussarela Fatiado Defumado 150g", UN))                                                                                    # adaptado
separam(QUEIJO, ("Queijo Mussarela Fatiado Temperado 150g", UN))                                                                                   # adaptado
separam(("Queijo Prato Peça 500g", UN), ("Queijo Prato Fatiado 500g", UN))                                                                         # adaptado: a peça embalada e o fatiado
juntam(("Queijo Prato Peça 500g", UN), ("Queijo Prato Pedaço 500g", UN), ("Queijo Prato Fracionado 500g", UN))                                   # adaptado: as três formas de dizer a peça embalada
fora(("Queijo Mussarela Vegano 150g", UN))                                                                                                         # adaptado
fora(("Queijo Mussarela Vegetal 150g", UN))                                                                                                        # adaptado
fora(("Queijo Mussarela Empanada 300g", UN))                                                                                                       # adaptado
fora(("Queijo Prato e Mussarela Fatiado 150g", UN))                                                                                                # adaptado
fora(("Queijo Mussarela e Prato Fatiado 150g", UN))                                                                                                # adaptado
fora(("Queijo Mucarela e Prato Fatiado 150g", UN))                                                                                                 # adaptado
fora(("Queijo Prato e Mucarela Fatiado 150g", UN))                                                                                                 # adaptado
fora(("Queijo Prato Fatiado Sabor Pimenta 150g", UN))                                                                                              # adaptado: o sabor (outro produto)

BACON = ("Bacon Perdigão Fatiado 250g", UN)
separam(("Bacon Perdigão Peça 400g", UN), ("Bacon Perdigão Fatiado 400g", UN))                                                                    # adaptado: a peça embalada e o fatiado
juntam(("Bacon Perdigão Peça 400g", UN), ("Bacon Perdigão Pedaço 400g", UN), ("Bacon Perdigão Manta 400g", UN))                                   # adaptado
separam(BACON, ("Bacon Perdigão Artesanal Fatiado 250g", UN))                                                                                      # adaptado
separam(BACON, ("Bacon Perdigão Fatiado Temperado 250g", UN))                                                                                      # adaptado
separam(BACON, ("Bacon Perdigão Fatiado Pimenta 250g", UN))                                                                                        # adaptado
fora(("Bacon Vegano Fatiado Vida Veg 150g", UN))                                                                                                   # adaptado
fora(("Bacon Vegetal Fatiado 150g", UN))                                                                                                           # adaptado
fora(("Bacon Bits Crocante 100g", UN))                                                                                                             # adaptado

CARNE = ("Carne Bovina Moída Congelada 500g", UN)
separam(CARNE, ("Carne Moída Porco Congelada 500g", UN))                                                                                           # adaptado: o porco é a suína
juntam(("Carne Moída Porco Congelada 500g", UN), ("Carne Moída Suína Congelada 500g", UN))                                                        # adaptado
separam(CARNE, ("Carne Moída de Frango Congelada 500g", UN))                                                                                       # adaptado
separam(CARNE, ("Carne Moída Mista Congelada 500g", UN))                                                                                           # adaptado
juntam(("Carne Moída Mista Congelada 500g", UN), ("Carne Moída Misto Congelada 500g", UN))                                                         # adaptado
for corte in ("Patinho", "Acém", "Coxão Mole", "Músculo", "Magra", "de Primeira", "de Segunda"):                                                  # adaptado: cada corte ou qualidade
    separam(CARNE, (f"Carne Bovina Moída {corte} Congelada 500g", UN))
for outro in ("Vegano", "Vegetal", "com Purê de Batata", "com Arroz", "com Legumes", "ao Molho"):
    fora((f"Carne Moída {outro} Congelada 500g", UN))                                                                                              # adaptado

FRANGO = ("Coxa de Frango Sadia Congelada 1kg", UN)
separam(FRANGO, ("Coxa de Frango Sadia Resf 1kg", UN))                                                                                             # adaptado: "Resf" é resfriada
juntam(("Coxa de Frango Sadia Resf 1kg", UN), ("Coxa de Frango Sadia Resfriada 1kg", UN))
separam(("Meio Da Asa de Frango Seara 1kg", UN), ("Meio Da Asa De Frango Com Barbecue Avivar 1 Kg", UN))                                         # o barbecue é tempero
separam(FRANGO, ("Coxa de Frango Sadia Na Brasa 1kg", UN))                                                                                         # adaptado: "na brasa" é temperada
separam(FRANGO, ("Coxa de Frango Sadia Sem Osso 1kg", UN))                                                                                         # adaptado
separam(FRANGO, ("Coxa de Frango Sadia Sem Pele 1kg", UN))                                                                                         # adaptado
separam(FRANGO, ("Coxa de Frango Sadia Gourmet 1kg", UN))                                                                                          # adaptado
separam(FRANGO, ("Coxa de Frango Sadia Artesanal 1kg", UN))                                                                                        # adaptado
separam(FRANGO, ("Coxa de Frango Sadia Bio 1kg", UN))                                                                                              # a linha Bio
separam(("Coração de Frango Congelado 1kg", UN), ("Moela de Frango Congelada 1kg", UN))                                                          # adaptado
separam(("Passarinho de Frango Congelado 1kg", UN), ("Moela de Frango Congelada 1kg", UN))                                                       # adaptado: o passarinho no começo do nome
juntam(("Passarinho de Frango Congelado 1kg", UN), ("Frango a Passarinho Congelado Sadia 1kg", UN))                                              # adaptado
separam(("Sassami de Frango Congelado 1kg", UN), ("Filé de Peito de Frango Congelado 1kg", UN))                                                  # adaptado
juntam(("Sassami de Frango Congelado 1kg", UN), ("Filezinho de Frango Congelado 1kg", UN))                                                        # adaptado
juntam(("Frango em Pedaços Congelado 1kg", UN), ("Frango Cortado Congelado 1kg", UN))                                                             # adaptado
fora(("Peito de Frango Cozido Pif Paf Cong Temp 400g", UN))                                                                                        # o cozido (nome real)
fora(("Peito de Frango em Conserva 400g", UN))                                                                                                     # adaptado
fora(("Filé de Peito de Frango em Cubos Sadia na Receita 400g", UN))                                                                               # adaptado
fora(("Frango Assado Pronto 1kg", UN))                                                                                                             # adaptado
fora(("Peito de Frango Grelhado 400g", UN))                                                                                                        # adaptado
fora(("Peito de Frango Recheado com Queijo 400g", UN))                                                                                             # adaptado
fora(("Peito de Frango Empanado 400g", UN))                                                                                                        # adaptado

# ============================== por quilo vale 1 kg, qualquer que seja o peso do nome ==============================
juntam(("Presunto Cozido Pif Paf Peça 500g", KG), ("Presunto Cozido Oval Rezende 300g", KG), ("Presunto Seara Coz Peca 1Kg", KG))
confere(eq.equivalencia("Bacon Perdigão 400g", unidade=KG).chave.endswith("|1000g") and eq.equivalencia("Bacon Perdigão 400g", unidade=UN).chave.endswith("|400g"), "por quilo vale 1000 g, e o embalado vale o peso do nome")
separam(("Bacon Perdigão 400g", KG), ("Bacon Perdigão 400g", UN))                                                                                    # o mesmo nome: um é preço do quilo, o outro do pacote

# ============================== a posição das famílias e o que não muda ==============================
ids = [f.id for f in eq.FAMILIAS]
confere(ids[-6:] == ["presunto", "queijo_mussarela", "queijo_prato", "bacon", "carne_moida", "frango"], f"as seis famílias novas são as últimas: {ids[-6:]}")
confere(ids.index("carnes_a_peso") < ids.index("presunto"), "os cortes de carne vêm antes (o patinho moído é dos cortes, e não da carne moída)")
confere(all(f.usa_unidade for f in eq.FAMILIAS if f.id in ids[-6:]), "as seis leem a unidade")
titulos = eq.familias_equivalentes()
confere(all(t in titulos for t in ("presunto", "queijo mussarela", "queijo prato", "bacon", "carne moída", "frango")), "os títulos aparecem na lista que o site mostra")
confere(not [n for n in ("Linguiça Calabresa Perdigão 800g", "Salsicha Hot Dog Sadia 500g") if not (eq.equivalencia(n, unidade=UN) or eq).chave.split("|")[0] in ("linguica", "salsicha")], "as famílias antigas seguem valendo")
confere((chave(("Queijo Parmesão Galbani 180g", UN)) or "").startswith("carnes_a_peso|") and (chave(("Queijo Minas Frescal Cambuiense 1Kg", KG)) or "").startswith("carnes_a_peso|"), "os queijos minas e parmesão seguem nos cortes")
confere((chave(("Queijo Ralado Parmesão Vigor 50g", UN)) or "").startswith("queijo_ralado|"), "o queijo ralado segue na família dele")
confere((chave(("Arroz Branco Camil Tipo 1 5kg", UN)) or "").startswith("arroz|"), "o arroz segue como antes")

if erros:
    print(f"{len(erros)} falha(s):\n  - " + "\n  - ".join(erros))
    sys.exit(1)
print(f"ok: {ok} verificações passaram")
