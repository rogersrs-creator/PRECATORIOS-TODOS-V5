"""
Conferência do motor FUNDEF com os casos já conferidos à mão.

Executar na raiz do repositório:  python -m fundef.conferencia_fundef
Usa os CSVs da pasta dados/ (bases até 09/2026). Diferença aceita: R$ 0,01 (a Secretaria trunca).
"""
import pandas as pd

from fontes import carregar_todas
from fundef import calcular_fundef
from motores import Bases

T = pd.Timestamp
TOL = 0.011


def _pags(*itens):
    return pd.DataFrame({"ordem_pagamento": range(1, len(itens) + 1),
                         "data_pagamento": [T(d) for d, _ in itens],
                         "Valor_Depositado": [v for _, v in itens]})


def _confere(nome, obtido, esperado, falhas):
    ok = abs(obtido - esperado) <= TOL
    print(f"  {'OK ' if ok else 'ERRO'} {nome}: {obtido:,.2f} (esperado {esperado:,.2f})")
    if not ok:
        falhas.append(nome)


def rodar():
    b, graca, _ = carregar_todas({})
    bases = Bases(*b)
    g = graca.set_index("ANO_PROPOSTA")
    falhas = []

    # 1) Exemplo hipotético proposta 2025 (planilha Fundef-proposta-2025-exemplo.xlsx, cenário B)
    print("1) Exemplo proposta 2025 (P 1.000.000,00 / J 250.000,00)")
    di, fg = g.loc[2025, "DATA_BASE_INICIAL_CALCULOS"], g.loc[2025, "FIM_PER_GRACA"]
    df, _ = calcular_fundef(2025, 1_000_000.00, 250_000.00, di, fg, T("2026-09-01"), bases,
                            _pags(("2025-03-01", 522_939.85), ("2026-03-01", 409_219.99)))
    _confere("1ª parcela 03/2025", df["Valor_Devido_Parcela"].iloc[0], 522_939.85, falhas)
    _confere("2ª parcela 03/2026", df["Valor_Devido_Parcela"].iloc[1], 409_219.99, falhas)
    _confere("3ª parcela em 09/2026", df["Valor_Devido_Parcela"].iloc[2], 420_950.68, falhas)

    # 2) Processo da proposta 2026 (planilha Fundef-processo-proposta-2026.xlsx)
    #    data-base 07/2023, P 273.591,00; SELIC administrativa 07/2023 -> 04/2025 lançada nos juros.
    print("2) Processo proposta 2026 (P 273.591,00; SELIC administrativa nos juros)")
    di, fg = g.loc[2026, "DATA_BASE_INICIAL_CALCULOS"], g.loc[2026, "FIM_PER_GRACA"]
    p0 = 273_591.00
    j0 = 326_476.14 - p0
    df, _ = calcular_fundef(2026, p0, j0, di, fg, T("2026-09-01"), bases,
                            _pags(("2026-03-01", 135_029.31)))
    _confere("valor integral 03/2026", df["Total_data_pagto"].iloc[0], 337_573.28, falhas)
    _confere("1ª parcela (40%)", df["Valor_Devido_Parcela"].iloc[0], 135_029.31, falhas)
    _confere("saldo em 09/2026", df["Saldo_Total"].iloc[-1], 206_700.89, falhas)

    # 3) Planilha do TRF "FUNDEF 2025 em 03/2026": 2ª parcela (30%) de C 2.329.286,13 / D 5.051.859,61,
    #    data-base 04/2024 -> 03/2026. O valor integral é C/0,3 e D/0,3; a 1ª parcela paga é 40% exata.
    print("3) Planilha FUNDEF 2025 em 03/2026 (2ª parcela)")
    di, fg = g.loc[2025, "DATA_BASE_INICIAL_CALCULOS"], g.loc[2025, "FIM_PER_GRACA"]
    p0, j0 = 2_329_286.13 / 0.3, 5_051_859.61 / 0.3
    d1, _ = calcular_fundef(2025, p0, j0, di, fg, T("2025-06-01"), bases)
    par1 = d1["Valor_Devido_Parcela"].iloc[-1]
    df, _ = calcular_fundef(2025, p0, j0, di, fg, T("2026-03-01"), bases, _pags(("2025-06-01", par1)))
    _confere("2ª parcela 03/2026", df["Valor_Devido_Parcela"].iloc[-1], 8_041_727.80, falhas)
    pr = df.iloc[-1]
    _confere("  principal (×0,5 do saldo)", 0.5 * pr["valor_principal_proposta"], 2_535_080.95, falhas)
    _confere("  juros (×0,5 do saldo)", 0.5 * (pr["juros_proposta"] + pr["juros_selic_proposta"]),
             5_506_646.85, falhas)

    print("\nResultado:", "TODOS OS CASOS CONFEREM" if not falhas else f"FALHAS: {falhas}")
    return not falhas


if __name__ == "__main__":
    raise SystemExit(0 if rodar() else 1)
