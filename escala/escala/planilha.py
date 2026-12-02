import io

import pandas as pd


def bytes_excel(grade, foto, codigo=None):
    capa = pd.DataFrame(
        [
            {
                "Código": codigo or "",
                "Filial": foto["id_loja"],
                "Classificação": foto["classificacao"],
                "Ano": foto["ano"],
                "Mês": foto["mes"],
                "Cargo": foto.get("cargo_rotulo") or "Balconistas",
                "Horas de trabalho": foto.get("horas_trabalho", ""),
                "Presença do turno": foto.get("presenca", ""),
                "Equipe": foto["qtd_balconistas"],
                "Abertura": foto["min_simultaneos"],
                "Fechamento": foto["min_fechamento"]
                if foto.get("min_fechamento") is not None
                else foto["min_simultaneos"],
                "Abertura domingo": foto["min_simultaneos_domingo"]
                if foto["min_simultaneos_domingo"] is not None
                else "",
                "Fechamento domingo": foto["min_fechamento_domingo"]
                if foto.get("min_fechamento_domingo") is not None
                else "",
                "Simultâneos": foto.get("simultaneos", ""),
                "Simultâneos domingo": foto["simultaneos_domingo"]
                if foto.get("simultaneos_domingo") is not None
                else "",
                "Disponíveis no domingo": foto["qtd_domingo"]
                if foto.get("qtd_domingo") is not None
                else "",
                "Dia de pico": foto["dia_pico"],
                "Turno de pico": foto["turno_pico"],
            }
        ]
    )
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as escritor:
        capa.to_excel(escritor, sheet_name="Capa", index=False)
        grade.to_excel(escritor, sheet_name="Escala", index=False)
    return buffer.getvalue()


def nome_arquivo(foto, codigo=None):
    cargo = foto.get("cargo") or "balconista"
    base = f"escala_filial{foto['id_loja']}_{cargo}_{foto['ano']}-{int(foto['mes']):02d}"
    if codigo:
        base = f"{base}_{codigo}"
    return f"{base}.xlsx"
