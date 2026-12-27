# Precatórios V5

App Streamlit que atualiza precatórios subnacionais e nacionais, tributários e do FUNDEF. O responsável é o Rogers. Responda em português, em linguagem simples, e explique a mudança pelo efeito no valor calculado.

O `README.md` descreve cada regime em detalhe. Este arquivo traz o que não pode ser quebrado e como conferir.

## Antes de mexer em cálculo

- **Critério de cálculo é decisão do Rogers.** Não mude índice, marco, juros, ordem das operações ou arredondamento por conta própria, nem para seguir uma norma. Mostre a diferença em R$ e pergunte.
- **A V6 (`precatorios-todos-v6`) é a referência.** Se V5 e V6 divergirem num critério, vale a V6, mesmo sem norma que o justifique. A V6 é só para leitura: não altere nada nela.
- Diferença entre a norma e a prática da época não é, por si só, defeito do app.

Já decidido, não levantar de novo:

- Na fase EC 113, depois de um pagamento, a SELIC incide também sobre a SELIC já lançada nos juros. Fica assim.
- Nacionais usam IPCA-E **sem TR** onde os subnacionais usam IPCA-15.

## Regras de cálculo

Não tributários, por ano da proposta. "Marco" é 01/08/2025 nos subnacionais e 01/09/2025 nos nacionais (`motores/base.py`).

| Proposta | Na graça | Da graça ao marco | Depois do marco |
|---|---|---|---|
| até 2017 | IPCA-15 | IPCA-15 até 11/2021, depois SELIC | IPCA + juros × SELIC |
| 2018 a 2020 | IPCA-15 | IPCA-15 + poupança até 11/2021, depois SELIC | IPCA + juros × SELIC |
| 2021 a 2024 | IPCA-15 | SELIC | IPCA + juros × SELIC |
| 2025 e 2026 | IPCA-15 até o marco, depois IPCA × SELIC | não ocorre: a graça termina depois do marco | IPCA + juros × SELIC |
| 2027 | IPCA × SELIC | não ocorre | IPCA + juros × SELIC |

- **SELIC antes do marco:** simples, sobre principal + juros, lançada nos juros.
- **Depois do marco, mês a mês, vale o menor:** na graça, IPCA × SELIC; fora dela, (1 + IPCA) × (1 + 0,1666%) − 1 × SELIC. No empate, ou sem índice publicado, vale o IPCA (com juros, fora da graça).
  - Se a SELIC for menor: incide só sobre o principal e vai para o campo Selic. Nada recebe IPCA nesse mês.
  - Se não: IPCA sobre principal, juros e Selic; fora da graça, mais 0,1666% a.m. sobre o principal corrigido, lançado nos juros.
- **Campo Selic inicial:** obrigatório na proposta 2027, opcional nos tributários, zero nas demais.
- **Tributários:** SELIC simples só sobre o principal, desde a data-base do próprio precatório. Sem graça e sem comparação.
- **FUNDEF** (`fundef/`): motor Nacional, parcelas de 40%, 30% e 30%, uma única graça. Detalhes em `fundef/README.md`.
- **Pagamentos:** abatidos na proporção de principal, juros e Selic. O saldo não fica negativo; o excedente gera aviso.
- **Datas:** sempre dia 1º, sem pro rata. Na base, a linha de 01/MM traz a variação do mês **anterior**.
- Não há arredondamento no meio da conta.

## Cuidados no código

- Os motores nacionais herdam dos subnacionais (`motores/nacional/__init__.py`): mudar um subnacional muda também o nacional.
- Regime ou índice novo: `atualizar_psj` (a conta) e `classificar` (o rótulo e as taxas do relatório) precisam mudar juntos.
- Valores em R$ são lidos por `valores.para_valor`; índices, por `fontes.para_numero`. Não troque: `150.000` é 150 mil num valor, e `1.007` é decimal num índice.
- A coluna "Valor Depositado" é de texto de propósito: a coluna numérica do Streamlit lê `12.500,00` como 12,5.
- O app publicado lê os índices do Google Sheets (`config.py` ou Secrets). Os CSVs de `dados/` são reserva e servem aos testes; podem estar mais antigos.
- Não inclua número de processo nem nome de parte em arquivos, casos de teste, commits ou PRs.

## Como testar

Rode da raiz, depois de `pip install -r requirements.txt`. Tudo usa os CSVs de `dados/` e leva poucos segundos.

```bash
python conferencia_valores.py          # leitura dos valores em R$
python -m fundef.conferencia_fundef    # FUNDEF

# índices e casos homologados de conferencia/ (o mesmo que a página de conferência do app)
python - <<'PY'
import conferencia as c
from fontes import carregar_todas
from motores import Bases, processar_esteira, regra_para
b, graca, _ = carregar_todas({})
bases = Bases(*b)
resumo_bases, problemas = c.verificar_bases(bases)
casos = [c.ler_relatorio(f) for f in c.listar_casos()]
resumo, _ = c.rodar_todos(casos, bases, graca, regra_para, processar_esteira)
print(resumo_bases.to_string(), problemas.to_string(), resumo.to_string(), sep="\n\n")
ok = problemas.empty and resumo["Situação"].str.startswith("✅").all()
print("\nTUDO CONFERE" if ok else "\nHÁ DIVERGÊNCIA")
raise SystemExit(not ok)
PY
```

- Mudou cálculo ou índice: rode os três. Mudou tela: abra também com `streamlit run app.py` e teste a página FUNDEF.
- Os casos de `conferencia/` são relatórios gerados pelo próprio app. Eles mostram que o resultado **mudou**, mas não provam sozinhos que a conta está certa.
- Se um caso divergir, não troque o arquivo esperado nem aumente a tolerância. Mostre ao Rogers o valor antes e depois.
- Uma mudança que não deveria afetar cálculo precisa dar diferença zero.

## Publicação

O Streamlit Cloud publica a partir da `main`: mesclar um PR muda o app em uso. Trabalhe em outro branch, abra um PR e deixe a mesclagem para o Rogers.
