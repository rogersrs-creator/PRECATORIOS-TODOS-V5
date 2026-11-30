"""
Memória de cálculo MÊS A MÊS (Excel completo).

Só LEITURA: não altera nenhum critério de cálculo. Para cada mês, chama o próprio motor
(regra.atualizar_psj) do último pagamento (ou da data-base) até aquele mês, com o mesmo saldo
usado pela esteira. Por isso o valor de cada mês é o que o app calcularia se a data final fosse
aquele mês, e a linha do último mês bate com o relatório.
Nos meses com pagamento, o abatimento e o saldo vêm da própria tabela do relatório (df_final).
"""
import pandas as pd

from motores.base import selic_vence, var_selic

COLUNAS = [
    "Mês da variação", "Aplicado em", "Regra do mês", "Índice do mês %", "Juros do mês %",
    "Fator de correção acumulado", "Juros acumulados %", "SELIC acumulada %",
    "Principal", "Juros", "Selic", "Total",
    "Pagamento", "Valor depositado", "Abat. principal", "Abat. juros", "Abat. Selic",
    "Saldo principal", "Saldo juros", "Saldo Selic", "Saldo total",
]


def _mes(m):
    return m + pd.DateOffset(months=1)


def _regra_do_mes(regra, bases, m, m1, graca, inicio_comp):
    """Rótulo e taxas do mês m -> m1 (mesmas funções do relatório + comparação com a SELIC)."""
    fase, taxa_idx, taxa_jur = regra.classificar(m1, m, graca, bases)
    if getattr(regra, "compara_selic", True) and m >= inicio_comp \
            and selic_vence(bases, m, com_juros=(m >= graca)):
        return "SELIC (menor) – só principal → campo Selic", var_selic(bases, m, m1), 0.0
    return fase, taxa_idx, taxa_jur


def gerar_memoria_mensal(regra, df_final, principal, juros, selic, data_inicial, graca, data_final, bases):
    inicio_comp = max(regra.inicio_comparacao(graca), data_inicial)
    linhas_pag = df_final[df_final["ordem_pagamento"] != "FINAL"]
    pags = {}
    for _, r in linhas_pag.iterrows():
        pags.setdefault(pd.Timestamp(pd.to_datetime(r["data_pagamento"], format="%m/%Y")), []).append(r)

    p0, j0 = float(principal), float(juros)
    s0 = float(selic) if getattr(regra, "usa_selic", False) else 0.0
    ultimo = data_inicial
    linhas = [{"Mês da variação": f"{data_inicial:%m/%Y} (data-base)", "Aplicado em": "",
               "Regra do mês": "Valores da data-base", "Principal": p0, "Juros": j0, "Selic": s0,
               "Total": p0 + j0 + s0, "Saldo principal": p0, "Saldo juros": j0, "Saldo Selic": s0,
               "Saldo total": p0 + j0 + s0}]

    def linha_pagamentos(m1):
        nonlocal p0, j0, s0, ultimo
        for r in pags.get(m1, []):
            linhas.append({
                "Mês da variação": "", "Aplicado em": m1.strftime("%m/%Y"),
                "Regra do mês": f"Pagamento {r['ordem_pagamento']}",
                "Principal": float(r["valor_principal_proposta"]), "Juros": float(r["juros_proposta"]),
                "Selic": float(r["juros_selic_proposta"]), "Total": float(r["Total_data_pagto"]),
                "Pagamento": int(r["ordem_pagamento"]), "Valor depositado": float(r["Valor_Depositado"]),
                "Abat. principal": float(r["Per_Prin_Pagto"]), "Abat. juros": float(r["Per_Juros_Pagto"]),
                "Abat. Selic": float(r["Per_Selic_Pagto"]),
                "Saldo principal": float(r["Saldo_Principal"]), "Saldo juros": float(r["Saldo_Juros"]),
                "Saldo Selic": float(r["Saldo_Selic"]), "Saldo total": float(r["Saldo_Total"]),
            })
            p0, j0, s0 = float(r["Saldo_Principal"]), float(r["Saldo_Juros"]), float(r["Saldo_Selic"])
            ultimo = m1

    linha_pagamentos(data_inicial)          # pagamento no próprio mês da data-base
    m = data_inicial
    while m < data_final:
        m1 = _mes(m)
        p, j, s = regra.atualizar_psj(p0, j0, s0, ultimo, m1, graca, bases)
        fase, taxa_idx, taxa_jur = _regra_do_mes(regra, bases, m, m1, graca, inicio_comp)
        linhas.append({
            "Mês da variação": m.strftime("%m/%Y"), "Aplicado em": m1.strftime("%m/%Y"),
            "Regra do mês": fase, "Índice do mês %": taxa_idx, "Juros do mês %": taxa_jur,
            "Principal": p, "Juros": j, "Selic": s, "Total": p + j + s,
            "Saldo principal": p, "Saldo juros": j, "Saldo Selic": s, "Saldo total": p + j + s,
        })
        linha_pagamentos(m1)
        m = m1
    _acumulados(linhas)
    return pd.DataFrame(linhas, columns=COLUNAS)


def _acumulados(linhas):
    """
    Colunas acumuladas, RECOMEÇANDO na data-base e a cada pagamento:
      - Fator de correção acumulado = principal do mês ÷ saldo do principal no início do trecho
        (assim, saldo após o pagamento × fator = principal do mês);
      - Juros acumulados % = soma dos juros do mês no trecho;
      - SELIC acumulada %  = soma das SELIC do mês aplicadas no trecho.
    Só apresentação: usa os valores já calculados, não altera nada.
    """
    base_p, soma_j, soma_s = None, 0.0, 0.0
    for ln in linhas:
        if "Índice do mês %" not in ln:          # data-base ou pagamento: recomeça
            base_p, soma_j, soma_s = ln["Saldo principal"], 0.0, 0.0
            ln.update({"Fator de correção acumulado": 1.0, "Juros acumulados %": 0.0, "SELIC acumulada %": 0.0})
            continue
        soma_j += ln["Juros do mês %"] or 0.0
        if str(ln["Regra do mês"]).startswith("SELIC"):
            soma_s += ln["Índice do mês %"] or 0.0
        ln.update({"Fator de correção acumulado": ln["Principal"] / base_p if base_p else None,
                   "Juros acumulados %": soma_j, "SELIC acumulada %": soma_s})
