"""
Conferência da leitura dos valores em R$ (digitados, colados e na tabela de pagamentos).

Executar na raiz do repositório:  python conferencia_valores.py
"""
import math
from datetime import date

import pandas as pd

from fontes import para_numero
from importacao import importar_texto
from validacao import validar_pagamentos
from valores import para_valor

NAN = float("nan")

VALORES = {
    "150.000": 150000, "150000": 150000, "150.000,00": 150000, "R$ 150.000": 150000, "R$\xa012.500,00": 12500,
    "1.234.567": 1234567, "1.234.567,89": 1234567.89, "1,234,567.89": 1234567.89, "1,234.56": 1234.56,
    "871,04": 871.04, "871.04": 871.04, "871,4": 871.4, "0,00": 0, "0": 0, "0.125": 0.125, "1234.567": 1234.567,
    " 1 234,56 ": 1234.56, "-5,00": -5, "-R$ 1.000": -1000, "R$ -1.000": -1000, "100,": 100,
    # não dá para ler com segurança: a tela pede a correção
    "150,000": NAN, "1.23.456": NAN, "1.2345,67": NAN, "12,34,56": NAN, "1,5.000,00": NAN,
    "abc": NAN, "": NAN, "10%": NAN, "nan": NAN, "1e5": NAN, "10/05/2024": NAN,
}
# Índices: a leitura de fontes.para_numero não pode mudar
INDICES = {"1.007": 1.007, "1,0078": 1.0078, "1.97%": 1.97, "3,331881735": 3.331881735}

CABECALHO = "Data de Pagamento\tQuitado\tAgência\tValor Original\tValor Depositado\n"
COLAGENS = {
    CABECALHO + "10/05/2024\tNão\t1234\tR$ 99.000,00\tR$ 12.500": 12500,
    CABECALHO + "10/05/2024\tNão\t1234\tR$ 99.000,00\t12.500,00": 12500,
    CABECALHO + "10/05/2024\tNão\t1234\tR$ 99.000,00\t12500": 12500,
    "10/05/2024 Não 1234 56.789-0 R$ 99.000 R$ 12.500": 12500,
    "10/05/2024 Não 1234 56.789-0 99.000,00 12.500,00": 12500,
    "10/05/2024 Não 1234 56.789-0 12500,00": 12500,
    "10/05/2024 Não 1234 56.789-0 R$ 12.500,00": 12500,
}


def _igual(a, b):
    return (math.isnan(a) and math.isnan(b)) or a == b


def rodar():
    falhas = []

    def confere(nome, obtido, esperado):
        if not _igual(obtido, float(esperado)):
            falhas.append(f"{nome}: leu {obtido}, esperado {esperado}")

    for texto, esperado in VALORES.items():
        confere(f"valor {texto!r}", para_valor(texto), esperado)
    for texto, esperado in INDICES.items():
        confere(f"índice {texto!r}", para_numero(texto), esperado)
    for texto, esperado in COLAGENS.items():
        df, _ = importar_texto(texto)
        confere(f"colagem {texto!r}", df["Valor Depositado"].iloc[0], esperado)

    # tabela de pagamentos: linha vazia é ignorada; valor em branco ou ilegível gera erro
    d = pd.Timestamp("2024-05-10")
    tabela = pd.DataFrame({"Data de Pagamento": [d, d, d, None],
                           "Valor Depositado": ["R$ 12.500", "", "150,000", ""]})
    pags, erros = validar_pagamentos(tabela, pd.Timestamp("2023-04-01"), pd.Timestamp("2024-12-01"),
                                     date(2024, 12, 31))
    confere("tabela, pagamento 1", pags["Valor_Depositado"].iloc[0], 12500)
    if len(pags) != 3 or len(erros) != 2 or "em branco" not in erros[0] or "não reconhecido" not in erros[1]:
        falhas.append(f"tabela: {len(pags)} linhas, erros {erros}")

    print("\n".join(falhas) or f"TODOS OS {len(VALORES) + len(INDICES) + len(COLAGENS) + 1} CASOS CONFEREM")
    return not falhas


if __name__ == "__main__":
    raise SystemExit(0 if rodar() else 1)
