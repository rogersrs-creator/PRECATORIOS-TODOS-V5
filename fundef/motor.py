"""
Motor de cálculo dos precatórios do FUNDEF (complementação da União).

REGRAS (decididas em 30/11/2026 e conferidas em 01/12/2026)
-----------------------------------------------------------
Parcelamento – EC 114/2021, art. 4º: 40% no ano da proposta, 30% no ano seguinte e 30% no
terceiro ano. Res. CJF 983/2026, art. 48. As LDOs mandam aplicar aos parcelados as regras
gerais "no que couber" (LDO 2025, art. 37, § 4º; LDO 2026, art. 41, § 4º).

Atualização – regime geral da UNIÃO (motor Nacional do app, marco do IPCA em 09/2025),
com UM ÚNICO período de graça para o precatório inteiro, o da tabela GRACA da proposta
(em regra até 01/01 do ano seguinte à proposta):
  - 1ª parcela: paga na graça, só correção (IPCA-15 até 09/2025; depois IPCA);
  - 2ª e 3ª parcelas: correção + juros de 2% a.a. (0,1666% a.m.) a partir de janeiro do ano
    em que vence a 2ª parcela, isto é, do fim da graça ("cenário B");
  - os 2% incidem só sobre o principal corrigido (Prov. CNJ 207/2025, art. 2º, II);
  - mês a mês, quando a SELIC é menor, ela incide só sobre o principal e vai para o campo
    Selic (Prov. CNJ 207/2025, art. 2º, III) – comparação já feita pelo motor Nacional.

Valor de cada parcela = percentual × valor integral atualizado até o mês do pagamento.
Com amortização proporcional isso equivale a pagar 40% do saldo, depois 50% do saldo
(30/60) e, por fim, 100% do saldo (30/30). É assim que o motor calcula, o que também
acomoda depósitos que não batem exatamente com o devido.

Cálculos mensais (sem pro rata die), sem arredondamento intermediário.
"""
import pandas as pd

from motores import processar_esteira, regra_para

ESFERA = "Nacional"            # FUNDEF: precatórios da União
ANO_MINIMO = 2022              # primeira proposta após a EC 114/2021
PERCENTUAIS = (0.40, 0.30, 0.30)
FRACAO_DO_SALDO = (0.40, 0.50, 1.00)   # parcela k como fração do saldo antes dela


def regra_fundef(ano_proposta: int):
    """Motor Nacional que atualiza a proposta (o FUNDEF reaproveita o regime geral da União)."""
    if ano_proposta < ANO_MINIMO:
        return None
    return regra_para(ESFERA, ano_proposta)


def cronograma(ano_proposta: int, fim_graca: pd.Timestamp) -> pd.DataFrame:
    """Parcelas, percentuais, ano de vencimento e início dos juros de cada uma."""
    linhas = []
    for k, pct in enumerate(PERCENTUAIS, start=1):
        linhas.append({
            "Parcela": k,
            "Percentual": pct,
            "Ano de vencimento": ano_proposta + k - 1,
            "Juros 2% a.a.": ("não (paga na graça: só correção)" if k == 1
                              else f"desde {fim_graca:%m/%Y} (fim da graça)"),
        })
    return pd.DataFrame(linhas)


def calcular_fundef(ano_proposta, principal, juros, data_inicial, fim_graca, data_final, bases,
                    pagamentos=None, selic=0.0):
    """
    Calcula o precatório do FUNDEF.

    pagamentos: DataFrame com 'ordem_pagamento', 'data_pagamento' e 'Valor_Depositado'
                (um depósito por parcela, em ordem; no máximo 3). Pode ser vazio.
    selic:      campo Juros Selic (só nas propostas cujo motor usa esse campo, ex.: 2027).

    Retorna (tabela, avisos). A tabela é a da esteira do app acrescida de:
      Parcela_FUNDEF, Percentual_Parcela, Valor_Devido_Parcela, Diferenca_Deposito_Devido.
    Na linha FINAL, Parcela_FUNDEF é a próxima parcela a pagar e Valor_Devido_Parcela é quanto
    ela vale na data final (com o mesmo índice da esteira).
    """
    regra = regra_fundef(ano_proposta)
    if regra is None:
        raise ValueError(f"Não há motor FUNDEF para a proposta {ano_proposta} "
                         f"(propostas de {ANO_MINIMO} em diante, com motor Nacional).")

    if pagamentos is None:
        pagamentos = pd.DataFrame(columns=["ordem_pagamento", "data_pagamento", "Valor_Depositado"])
    pagamentos = pagamentos.copy()
    if len(pagamentos) > len(PERCENTUAIS):
        raise ValueError(f"O FUNDEF tem {len(PERCENTUAIS)} parcelas; foram informados "
                         f"{len(pagamentos)} pagamentos. Informe um depósito por parcela.")

    avisos = []
    datas = pd.to_datetime(pagamentos["data_pagamento"]) if len(pagamentos) else []
    for k, d in enumerate(datas, start=1):
        venc = ano_proposta + k - 1
        if d.year != venc:
            avisos.append(f"Parcela {k} paga em {d:%m/%Y}, fora do ano de vencimento ({venc}). "
                          "O motor calcula normalmente; confira se é o caso.")
        if k == 1 and d.replace(day=1) > fim_graca:
            avisos.append(f"A 1ª parcela foi paga após o fim da graça ({fim_graca:%m/%Y}): sobre ela "
                          "incidem os juros do regime geral a partir do fim da graça. Confira.")

    df = processar_esteira(regra, pagamentos, principal, juros, data_inicial, fim_graca,
                           data_final, bases, selic_inicial=selic)

    parcelas, pcts, devidos, difs = [], [], [], []
    n_pagas = 0
    for _, r in df.iterrows():
        final = r["ordem_pagamento"] == "FINAL"
        k = n_pagas + 1 if final else int(r["ordem_pagamento"])
        if k > len(PERCENTUAIS):          # todas pagas: nada mais a vencer
            parcelas.append("—"); pcts.append(0.0); devidos.append(0.0); difs.append(0.0)
            continue
        devido = FRACAO_DO_SALDO[k - 1] * float(r["Total_data_pagto"])
        parcelas.append(k)
        pcts.append(PERCENTUAIS[k - 1])
        devidos.append(devido)
        difs.append(0.0 if final else float(r["Valor_Depositado"]) - devido)
        if not final:
            n_pagas += 1
            if abs(difs[-1]) >= 0.01:
                avisos.append(f"Parcela {k} ({r['data_pagamento']}): depósito difere do devido em "
                              f"R$ {difs[-1]:,.2f}. A diferença fica no saldo (amortização proporcional)."
                              .replace(",", "X").replace(".", ",").replace("X", "."))

    pos = df.columns.get_loc("Total_data_pagto") + 1
    df.insert(pos, "Valor_Devido_Parcela", devidos)
    df.insert(pos, "Percentual_Parcela", pcts)
    df.insert(pos, "Parcela_FUNDEF", parcelas)
    df.insert(df.columns.get_loc("Valor_Depositado") + 1, "Diferenca_Deposito_Devido", difs)
    df.attrs["regra"] = f"{regra.esfera} – {regra.nome}"
    return df, avisos
