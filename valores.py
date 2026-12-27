"""
Leitura dos valores em R$ digitados ou colados pelo usuário.

É separada de fontes.para_numero, que lê os ÍNDICES: num índice, "1.007" é decimal; num campo de
valor, "150.000" são cento e cinquenta mil reais.

Regras:
  - ponto e vírgula juntos: o último separador é o decimal ("1.234,56" e "1,234.56" = 1234,56);
  - o mesmo separador repetido é de milhar ("1.234.567");
  - um ponto seguido de exatamente 3 dígitos é de milhar ("150.000"); senão é decimal ("871.04");
  - uma vírgula é decimal ("871,04"). "150,000" pode ser 150 ou 150 mil: não é aceito;
  - o que não puder ser lido com segurança vira NaN, para a tela pedir a correção.
"""
import re

NAN = float("nan")
_MILHAR = {sep: re.compile(rf"[1-9]\d{{0,2}}(?:\{sep}\d{{3}})+") for sep in ".,"}


def _inteiro(s, sep):
    """Parte inteira, com ou sem separador de milhar. None se os grupos não tiverem 3 dígitos."""
    if s.isdigit():
        return s
    return s.replace(sep, "") if _MILHAR[sep].fullmatch(s) else None


def para_valor(valor) -> float:
    """'150.000' -> 150000.0 | 'R$ 1.234,56' -> 1234.56 | '150,000' -> NaN (ambíguo)"""
    if valor is None:
        return NAN
    if isinstance(valor, (int, float)):
        return float(valor)
    s = re.sub(r"\s+", "", str(valor))
    s = re.sub(r"R\$", "", s, count=1, flags=re.IGNORECASE)
    sinal = -1.0 if s.startswith("-") else 1.0
    s = s.removeprefix("-")
    if not re.fullmatch(r"[0-9][0-9.,]*", s):
        return NAN

    if "." in s and "," in s:
        decimal = max(".,", key=s.rfind)
        milhar = "," if decimal == "." else "."
        inteiro, _, centavos = s.rpartition(decimal)
        inteiro = _inteiro(inteiro, milhar)
    elif s.count(".") == 1 and not _MILHAR["."].fullmatch(s):
        inteiro, centavos = s.split(".")
    elif s.count(",") == 1:
        if _MILHAR[","].fullmatch(s):
            return NAN
        inteiro, centavos = s.split(",")
    else:
        inteiro, centavos = _inteiro(s, "." if "." in s else ","), ""
    if inteiro is None:
        return NAN
    return sinal * float(f"{inteiro}.{centavos or 0}")
