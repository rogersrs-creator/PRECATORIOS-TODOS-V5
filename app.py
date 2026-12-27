"""
App Streamlit - Atualização de Precatórios (todas as propostas até 2027)
Executar localmente:  streamlit run app.py
"""
from datetime import date

import pandas as pd
import streamlit as st

import config
from fontes import carregar_todas
from motores import ESFERAS, NATUREZAS, Bases, esfera_disponivel, processar_esteira, regra_para, tributario
from motores.base import memoria_comparacao
from relatorio import formatar_moeda, gerar_csv, gerar_excel, gerar_excel_completo, tabela_para_tela
from memoria_mensal import gerar_memoria_mensal
from importacao import importar_texto
from validacao import validar_data_final, validar_pagamentos
from valores import para_valor

st.set_page_config(page_title="Atualização de Precatórios", page_icon="📊", layout="wide")


# ------------------------------------------------------------------------------
# Bases de índices (cache de 1 hora; botão na barra lateral força recarga)
# ------------------------------------------------------------------------------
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


with st.sidebar:
    st.header("Bases de índices")
    if st.button("🔄 Recarregar índices", use_container_width=True):
        carregar_bases_cache.clear()
        st.session_state.pop("resultado", None)

try:
    tupla_bases, df_graca, origens = carregar_bases_cache(tuple(sorted(obter_urls().items())))
except Exception as e:
    st.error(f"Não foi possível carregar as bases de índices.\n\n**Detalhe:** {e}")
    st.stop()

bases = Bases(*tupla_bases)
ultima_data_comum = min(df["data"].max() for df in bases)

with st.sidebar:
    for nome, df in zip(["IPCA-15", "Poupança", "SELIC", "IPCA", "IPCA-E sem TR"], bases):
        st.caption(f"**{nome}**: {len(df)} meses · até {df['data'].max():%m/%Y}")
    anos_graca = sorted(df_graca["ANO_PROPOSTA"].unique().tolist())
    st.caption(f"**Período de graça**: propostas {anos_graca[0]} a {anos_graca[-1]}"
               if anos_graca else "**Período de graça**: vazio")
    with st.expander("Origem dos dados"):
        for k, v in origens.items():
            st.write(f"{k}: {v}")
    with st.expander("Regimes de cálculo"):
        for esf, regras in ESFERAS.items():
            st.markdown(f"**{esf}**")
            for r in regras:
                st.caption(f"{r.nome}{'' if r.disponivel else ' (em desenvolvimento)'}: {r.descricao}")
        st.markdown("**Tributário** (Subnacional e Nacional)")
        st.caption(tributario.REGRAS["Subnacional"].descricao)

# ------------------------------------------------------------------------------
# Esfera e ano (fora do formulário para mostrar o regime na hora)
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Página de conferência (casos homologados)
# ------------------------------------------------------------------------------
with st.sidebar:
    st.divider()
    pagina = st.radio("Página", ["Cálculo", "Conferência de casos homologados"], key="pagina")

if pagina == "Conferência de casos homologados":
    import conferencia as conf
    st.title("✅ Conferência dos motores")
    st.caption("Refaz cada caso homologado com os índices do Google Sheets e os motores desta versão, e "
               f"compara todas as linhas do relatório (tolerância de R$ {conf.TOLERANCIA:.2f}). "
               "Use depois de atualizar as planilhas de índices ou de publicar uma versão nova.")
    arquivos = conf.listar_casos()
    extras = st.file_uploader("Testar também outros relatórios homologados (Excel gerado pelo app)",
                              type="xlsx", accept_multiple_files=True)
    st.write(f"Casos na pasta *conferencia/* do repositório: **{len(arquivos)}**"
             + (f" · enviados agora: **{len(extras)}**" if extras else ""))
    st.subheader("1) Consistência das bases de índices")
    res_bases, prob_bases = conf.verificar_bases(bases)
    st.dataframe(res_bases, use_container_width=True, hide_index=True)
    if len(prob_bases):
        st.error(f"**{len(prob_bases)} problema(s) nas planilhas de índices.** Corrija no Google Sheets e clique em "
                 "🔄 Recarregar índices na barra lateral.")
        st.dataframe(prob_bases, use_container_width=True, hide_index=True)
    else:
        st.success("Todas as linhas das cinco bases batem com a variação mensal informada.")

    st.subheader("2) Casos homologados")
    if st.button("▶️ Rodar conferência", type="primary", use_container_width=True):
        casos, falhas_leitura = [], []
        for f in arquivos:
            try:
                casos.append(conf.ler_relatorio(f))
            except Exception as e:  # noqa: BLE001
                falhas_leitura.append(f"{f.split('/')[-1]}: {e}")
        for up in extras or []:
            try:
                casos.append(conf.ler_relatorio(up.getvalue(), nome=up.name))
            except Exception as e:  # noqa: BLE001
                falhas_leitura.append(f"{up.name}: {e}")
        resumo, detalhes = conf.rodar_todos(casos, bases, df_graca, regra_para, processar_esteira)
        st.session_state["conferencia"] = (resumo, detalhes, falhas_leitura)
    if "conferencia" in st.session_state:
        resumo, detalhes, falhas_leitura = st.session_state["conferencia"]
        for f in falhas_leitura:
            st.error(f"Não foi possível ler o arquivo {f}")
        if len(resumo):
            n_ok = int(resumo["Situação"].str.startswith("✅").sum())
            (st.success if n_ok == len(resumo) else st.error)(
                f"**{n_ok} de {len(resumo)} casos conferem.**"
                + ("" if n_ok == len(resumo) else " Abra os casos com ❌ abaixo para ver onde está a diferença."))
            fmt_rs = lambda v: "" if v is None or pd.isna(v) else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            tela = resumo.copy()
            for c in ("Homologado", "App", "Maior diferença"):
                tela[c] = tela[c].map(fmt_rs)
            st.dataframe(tela, use_container_width=True, hide_index=True)
            for _, r in resumo[~resumo["Situação"].str.startswith("✅")].iterrows():
                d = detalhes.get(r["Caso"])
                if d is not None:
                    with st.expander(f"❌ {r['Caso']} – linha a linha", expanded=True):
                        st.dataframe(d, use_container_width=True, hide_index=True)
    st.stop()

st.title("📊 Atualização de Precatórios")

c_esf, c_nat, c_ano, c_reg = st.columns([1.2, 1.1, 1, 3])
esfera = c_esf.radio("Esfera", list(ESFERAS.keys()), horizontal=True)
natureza = c_nat.radio("Natureza", NATUREZAS, horizontal=True,
                       help="Tributário: SELIC simples só sobre o principal, sem período de graça.")

if not esfera_disponivel(esfera):
    st.info(f"O modelo de cálculo para a esfera **{esfera}** ainda está em desenvolvimento. "
            "Selecione **Subnacional** para calcular.")
    st.stop()

anos_disponiveis = [a for a in anos_graca if (r := regra_para(esfera, a, natureza)) and r.disponivel]
ano_proposta = c_ano.selectbox("Ano da proposta", anos_disponiveis, index=None,
                               placeholder="Selecione o ano...")

anos_sem_graca = [a for a in range(2021, 2028) if a not in anos_graca and regra_para(esfera, a)]
if anos_sem_graca:
    c_reg.warning("Sem período de graça cadastrado para as propostas "
                  f"{', '.join(map(str, anos_sem_graca))}. Inclua esses anos na planilha GRACA.")

if ano_proposta is None:
    st.stop()

regra = regra_para(esfera, ano_proposta, natureza)
linha_graca = df_graca[df_graca["ANO_PROPOSTA"] == ano_proposta].iloc[0]
data_base_proposta = linha_graca["DATA_BASE_INICIAL_CALCULOS"]
data_inicial = data_base_proposta
fim_graca = linha_graca["FIM_PER_GRACA"]
tributario_ativo = getattr(regra, "data_base_propria", False)

if tributario_ativo:
    c_reg.info(f"**Regime: {regra.esfera} – {regra.nome}**  \n{regra.descricao}  \n"
               f"Data-base da proposta: {data_base_proposta:%d/%m/%Y}")
    inicio_selic = bases.selic["data"].min().date()
    data_base_txt = st.date_input(
        "Data-base do cálculo", value=data_base_proposta.date(), min_value=inicio_selic,
        max_value=data_base_proposta.date(), format="DD/MM/YYYY", key=f"data_base_trib_{ano_proposta}",
        help="Data-base do valor informado no precatório (pode ser anterior à da proposta). "
             "Só o mês/ano é considerado. A SELIC incide a partir deste mês.")
    data_inicial = pd.Timestamp(data_base_txt).replace(day=1)
else:
    c_reg.info(f"**Regime: {regra.esfera} – {regra.nome}**  \n{regra.descricao}  \n"
               f"Data-base inicial: {data_inicial:%d/%m/%Y} · Fim da graça: {fim_graca:%d/%m/%Y}")

# ------------------------------------------------------------------------------
# Formulário de entrada
# ------------------------------------------------------------------------------
PAGAMENTOS_VAZIOS = pd.DataFrame({
    "Data de Pagamento": pd.Series(dtype="datetime64[ns]"),
    "Valor Depositado": pd.Series(dtype="str"),
})

# ------------------------------------------------------------------------------
# Importação dos pagamentos (copiar da tela do sistema e colar aqui)
# ------------------------------------------------------------------------------
st.session_state.setdefault("pag_versao", 0)
with st.expander("📋 Importar pagamentos da tela do sistema", expanded="pag_importados" not in st.session_state):
    st.caption("Na tela do sistema, selecione a tabela **com o cabeçalho**, copie (Ctrl+C), "
               "cole abaixo (Ctrl+V) e clique em **Importar**. Os pagamentos vão para a tabela do "
               "formulário, onde podem ser conferidos e corrigidos antes do cálculo.")
    texto_colado = st.text_area("Texto copiado", height=150, label_visibility="collapsed",
                                placeholder="Data de Pagamento\tSituação\tQuitado\t...\tValor Depositado")
    ci1, ci2, ci3 = st.columns([2, 1, 1])
    ignorar_quitados = ci1.checkbox("Ignorar linhas com Quitado = Sim", value=True)
    if ci2.button("Importar", type="primary", use_container_width=True):
        df_imp, avisos_imp = importar_texto(texto_colado, ignorar_quitados)
        df_imp["Valor Depositado"] = df_imp["Valor Depositado"].map(
            lambda v: None if pd.isna(v) else formatar_moeda(v)).astype(object)
        st.session_state["pag_importados"] = df_imp
        st.session_state["avisos_importacao"] = avisos_imp
        st.session_state["pag_versao"] += 1
        st.session_state.pop("resultado", None)
    if ci3.button("Limpar tabela", use_container_width=True):
        st.session_state.pop("pag_importados", None)
        st.session_state.pop("avisos_importacao", None)
        st.session_state["pag_versao"] += 1
        st.session_state.pop("resultado", None)

if "pag_importados" in st.session_state:
    n_imp = len(st.session_state["pag_importados"])
    st.success(f"{n_imp} pagamento(s) importado(s). Confira a tabela abaixo antes de calcular.")
    for aviso in st.session_state.get("avisos_importacao", []):
        st.warning(aviso)

HOJE = date.today()
DATA_MIN = data_inicial.date()                      # nada antes da data-base da proposta
DATA_FINAL_MAX = date(HOJE.year + 5, 12, 31)       # limite para a data final da dívida
valor_data_final = min(max(HOJE.replace(day=1), DATA_MIN), DATA_FINAL_MAX)

with st.form("form_calculo"):
    st.subheader("Dados da proposta")
    usa_selic = getattr(regra, "usa_selic", False)
    selic_obrigatorio = getattr(regra, "selic_obrigatorio", usa_selic)
    c1, c2, c3, *c4 = st.columns(4 if usa_selic else 3)
    data_final = c1.date_input("Data final da dívida", value=valor_data_final,
                               min_value=DATA_MIN, max_value=DATA_FINAL_MAX,
                               format="DD/MM/YYYY",
                               help="Só o mês/ano é considerado (o dia é ajustado para 1º).")
    principal_txt = c2.text_input("Valor principal (R$)", placeholder="Ex.: 871,04")
    juros_txt = c3.text_input("Juros (R$)", value="0,00")
    if usa_selic and selic_obrigatorio:
        selic_txt = c4[0].text_input("Juros Selic (R$) *", placeholder="Obrigatório (ex.: 0,00)",
                                     help="Campo obrigatório nesta proposta. Informe 0,00 se não houver.")
    elif usa_selic:
        selic_txt = c4[0].text_input("Selic (R$)", value="0,00",
                                     help="Valor de Selic já existente no precatório, se houver.")
    else:
        selic_txt = ""

    st.subheader("Pagamentos efetuados")
    st.caption("Adicione uma linha por pagamento (botão **+** abaixo da tabela), **em ordem "
               "cronológica**: a 1ª linha é o pagamento 1, a 2ª o pagamento 2, e assim por diante. "
               f"Datas aceitas: de {DATA_MIN:%d/%m/%Y} até hoje. Deixe vazia se não houve pagamento.")
    pagamentos_editados = st.data_editor(
        st.session_state.get("pag_importados", PAGAMENTOS_VAZIOS),
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        key=f"editor_pagamentos_{st.session_state['pag_versao']}",
        column_config={
            "Data de Pagamento": st.column_config.DateColumn(
                format="DD/MM/YYYY", required=True, min_value=DATA_MIN, max_value=HOJE),
            "Valor Depositado": st.column_config.TextColumn(   # texto: a coluna numérica lê "12.500,00" como 12,5
                help="Ex.: 12.500,00", required=True),
        },
    )

    enviado = st.form_submit_button("Calcular", type="primary", use_container_width=True)

# ------------------------------------------------------------------------------
# Validação e cálculo
# ------------------------------------------------------------------------------
if enviado:
    erros = []
    principal = para_valor(principal_txt)
    juros = para_valor(juros_txt) if juros_txt.strip() else 0.0
    if pd.isna(principal) or principal <= 0:
        erros.append("Informe um **valor principal** válido (ex.: 150.000,00).")
    if pd.isna(juros) or juros < 0:
        erros.append("Informe um valor de **juros** válido (use 0,00 se não houver).")
    selic = 0.0
    if usa_selic:
        selic = para_valor(selic_txt) if selic_txt.strip() else float("nan")
        if not selic_txt.strip() and not selic_obrigatorio:
            selic = 0.0
        elif not selic_txt.strip():
            erros.append("O campo **Juros Selic** é obrigatório nesta proposta (informe 0,00 se não houver).")
        elif pd.isna(selic) or selic < 0:
            erros.append(f"Informe um valor de **{'Juros Selic' if selic_obrigatorio else 'Selic'}** válido "
                         "(ex.: 1.234,56).")

    data_final_ts = pd.Timestamp(data_final).replace(day=1)
    erros += validar_data_final(data_final_ts, data_inicial)

    pags, erros_pag = validar_pagamentos(pagamentos_editados, data_inicial, data_final_ts, HOJE)
    erros += erros_pag

    if erros:
        for e in erros:
            st.error(e)
        st.session_state.pop("resultado", None)
    else:
        df_final = processar_esteira(
            regra, pags[["ordem_pagamento", "data_pagamento", "Valor_Depositado"]],
            principal, juros, data_inicial, fim_graca, data_final_ts, bases, selic_inicial=selic)

        # Excedente calculado direto da tabela de resultado (não depende de outro módulo)
        excedentes = [
            {"ordem": int(r["ordem_pagamento"]), "mes": r["data_pagamento"], "deposito": float(r["Valor_Depositado"]),
             "devido": float(r["Total_data_pagto"]),
             "excedente": float(r["Valor_Depositado"]) - float(r["Total_data_pagto"])}
            for _, r in df_final.iterrows()
            if r["ordem_pagamento"] != "FINAL" and float(r["Valor_Depositado"]) - float(r["Total_data_pagto"]) > 0.005
        ]
        parametros = {
            "Esfera": regra.esfera,
            "Natureza": natureza,
            "Regime de cálculo": regra.nome,
            "Ano da proposta": ano_proposta,
            "Data-base inicial": data_inicial.strftime("%d/%m/%Y"),
        }
        if tributario_ativo:
            parametros["Data-base da proposta"] = data_base_proposta.strftime("%d/%m/%Y")
        parametros |= {
            "Fim do período de graça": ("não se aplica (tributário)" if tributario_ativo
                                        else fim_graca.strftime("%d/%m/%Y")),
            "Data final da dívida": data_final_ts.strftime("%d/%m/%Y"),
            "Valor principal inicial": float(principal),
            "Juros iniciais": float(juros),
        }
        if usa_selic:
            parametros["Juros Selic iniciais"] = float(selic)
        if excedentes:
            parametros["ATENÇÃO – valor pago acima do saldo devido"] = float(sum(e["excedente"] for e in excedentes))
        st.session_state["resultado"] = {
            "excedentes": excedentes,
            "df": df_final,
            "parametros": parametros,
            "memoria": (memoria := None if not getattr(regra, "compara_selic", True) else
                        memoria_comparacao(bases, max(regra.inicio_comparacao(fim_graca), data_inicial),
                                                     fim_graca, data_final_ts)),
            "excel": gerar_excel(df_final, parametros, pags, memoria),
            "excel_completo": gerar_excel_completo(
                df_final, parametros, pags, memoria,
                gerar_memoria_mensal(regra, df_final, principal, juros, selic, data_inicial, fim_graca,
                                     data_final_ts, bases)),
            "csv": gerar_csv(df_final),
            "aviso_indice": data_final_ts > (bases.selic["data"].max() if tributario_ativo else ultima_data_comum),
            "ultima_indice": bases.selic["data"].max() if tributario_ativo else ultima_data_comum,
        }

# ------------------------------------------------------------------------------
# Resultado (fica em session_state para não sumir ao clicar em Download)
# ------------------------------------------------------------------------------
res = st.session_state.get("resultado")
if res:
    p = res["parametros"]
    if (p["Esfera"], p["Ano da proposta"], p.get("Natureza", "Não Tributário")) != (esfera, ano_proposta, natureza):
        st.caption("O resultado abaixo é do cálculo anterior. Clique em **Calcular** para atualizar.")
    st.divider()
    st.subheader("Resultado")
    st.caption(f"{p['Esfera']} · {p.get('Natureza', 'Não Tributário')} · {p['Regime de cálculo']} · proposta {p['Ano da proposta']} · "
               f"data-base {p['Data-base inicial']} · fim da graça {p['Fim do período de graça']} · "
               f"data final {p['Data final da dívida']}")

    if res["aviso_indice"]:
        st.warning(f"A data final é posterior ao último índice disponível "
                   f"({res.get('ultima_indice', ultima_data_comum):%m/%Y}). Para os meses sem índice foi usado o último valor existente.")

    exc = res.get("excedentes") or []
    if exc:
        fmt_rs = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        linhas = "  \n".join(f"• Pagamento {e['ordem']} ({e['mes']}): depósito {fmt_rs(e['deposito'])} × saldo devido "
                             f"{fmt_rs(e['devido'])} → **{fmt_rs(e['excedente'])} a mais**" for e in exc)
        st.error(f"⚠️ **Os depósitos superam o saldo devido em {fmt_rs(sum(e['excedente'] for e in exc))}.** "
                 f"O saldo foi zerado e o excedente não é abatido de nada. Confira os valores informados "
                 f"(principal, juros, pagamentos).  \n{linhas}")

    ultima = res["df"].iloc[-1]
    fmt = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    tem_selic = "Saldo_Selic" in res["df"].columns
    cols_m = st.columns(4 if tem_selic else 3)
    cols_m[0].metric("Saldo principal", fmt(ultima["Saldo_Principal"]))
    cols_m[1].metric("Saldo juros", fmt(ultima["Saldo_Juros"]))
    if tem_selic:
        cols_m[2].metric("Saldo Selic" if p.get("Natureza") == "Tributário" else "Saldo juros Selic",
                         fmt(ultima["Saldo_Selic"]))
    cols_m[-1].metric("Saldo total", fmt(ultima["Saldo_Total"]))

    st.dataframe(tabela_para_tela(res["df"]), use_container_width=True, hide_index=True)

    mem = res.get("memoria")
    if mem is not None and len(mem):
        n_selic = int(mem["Índice aplicado"].str.startswith("SELIC").sum())
        titulo = (f"📈 Comparação mensal com a SELIC – SELIC aplicada em {n_selic} mês(es)"
                  if n_selic else "📈 Comparação mensal com a SELIC – em nenhum mês a SELIC foi menor")
        with st.expander(titulo, expanded=bool(n_selic)):
            st.caption("Índice comparado com a SELIC: na graça, o IPCA do mês; fora da graça, "
                       "(1 + IPCA) × (1 + 0,1666%) − 1. O menor incide naquele mês. Quando a SELIC é menor, ela "
                       "incide só sobre o principal e o valor vai para o campo Selic; principal, juros e Selic não "
                       "recebem IPCA nesse mês.")
            mostrar = mem.copy()
            for c in ("IPCA", "Índice comparado", "SELIC"):
                mostrar[c] = (mostrar[c] * 100).map(lambda v: f"{v:.4f}%".replace(".", ","))
            st.dataframe(mostrar, use_container_width=True, hide_index=True)

    trib = "-TRIBUTARIO" if p.get("Natureza") == "Tributário" else ""
    nome_base = f"RELATORIO-{p['Esfera'].upper()}{trib}-PROPOSTA-{p['Ano da proposta']}"
    d1, d3, d2 = st.columns(3)
    d1.download_button("⬇️ Baixar Excel (.xlsx)", res["excel"], file_name=f"{nome_base}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary", use_container_width=True)
    if res.get("excel_completo"):
        d3.download_button("⬇️ Baixar Excel completa (memória mensal)", res["excel_completo"],
                           file_name=f"{nome_base}-COMPLETO.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True)
    d2.download_button("⬇️ Baixar CSV (formato atual)", res["csv"], file_name=f"{nome_base}.csv",
                       mime="text/csv", use_container_width=True)
