# Motor FUNDEF (rotina separada)

Cálculo dos precatórios da complementação da União ao FUNDEF, pagos em **3 parcelas anuais**
de **40%, 30% e 30%** (EC 114/2021, art. 4º; Res. CJF 983/2026, art. 48).

**Não altera nenhuma parte do app principal.** Só lê `motores/`, `fontes.py`, `validacao.py`
e `config.py`, e usa as mesmas bases de índices e a mesma tabela GRACA.

## Regras

- Atualização pelo regime geral da **União** (motor Nacional da proposta): IPCA-15 até 09/2025,
  IPCA depois; SELIC só sobre o principal, no campo Selic, nos meses em que for menor
  (Prov. CNJ 207/2025, art. 2º, III).
- **Uma única graça** para o precatório, a da tabela GRACA da proposta.
- **1ª parcela**: paga na graça, só correção.
- **2ª e 3ª parcelas**: correção + juros de 2% a.a. (0,1666% a.m.) desde o fim da graça, ou seja,
  desde janeiro do ano em que vence a 2ª parcela (decisão de 30/11/2026).
- Os 2% incidem **só sobre o principal** corrigido (Prov. CNJ 207/2025, art. 2º, II).
- Parcela = percentual × valor integral atualizado até o mês do pagamento. Com amortização
  proporcional, o motor calcula 40% do saldo, depois 50% e, por fim, 100%.
- A SELIC do período administrativo (data-base do juízo até a inscrição) entra no campo Juros.

## Arquivos

| Arquivo | Função |
|---|---|
| `fundef/motor.py` | `calcular_fundef(...)` e `cronograma(...)` |
| `fundef/conferencia_fundef.py` | confere o motor com os casos já validados (`python -m fundef.conferencia_fundef`) |
| `pages/FUNDEF.py` | página FUNDEF do app V5 (menu lateral) |

A página entra no **mesmo app** da V5 pela pasta `pages/` (recurso padrão do Streamlit): no
Streamlit Cloud basta o **reboot**. O `app.py` e os demais arquivos não foram alterados; o menu
lateral passa a mostrar "app" (tela atual) e "FUNDEF". Os Secrets `[planilhas]` são os mesmos.

## Conferência (bases dos CSVs até 09/2026)

| Caso | Motor | Esperado |
|---|---|---|
| Exemplo prop. 2025 – 1ª parcela 03/2025 | 522.939,85 | 522.939,85 |
| Exemplo prop. 2025 – 2ª parcela 03/2026 | 409.219,99 | 409.219,99 |
| Exemplo prop. 2025 – 3ª parcela em 09/2026 | 420.950,68 | 420.950,68 |
| Processo prop. 2026 – valor integral 03/2026 | 337.573,29 | 337.573,28 (Secretaria trunca) |
| Processo prop. 2026 – 1ª parcela 40% | 135.029,32 | 135.029,31 (trunca) |
| Processo prop. 2026 – saldo em 09/2026 | 206.700,89 | 206.700,89 |
| Planilha "FUNDEF 2025 em 03/2026" – 2ª parcela | 8.041.727,80 | 8.041.727,80 |

## Limites

- Um depósito por parcela (máximo 3). Depósito diferente do devido gera aviso; a diferença fica no saldo.
- Parcela paga fora do ano de vencimento, ou 1ª parcela após a graça, gera aviso para conferência.
- Honorários contratuais (só sobre juros, Res. CJF 983/2026, art. 48, § 2º) não são destacados.
