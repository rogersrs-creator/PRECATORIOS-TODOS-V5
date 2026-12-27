"""
Precatórios NACIONAIS (União).

Até a EC 136/2025 as regras são iguais às dos subnacionais, com duas diferenças:
  - o índice de correção do período antigo é o IPCA-E sem TR (base IPCAE_SEM_TR), no lugar do
    IPCA-15, que tem TR em um período e continua valendo só para os subnacionais;
  - o IPCA + juros 0,1666% a.m. começa um mês depois (marco 01/09/2025):
      SELIC simples até a variação de agosto/2025;
      IPCA a partir da variação de setembro/2025 (aplicada em outubro).

Cada motor nacional herda o motor subnacional da mesma faixa e troca apenas o marco e o índice.
Período de graça: mesma tabela GRACA das propostas subnacionais.
"""
from motores.base import MARCO_INICIO_IPCA_NACIONAL
from motores.subnacional.ate_2017 import RegraAte2017
from motores.subnacional.p2018_2020 import Regra2018a2020
from motores.subnacional.p2021_2024 import Regra2021a2024
from motores.subnacional.p2025_2026 import Regra2025a2026
from motores.subnacional.p2027 import Regra2027


def _com_ipcae(bases):
    """Mesmas bases, com o IPCA-E sem TR no lugar do IPCA-15."""
    return bases._replace(ipca15=bases.ipcae)


def _nacional(base_cls):
    def atualizar_psj(self, p, j, s, d_ini, d_fim, graca, bases):
        return base_cls.atualizar_psj(self, p, j, s, d_ini, d_fim, graca, _com_ipcae(bases))

    def classificar(self, data_ref, last_date, graca, bases):
        fase, taxa_idx, taxa_jur = base_cls.classificar(self, data_ref, last_date, graca, _com_ipcae(bases))
        return fase.replace("IPCA-15", "IPCA-E"), taxa_idx, taxa_jur

    return type(base_cls.__name__ + "Nacional", (base_cls,), {
        "esfera": "Nacional",
        "marco_ipca": MARCO_INICIO_IPCA_NACIONAL,
        "modelo_descricao": base_cls.modelo_descricao.replace("IPCA-15", "IPCA-E sem TR"),
        "atualizar_psj": atualizar_psj,
        "classificar": classificar,
    })


NacionalAte2017 = _nacional(RegraAte2017)
Nacional2018a2020 = _nacional(Regra2018a2020)
Nacional2021a2024 = _nacional(Regra2021a2024)
Nacional2025a2026 = _nacional(Regra2025a2026)
Nacional2027 = _nacional(Regra2027)

REGRAS = [
    NacionalAte2017(),
    Nacional2018a2020(),
    Nacional2021a2024(),
    Nacional2025a2026(),
    Nacional2027(),
]
