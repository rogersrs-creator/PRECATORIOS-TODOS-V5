"""
Núcleo comum a todos os regimes de cálculo.

Contém:
  - busca de índices e funções de variação (iguais em todos os scripts originais);
  - a classe Regra, que cada regime implementa;
  - a esteira unificada com amortização proporcional (igual em todos os scripts).

O que muda entre os regimes fica SÓ nos métodos `atualizar` e `classificar` de cada Regra.
"""
from collections import namedtuple

import pandas as pd

# Bases de índices na ordem usada pelos scripts originais
# ipcae = IPCA-E sem TR: substitui o IPCA-15 nos motores NACIONAIS (o IPCA-15 tem TR em um período)
Bases = namedtuple("Bases", ["ipca15", "poup", "selic", "ipca", "ipcae"])

JUROS_MENSAL = 0.001666666666            # 0,1666...% ao mês (2% a.a. simples)
MARCO_FIM_POUPANCA = pd.Timestamp("2021-12-01")   # início da SELIC (EC 113/2021)
MARCO_INICIO_IPCA = pd.Timestamp("2025-08-01")    # início de IPCA + juros (EC 136/2025) - SUBNACIONAL
MARCO_INICIO_IPCA_NACIONAL = pd.Timestamp("2025-09-01")  # idem para a UNIÃO (um mês depois)
# Convenção das bases: a linha datada de 01/MM traz a variação do mês anterior.
# Subnacional: SELIC até a variação de julho/2025; IPCA a partir da variação de agosto (aplicada em setembro).
# Nacional:    SELIC até a variação de agosto/2025; IPCA a partir da variação de setembro (aplicada em outubro).

COLUNAS_RELATORIO = [
    "ordem_pagamento", "data_pagamento", "Regra_Ativa", "IPCA_Selic_Aplicado", "Juros_Aplicado",
    "valor_principal_proposta", "juros_proposta", "Total_data_pagto",
    "Valor_Depositado", "Per_Prin_Pagto", "Per_Juros_Pagto",
    "Saldo_Principal", "Saldo_Juros", "Saldo_Total",
]


# ==============================================================================
# ÍNDICES
# ==============================================================================
def obter_n_indice(df_idx, data_alvo):
    data_alvo_padrao = data_alvo.replace(day=1)
    mascara = df_idx["data"] == data_alvo_padrao
    if not mascara.any():
        df_filtrado = df_idx[df_idx["data"] <= data_alvo_padrao]
        if df_filtrado.empty:
            return 0.0
        return df_filtrado.iloc[-1]["n_indice"]
    return df_idx.loc[mascara, "n_indice"].values[0]


def var_ipca15(bases, d_ini, d_fim):
    if d_ini >= d_fim:
        return 0.0
    idx_ini = obter_n_indice(bases.ipca15, d_ini)
    idx_fim = obter_n_indice(bases.ipca15, d_fim)
    if idx_ini == 0:
        return 0.0
    return (idx_fim / idx_ini) - 1.0


def var_poupanca(bases, d_ini, d_fim):
    if d_ini >= d_fim:
        return 0.0
    return (obter_n_indice(bases.poup, d_fim) - obter_n_indice(bases.poup, d_ini)) / 100.0


def var_selic(bases, d_ini, d_fim):
    if d_ini >= d_fim:
        return 0.0
    return obter_n_indice(bases.selic, d_fim) - obter_n_indice(bases.selic, d_ini)


def var_ipca(bases, d_ini, d_fim):
    if d_ini >= d_fim:
        return 0.0
    idx_ini = obter_n_indice(bases.ipca, d_ini)
    idx_fim = obter_n_indice(bases.ipca, d_fim)
    if idx_ini == 0:
        return 0.0
    return (idx_fim / idx_ini) - 1.0


def meses_inteiros(data_inicio, data_fim):
    if data_inicio >= data_fim:
        return 0
    return (data_fim.year - data_inicio.year) * 12 + (data_fim.month - data_inicio.month)


# Passos de atualização reutilizados pelos regimes ---------------------------
def passo_correcao(p, j, var):
    """Corrige principal e juros pelo mesmo índice, sem juros novos."""
    return p * (1 + var), j * (1 + var)


def passo_selic_simples(p, j, var):
    """SELIC simples: incide sobre (principal + juros) e é lançada nos juros."""
    return p, j + ((p + j) * var)


def passo_ipca_juros(p, j, bases, t, next_t):
    """IPCA no principal e nos juros + juros simples de 0,1666% a.m. sobre o principal corrigido."""
    var = var_ipca(bases, t, next_t)
    p_new = p * (1 + var)
    var_juros = meses_inteiros(t, next_t) * JUROS_MENSAL   # mesma ordem de operações do original
    j = j * (1 + var) + (p_new * var_juros)
    return p_new, j


# ==============================================================================
# PÓS-EC 136/2025: COMPARAÇÃO MENSAL "IPCA × 2% a.a." × SELIC  (V5)
# ==============================================================================
# Regras definidas pelo usuário:
#   - comparação MENSAL, por índice; o vencedor (menor) é o que incide naquele mês:
#       NA GRAÇA:        IPCA do mês                           ×  SELIC do mês
#       FORA DA GRAÇA:   (1 + IPCA do mês) × (1 + 0,1666%) − 1 ×  SELIC do mês
#   - IPCA negativo compara normalmente; empate: IPCA;
#   - vale a partir do marco da EC 136, inclusive na graça posterior ao marco;
#   - no mês em que a SELIC é MENOR: SELIC só sobre o PRINCIPAL, lançada no campo SELIC
#     (evita juros sobre juros); principal, juros e Selic não recebem IPCA nesse mês;
#   - nos demais meses: fora da graça, IPCA sobre principal, juros e Selic + 0,1666% a.m. sobre o
#     principal, lançado nos juros; na graça, só IPCA sobre os três campos.

def _mes_seguinte(m):
    return m + pd.DateOffset(months=1)


def _tem_indices(bases, m, m1):
    """Só compara em meses com índice publicado nas DUAS bases (IPCA e SELIC)."""
    di, ds = bases.ipca["data"], bases.selic["data"]
    return di.min() <= m and m1 <= di.max() and ds.min() <= m and m1 <= ds.max()


def indice_comparado(bases, m, com_juros=True):
    """Na graça: só o IPCA do mês. Fora da graça: (1 + IPCA) × (1 + 0,1666%) − 1."""
    v = var_ipca(bases, m, _mes_seguinte(m))
    return (1 + v) * (1 + JUROS_MENSAL) - 1 if com_juros else v


def selic_vence(bases, m, com_juros=True):
    """
    True se a SELIC do mês m (m -> m+1) for menor que o índice comparado do mesmo mês
    (com_juros=False: período de graça, compara só com o IPCA).
    Sem índice publicado (ex.: data final além da última atualização da base), não troca.
    """
    m1 = _mes_seguinte(m)
    if not _tem_indices(bases, m, m1):
        return False
    return var_selic(bases, m, m1) < indice_comparado(bases, m, com_juros)


def _bloco_ipca(p, j, s, bases, a, b, com_juros):
    """Trecho sem troca: mesma conta da V4 (IPCA nos três campos; juros 0,1666% só fora da graça)."""
    v = var_ipca(bases, a, b)
    p_new = p * (1 + v)
    if com_juros:
        var_juros = meses_inteiros(a, b) * JUROS_MENSAL
        j = j * (1 + v) + (p_new * var_juros)
    else:
        j = j * (1 + v)
    return p_new, j, s * (1 + v)


def passo_pos_ec136(p, j, s, bases, t, next_t, com_juros=True):
    """
    Atualiza de t a next_t após o marco da EC 136, trocando para SELIC nos meses em que ela é menor.
    com_juros=False: período de graça (só IPCA quando o IPCA vence).
    Meses seguidos sem troca são calculados em bloco, exatamente como na V4; por isso, se a SELIC
    não vencer em nenhum mês, o resultado é idêntico ao da V4.
    """
    inicio_bloco, m = t, t
    while m < next_t:
        m1 = _mes_seguinte(m)
        if selic_vence(bases, m, com_juros):
            if inicio_bloco < m:
                p, j, s = _bloco_ipca(p, j, s, bases, inicio_bloco, m, com_juros)
            s = s + p * var_selic(bases, m, m1)
            inicio_bloco = m1
        m = m1
    if inicio_bloco < next_t:
        p, j, s = _bloco_ipca(p, j, s, bases, inicio_bloco, next_t, com_juros)
    return p, j, s


def meses_selic_no_periodo(bases, inicio_fase, graca, d_ini, d_fim):
    """Meses (m -> m+1) entre d_ini e d_fim, após o início da comparação, em que a SELIC venceu."""
    m, lista = max(d_ini, inicio_fase), []
    while m < d_fim:
        if selic_vence(bases, m, com_juros=(m >= graca)):
            lista.append(m)
        m = _mes_seguinte(m)
    return lista


def memoria_comparacao(bases, inicio_fase, graca, ate):
    """Tabela mês a mês da comparação, do início da comparação até a data final."""
    linhas, m = [], inicio_fase
    while m < ate:
        m1 = _mes_seguinte(m)
        na_graca = m < graca
        vi, vs = var_ipca(bases, m, m1), var_selic(bases, m, m1)
        vc = indice_comparado(bases, m, com_juros=not na_graca)
        regra_ipca = "IPCA (graça, sem juros)" if na_graca else "IPCA + 0,1666%"
        if not _tem_indices(bases, m, m1):
            aplicado = f"{regra_ipca} (sem índice publicado – sem comparação)"
        elif selic_vence(bases, m, com_juros=not na_graca):
            aplicado = "SELIC (só principal → campo Selic)"
        else:
            aplicado = regra_ipca
        linhas.append({"Mês da variação": m.strftime("%m/%Y"), "Aplicado em": m1.strftime("%m/%Y"),
                       "Fase": "Graça" if na_graca else "Após a graça",
                       "IPCA": vi, "Índice comparado": vc, "SELIC": vs, "Índice aplicado": aplicado})
        m = m1
    return pd.DataFrame(linhas, columns=["Mês da variação", "Aplicado em", "Fase", "IPCA", "Índice comparado",
                                         "SELIC", "Índice aplicado"])


# ==============================================================================
# CONTRATO DE UM REGIME
# ==============================================================================
class Regra:
    """
    Cada regime (faixa de anos de proposta + esfera) implementa:
      atualizar(p, j, d_ini, d_fim, graca, bases) -> (p, j)
          atualização sem pagamento entre duas datas;
      classificar(data_ref, last_date, graca, bases) -> (nome_fase, taxa_indice, taxa_juros)
          rótulo e taxas exibidas no relatório para a linha.

    Regimes com o componente JUROS SELIC (usa_selic = True) implementam também:
      atualizar_psj(p, j, s, d_ini, d_fim, graca, bases) -> (p, j, s)
    """
    esfera = ""          # "Subnacional" ou "Nacional"
    nome = ""            # ex.: "Propostas 2018 a 2020"
    ano_ini = 0
    ano_fim = 0
    descricao = ""       # resumo das fases, mostrado na tela
    disponivel = True    # False = modelo ainda em desenvolvimento
    usa_selic = False    # True = o campo Selic é INFORMADO no formulário (obrigatório; proposta 2027).
                         # Na V5 todos os regimes têm o campo Selic; nos demais ele começa em zero.
    marco_ipca = MARCO_INICIO_IPCA   # início de IPCA + juros (EC 136/2025) desta esfera
    modelo_descricao = ""            # texto com {ini_ipca} e {fim_selic}, preenchidos pelo marco

    @property
    def descricao(self):
        fim_selic = self.marco_ipca - pd.DateOffset(months=1)
        return self.modelo_descricao.format(ini_ipca=self.marco_ipca.strftime("%m/%Y"),
                                            fim_selic=fim_selic.strftime("%m/%Y"))

    def atende(self, ano):
        return self.ano_ini <= ano <= self.ano_fim

    def atualizar(self, p, j, d_ini, d_fim, graca, bases):
        raise NotImplementedError

    def atualizar_psj(self, p, j, s, d_ini, d_fim, graca, bases):
        raise NotImplementedError

    def inicio_comparacao(self, graca):
        """Início da comparação com a SELIC (V5): o marco da EC 136, inclusive na graça."""
        return self.marco_ipca

    def classificar(self, data_ref, last_date, graca, bases):
        raise NotImplementedError


# Colunas extras quando o regime usa Juros Selic (inseridas ao lado das equivalentes)
COLUNAS_RELATORIO_SELIC = [
    "ordem_pagamento", "data_pagamento", "Regra_Ativa", "IPCA_Selic_Aplicado", "Juros_Aplicado",
    "valor_principal_proposta", "juros_proposta", "juros_selic_proposta", "Total_data_pagto",
    "Valor_Depositado", "Per_Prin_Pagto", "Per_Juros_Pagto", "Per_Selic_Pagto",
    "Saldo_Principal", "Saldo_Juros", "Saldo_Selic", "Saldo_Total",
]


# ==============================================================================
# ESTEIRA UNIFICADA COM AMORTIZAÇÃO PROPORCIONAL (igual em todos os scripts)
# ==============================================================================
def processar_esteira(regra, pagamentos, principal_inicial, juros_inicial,
                      data_inicial, graca, data_atual, bases, selic_inicial=0.0):
    """
    pagamentos: DataFrame com 'ordem_pagamento', 'data_pagamento' (datetime) e 'Valor_Depositado'.
    selic_inicial: valor do campo Juros Selic (usado só pelos regimes com usa_selic = True).

    Cada depósito é abatido proporcionalmente ao peso de cada componente no total
    (principal, juros e, quando houver, juros Selic).
    """
    usa_s = True   # V5: todos os regimes têm o campo Selic (após a EC 136)
    inicio_fase = regra.inicio_comparacao(graca)

    def atualizar(p, j, s, d_ini, d_fim):
        return regra.atualizar_psj(p, j, s, d_ini, d_fim, graca, bases)

    def rotulo(fase, d_ini, d_fim):
        if not getattr(regra, "compara_selic", True):     # tributário: sem comparação
            return fase
        n = len(meses_selic_no_periodo(bases, inicio_fase, graca, d_ini, d_fim))
        if n == 0:
            return fase
        total = meses_inteiros(max(d_ini, inicio_fase), d_fim)
        if total <= 0:
            return fase
        return "SELIC (menor)" if n == total else f"{fase} + SELIC em {n} mês(es)"

    pagamentos = pagamentos.copy()
    pagamentos["data_pagamento"] = pd.to_datetime(pagamentos["data_pagamento"]).apply(
        lambda dt: dt.replace(day=1))
    pagamentos = pagamentos.sort_values("data_pagamento", kind="stable")

    historico = []
    excedentes = []   # depósitos acima do saldo devido (o saldo não fica negativo)
    cur_p, cur_j = principal_inicial, juros_inicial
    cur_s = float(selic_inicial) if getattr(regra, "usa_selic", False) else 0.0
    last_date = data_inicial

    for _, row in pagamentos.iterrows():
        current_date = row["data_pagamento"]
        deposito = float(row["Valor_Depositado"])

        val_p, val_j, val_s = atualizar(cur_p, cur_j, cur_s, last_date, current_date)
        total = (val_p + val_j + val_s) if usa_s else (val_p + val_j)
        fase, taxa_idx, taxa_jur = regra.classificar(current_date, last_date, graca, bases)
        fase = rotulo(fase, last_date, current_date)

        perc_p = val_p / total if total > 0 else 0.0
        perc_j = val_j / total if total > 0 else 0.0
        perc_s = val_s / total if total > 0 else 0.0
        abat_p, abat_j, abat_s = perc_p * deposito, perc_j * deposito, perc_s * deposito
        saldo_p, saldo_j = max(0.0, val_p - abat_p), max(0.0, val_j - abat_j)
        if deposito - total > 0.005:
            excedentes.append({"ordem": int(row["ordem_pagamento"]), "mes": current_date.strftime("%m/%Y"),
                               "deposito": deposito, "devido": total, "excedente": deposito - total})
        saldo_s = max(0.0, val_s - abat_s)

        historico.append({
            "ordem_pagamento": int(row["ordem_pagamento"]),
            "data_pagamento": current_date.strftime("%m/%Y"),
            "Regra_Ativa": fase,
            "IPCA_Selic_Aplicado": taxa_idx,
            "Juros_Aplicado": taxa_jur,
            "valor_principal_proposta": val_p,
            "juros_proposta": val_j,
            "juros_selic_proposta": val_s,
            "Total_data_pagto": total,
            "Valor_Depositado": deposito,
            "Per_Prin_Pagto": abat_p,
            "Per_Juros_Pagto": abat_j,
            "Per_Selic_Pagto": abat_s,
            "Saldo_Principal": saldo_p,
            "Saldo_Juros": saldo_j,
            "Saldo_Selic": saldo_s,
            "Saldo_Total": (saldo_p + saldo_j + saldo_s) if usa_s else (saldo_p + saldo_j),
        })
        cur_p, cur_j, cur_s, last_date = saldo_p, saldo_j, saldo_s, current_date

    # Linha FINAL: sempre que houver período após o último pagamento, ou quando não houver
    # nenhuma linha (sem pagamentos e data final no mesmo mês da data-base).
    if last_date < data_atual or not historico:
        val_p, val_j, val_s = atualizar(cur_p, cur_j, cur_s, last_date, data_atual)
        total = (val_p + val_j + val_s) if usa_s else (val_p + val_j)
        _, taxa_idx, taxa_jur = regra.classificar(data_atual, last_date, graca, bases)
        historico.append({
            "ordem_pagamento": "FINAL",
            "data_pagamento": data_atual.strftime("%m/%Y"),
            "Regra_Ativa": rotulo("ENCERRAMENTO", last_date, data_atual),
            "IPCA_Selic_Aplicado": taxa_idx,
            "Juros_Aplicado": taxa_jur,
            "valor_principal_proposta": val_p,
            "juros_proposta": val_j,
            "juros_selic_proposta": val_s,
            "Total_data_pagto": total,
            "Valor_Depositado": 0.0,
            "Per_Prin_Pagto": 0.0,
            "Per_Juros_Pagto": 0.0,
            "Per_Selic_Pagto": 0.0,
            "Saldo_Principal": val_p,
            "Saldo_Juros": val_j,
            "Saldo_Selic": val_s,
            "Saldo_Total": total,
        })

    colunas = COLUNAS_RELATORIO_SELIC if usa_s else COLUNAS_RELATORIO
    df = pd.DataFrame(historico, columns=colunas)
    df.attrs["excedentes"] = excedentes
    return df
