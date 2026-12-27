"""
Página FUNDEF do app V5 (40/30/30), aberta pelo menu lateral do app principal.
Executar localmente:  streamlit run app.py  (a página aparece no menu lateral)
No Streamlit Cloud basta o reboot: o Streamlit inclui sozinho as páginas da pasta pages/.

Usa as mesmas bases de índices e a mesma tabela GRACA do app principal, só para leitura.
"""
import io
from datetime import date

import pandas as pd
import streamlit as st

import config
from fontes import carregar_todas
from fundef import ANO_MINIMO, calcular_fundef, cronograma, regra_fundef
from motores import Bases
from validacao import validar_data_final, validar_pagamentos
from valores import para_valor

st.set_page_config(page_title="Precatórios do FUNDEF", page_icon="📊", layout="wide")


def obter_urls() -> dict:
    urls = dict(config.PLANILHAS)
    try:
        if "planilhas" in st.secrets:
            urls.update({k.upper(): v for k, v in st.secrets["planilhas"].items()})
    except Exception:
        pass
    return urls


@st.cache_data(ttl=3600, show_spinner="Carregando índices...")
def carregar_bases_cache(urls_itens: tuple):
    return carregar_todas(dict(urls_itens))


def moeda(x):
    if isinstance(x, (int, float)):
        return f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return x


with st.sidebar:
    st.header("Bases de índices")
    if st.button("🔄 Recarregar índices", use_container_width=True):
        carregar_bases_cache.clear()
        st.session_state.pop("fundef_resultado", None)

try:
    tupla_bases, df_graca, origens = carregar_bases_cache(tuple(sorted(obter_urls().items())))
except Exception as e:
    st.error(f"Não foi possível carregar as bases de índices.\n\n**Detalhe:** {e}")
    st.stop()

bases = Bases(*tupla_bases)
with st.sidebar:
    for nome, df in zip(["IPCA-15", "Poupança", "SELIC", "IPCA", "IPCA-E sem TR"], bases):
        st.caption(f"**{nome}**: {len(df)} meses · até {df['data'].max():%m/%Y}")

st.title("Precatórios do FUNDEF – parcelas de 40%, 30% e 30%")
st.caption("EC 114/2021, art. 4º · Res. CJF 983/2026, art. 48 · regime geral da União (IPCA-E até 09/2025, "
           "depois IPCA; 2% a.a. só sobre o principal; SELIC só sobre o principal quando menor – Prov. CNJ 207/2025).")

anos = [a for a in sorted(df_graca["ANO_PROPOSTA"].unique().tolist())
        if a >= ANO_MINIMO and (r := regra_fundef(a)) and r.disponivel]
if not anos:
    st.error(f"Nenhuma proposta a partir de {ANO_MINIMO} na tabela GRACA.")
    st.stop()

ano = st.selectbox("Ano da proposta", anos, index=len(anos) - 1)
regra = regra_fundef(ano)
linha = df_graca[df_graca["ANO_PROPOSTA"] == ano].iloc[0]
data_inicial, fim_graca = linha["DATA_BASE_INICIAL_CALCULOS"], linha["FIM_PER_GRACA"]

st.info(f"**Motor: FUNDEF sobre {regra.esfera} – {regra.nome}**  \n"
        f"Data-base inicial: {data_inicial:%d/%m/%Y} · Fim da graça (única para o precatório): "
        f"{fim_graca:%d/%m/%Y}  \n"
        "1ª parcela: só correção · 2ª e 3ª: correção + juros de 2% a.a. desde o fim da graça.")
crono = cronograma(ano, fim_graca)
crono["Percentual"] = crono["Percentual"].map(lambda v: f"{v:.0%}")
st.dataframe(crono, hide_index=True, use_container_width=True)

HOJE = date.today()
DATA_MIN = data_inicial.date()
DATA_FINAL_MAX = date(HOJE.year + 5, 12, 31)

with st.form("form_fundef"):
    usa_selic = getattr(regra, "usa_selic", False)
    c1, c2, c3, *c4 = st.columns(4 if usa_selic else 3)
    data_final = c1.date_input("Data final", value=min(max(HOJE.replace(day=1), DATA_MIN), DATA_FINAL_MAX),
                               min_value=DATA_MIN, max_value=DATA_FINAL_MAX, format="DD/MM/YYYY",
                               help="Só o mês/ano é considerado. A linha FINAL mostra quanto vale a "
                                    "próxima parcela nesta data.")
    principal_txt = c2.text_input("Valor principal integral (R$)", placeholder="Ex.: 273.591,00",
                                  help="Valor INTEGRAL do precatório (100%), não o da parcela.")
    juros_txt = c3.text_input("Juros integrais (R$)", value="0,00",
                              help="Inclui a SELIC do período administrativo, quando houver.")
    selic_txt = c4[0].text_input("Juros Selic (R$)", value="0,00") if usa_selic else ""

    st.subheader("Parcelas pagas")
    st.caption("Uma linha por parcela paga, em ordem (máximo 3). Deixe vazia se nenhuma foi paga.")
    editados = st.data_editor(
        pd.DataFrame({"Data de Pagamento": pd.Series(dtype="datetime64[ns]"),
                      "Valor Depositado": pd.Series(dtype="str")}),
        num_rows="dynamic", use_container_width=True, hide_index=True, key="fundef_pagamentos",
        column_config={
            "Data de Pagamento": st.column_config.DateColumn(format="DD/MM/YYYY", required=True,
                                                             min_value=DATA_MIN, max_value=HOJE),
            "Valor Depositado": st.column_config.TextColumn(   # texto: a coluna numérica lê "12.500,00" como 12,5
                help="Ex.: 12.500,00", required=True),
        })
    enviado = st.form_submit_button("Calcular", type="primary", use_container_width=True)

if enviado:
    erros = []
    principal = para_valor(principal_txt)
    juros = para_valor(juros_txt) if juros_txt.strip() else 0.0
    selic = para_valor(selic_txt) if (usa_selic and selic_txt.strip()) else 0.0
    if pd.isna(principal) or principal <= 0:
        erros.append("Informe um **valor principal** válido (ex.: 150.000,00).")
    if pd.isna(juros) or juros < 0:
        erros.append("Informe um valor de **juros** válido (0,00 se não houver).")
    if pd.isna(selic) or selic < 0:
        erros.append("Informe um valor de **Juros Selic** válido.")
    data_final_ts = pd.Timestamp(data_final).replace(day=1)
    erros += validar_data_final(data_final_ts, data_inicial)
    pags, erros_pag = validar_pagamentos(editados, data_inicial, data_final_ts, HOJE)
    erros += erros_pag
    if len(pags) > 3:
        erros.append("O FUNDEF tem 3 parcelas: informe no máximo 3 pagamentos.")
    if erros:
        for e in erros:
            st.error(e)
        st.session_state.pop("fundef_resultado", None)
    else:
        df, avisos = calcular_fundef(ano, principal, juros, data_inicial, fim_graca, data_final_ts,
                                     bases, pags, selic)
        st.session_state["fundef_resultado"] = (df, avisos, ano)

if "fundef_resultado" in st.session_state:
    df, avisos, ano_calc = st.session_state["fundef_resultado"]
    for a in avisos:
        st.warning(a)
    ultima = min(d["data"].max() for d in bases)
    if pd.to_datetime("01/" + df.iloc[-1]["data_pagamento"], dayfirst=True) > ultima:
        st.warning(f"Os índices carregados vão só até {ultima:%m/%Y}. Depois disso o cálculo repete o "
                   "último índice disponível (sem variação). Atualize as bases para o valor definitivo.")
    ult = df.iloc[-1]
    m1, m2, m3 = st.columns(3)
    m1.metric("Saldo na data final", moeda(float(ult["Saldo_Total"])))
    if ult["Parcela_FUNDEF"] != "—":
        m2.metric(f"{ult['Parcela_FUNDEF']}ª parcela na data final ({ult['data_pagamento']})",
                  moeda(float(ult["Valor_Devido_Parcela"])))
    m3.metric("Regime", df.attrs.get("regra", ""))

    tela = df.copy()
    for c in tela.columns:
        if c == "Percentual_Parcela":
            tela[c] = tela[c].map(lambda v: f"{v:.0%}" if isinstance(v, float) and v else "—")
        elif c in ("IPCA_Selic_Aplicado", "Juros_Aplicado"):
            tela[c] = tela[c].map(lambda v: f"{v * 100:.4f}%".replace(".", ",") if isinstance(v, float) else v)
        elif tela[c].dtype.kind == "f":
            tela[c] = tela[c].map(moeda)
    st.dataframe(tela, hide_index=True, use_container_width=True)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="FUNDEF", index=False)
        pd.DataFrame({"Aviso": avisos or ["(sem avisos)"]}).to_excel(w, sheet_name="Avisos", index=False)
    st.download_button("⬇️ Baixar Excel", buf.getvalue(), file_name=f"FUNDEF-proposta-{ano_calc}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
