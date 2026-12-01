"""
Motor FUNDEF (rotina separada do app principal).

Precatórios da complementação da União ao FUNDEF, pagos em 3 parcelas anuais e
sucessivas de 40%, 30% e 30% (EC 114/2021, art. 4º). Este pacote só LÊ os motores
existentes (motores/) e as bases (fontes.py); não altera nenhuma outra parte do app.
"""
from fundef.motor import (ANO_MINIMO, ESFERA, PERCENTUAIS, calcular_fundef,  # noqa: F401
                          cronograma, regra_fundef)
