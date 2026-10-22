"""
Subnacional - Proposta 2027 (campo Juros Selic informado no formulário). V5: comparação pós-EC 136.

Graça: IPCA sobre principal, juros e Selic, cada acréscimo no próprio campo.
Após a graça, mês a mês: IPCA sobre os três + 0,1666% a.m. sobre o principal (lançado nos juros);
em qualquer mês (inclusive na graça) em que a SELIC for menor que (1+IPCA)×(1+0,1666%)−1:
SELIC só sobre o principal, lançada no campo Selic.
"""
from motores.base import JUROS_MENSAL, Regra, meses_inteiros, passo_pos_ec136, var_ipca


class Regra2027(Regra):
    esfera = "Subnacional"
    nome = "Proposta 2027"
    ano_ini, ano_fim = 2027, 2027
    usa_selic = True
    modelo_descricao = ("Graça: IPCA sobre principal, juros e juros Selic → após a graça: IPCA sobre os três "
                        "+ juros 0,1666% a.m. sobre o principal, lançados nos juros "
                         "→ mês a mês (inclusive na graça): SELIC (só principal, no campo Selic) quando for menor (graça: IPCA; fora dela: IPCA × 2% a.a.).")

    def atualizar_psj(self, p, j, s, d_ini, d_fim, graca, bases):
        t = d_ini
        while t < d_fim:
            if t < graca:
                next_t = min(d_fim, graca)
                p, j, s = passo_pos_ec136(p, j, s, bases, t, next_t, com_juros=False)
            else:
                next_t = d_fim
                p, j, s = passo_pos_ec136(p, j, s, bases, t, next_t)
            t = next_t
        return p, j, s

    def classificar(self, data_ref, last_date, graca, bases):
        if data_ref <= graca:
            return "IPCA (Graça)", var_ipca(bases, last_date, data_ref), 0.0
        m = max(last_date, graca)
        return "IPCA + JUROS", var_ipca(bases, m, data_ref), meses_inteiros(m, data_ref) * JUROS_MENSAL
