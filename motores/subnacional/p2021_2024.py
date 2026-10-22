"""Subnacional - Propostas 2021 a 2024 (origem: PREC-EXTRA-2021-2024.py). V5: campo Selic + comparação pós-EC 136."""
from motores.base import (JUROS_MENSAL, Regra, meses_inteiros, passo_correcao, passo_pos_ec136,
                          passo_selic_simples, var_ipca, var_ipca15, var_selic)


class Regra2021a2024(Regra):
    esfera = "Subnacional"
    nome = "Propostas 2021 a 2024"
    ano_ini, ano_fim = 2021, 2024
    modelo_descricao = ("Graça: IPCA-15 → fim da graça a {fim_selic}: SELIC simples (sem poupança) "
                        "→ a partir de {ini_ipca}: IPCA + juros 0,1666% a.m. "
                         "→ a partir de {ini_ipca}, mês a mês (inclusive na graça): aplica-se a SELIC (só sobre o principal, lançada no campo Selic) quando for menor (graça: IPCA; fora dela: IPCA × 2% a.a.).")

    def atualizar_psj(self, p, j, s, d_ini, d_fim, graca, bases):
        t = d_ini
        while t < d_fim:
            if t < graca:
                next_t = min(d_fim, graca)
                p, j = passo_correcao(p, j, var_ipca15(bases, t, next_t))
            elif t < self.marco_ipca:
                next_t = min(d_fim, self.marco_ipca)
                p, j = passo_selic_simples(p, j, var_selic(bases, t, next_t))
            else:
                next_t = d_fim
                p, j, s = passo_pos_ec136(p, j, s, bases, t, next_t)
            t = next_t
        return p, j, s

    def classificar(self, data_ref, last_date, graca, bases):
        if data_ref <= graca:
            return "IPCA-15 (Graça)", var_ipca15(bases, last_date, data_ref), 0.0
        if data_ref <= self.marco_ipca:
            m = max(last_date, graca)
            return "SELIC SIMPLES", var_selic(bases, m, data_ref), 0.0
        m = max(last_date, max(self.marco_ipca, graca))
        return "IPCA + JUROS", var_ipca(bases, m, data_ref), meses_inteiros(m, data_ref) * JUROS_MENSAL
