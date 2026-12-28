import io
from datetime import date

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

from grade import (
    AZUL,
    AZUL_ESCURO,
    BRISA,
    FOLGA,
    FOLGA_TINTA,
    NOME,
    QUINTO,
    QUINTO_TINTA,
    SIGLA_DIA,
    TINT,
    TINTA,
    VERMELHO,
    BRANCO,
    _celula,
    _cor_dia,
    _eh_trabalho,
)
from feriados import feriados_no_mes
from modelo import quinto_dia_util

MESES = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)
LACUNA = "#FDE8E6"
LINHA = "#E4E4E7"


def _rgb(cor):
    return "FF" + cor.removeprefix("#").upper()


def _fill(cor):
    return PatternFill("solid", fgColor=_rgb(cor))


def _fonte(cor, negrito=False, tamanho=11):
    return Font(name="Calibri", size=tamanho, bold=negrito, color=_rgb(cor))


def _borda():
    risco = Side(style="thin", color=_rgb(LINHA))
    return Border(left=risco, right=risco, top=risco, bottom=risco)


def _colunas_dia(grade):
    colunas = []
    for coluna in grade.columns:
        if str(coluna).isdigit():
            colunas.append(coluna)
    return colunas


def baixar_agora(dados, arquivo):
    import base64

    import streamlit.components.v1 as components

    b64 = base64.b64encode(dados).decode("ascii")
    nome = str(arquivo).replace('"', "")
    components.html(
        "<!DOCTYPE html><html><body>"
        f'<a id="baixar" download="{nome}" '
        "href=\"data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,"
        f'{b64}"></a>'
        "<script>document.getElementById('baixar').click();</script>"
        "</body></html>",
        height=0,
    )


def _pintar(celula, fundo, tinta, negrito=False, tamanho=11, centro=True):
    celula.fill = _fill(fundo)
    celula.font = _fonte(tinta, negrito, tamanho)
    celula.alignment = Alignment(
        horizontal="center" if centro else "left",
        vertical="center",
    )
    celula.border = _borda()


def _escrever_escala(planilha, grade, foto):
    ano = int(foto["ano"])
    mes = int(foto["mes"])
    quinto = quinto_dia_util(ano, mes)
    feriados = dict(feriados_no_mes(ano, mes))
    colunas = _colunas_dia(grade)
    cargo = foto.get("cargo_rotulo") or "Balconistas"
    competencia = f"{MESES[mes - 1]} {ano}"
    ultima = 1 + len(colunas)

    titulo = planilha.cell(
        1,
        1,
        f"DrogaClara · Filial {foto['id_loja']} · {foto['classificacao']} · {cargo} · {competencia}",
    )
    planilha.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ultima)
    _pintar(titulo, AZUL, BRANCO, True, 14, False)
    for coluna in range(2, ultima + 1):
        _pintar(planilha.cell(1, coluna), AZUL, BRANCO, True, 14)

    canto_dia = planilha.cell(2, 1, "Dia")
    canto_num = planilha.cell(3, 1, cargo)
    _pintar(canto_dia, AZUL, BRANCO, True, 10, False)
    _pintar(canto_num, AZUL, BRANCO, True, 11, False)

    for indice, coluna in enumerate(colunas, start=2):
        dia = date(ano, mes, int(coluna))
        fundo, tinta, _titulo = _cor_dia(dia, quinto, feriados)
        _pintar(planilha.cell(2, indice, SIGLA_DIA[dia.weekday()]), fundo, tinta, True, 9)
        _pintar(planilha.cell(3, indice, int(coluna)), fundo, tinta, True, 11)

    linha = 4
    for _, serie in grade.iterrows():
        nome = str(serie["Balconista"])
        lacuna = nome.strip().lower().startswith("lacuna")
        _pintar(
            planilha.cell(linha, 1, nome),
            LACUNA if lacuna else NOME,
            TINTA,
            True,
            11,
            False,
        )
        for indice, coluna in enumerate(colunas, start=2):
            valor = "" if serie[coluna] is None else str(serie[coluna])
            fundo, tinta, _peso = _celula(valor)
            _pintar(planilha.cell(linha, indice, valor), fundo, tinta, True, 11)
        linha += 1

    _pintar(planilha.cell(linha, 1, "Trabalhando"), AZUL, BRANCO, True, 11, False)
    for indice, coluna in enumerate(colunas, start=2):
        total = sum(1 for valor in grade[coluna] if _eh_trabalho(valor))
        _pintar(planilha.cell(linha, indice, total), TINT, AZUL, True, 11)
    linha += 2

    legenda = (
        (BRISA, AZUL, "T", "turno"),
        (FOLGA, FOLGA_TINTA, "DSR", "descanso"),
        (VERMELHO, BRANCO, "FER", "férias"),
        (QUINTO, QUINTO_TINTA, "FB", "banco de horas"),
        (AZUL_ESCURO, BRANCO, "sáb", ""),
        (VERMELHO, BRANCO, "dom / feriado", ""),
        (QUINTO, QUINTO_TINTA, "5º útil", ""),
        (LACUNA, TINTA, "Lacuna", "pessoa que falta"),
    )
    for fundo, tinta, marca, texto in legenda:
        _pintar(planilha.cell(linha, 1, marca), fundo, tinta, True, 10, False)
        planilha.cell(linha, 2, texto)
        planilha.merge_cells(start_row=linha, start_column=2, end_row=linha, end_column=4)
        linha += 1

    planilha.column_dimensions["A"].width = 24
    for indice in range(2, ultima + 1):
        planilha.column_dimensions[get_column_letter(indice)].width = 5.2
    planilha.row_dimensions[1].height = 22
    planilha.freeze_panes = "B4"
    planilha.print_title_rows = "1:3"
    planilha.page_setup.orientation = "landscape"
    planilha.page_setup.paperSize = planilha.PAPERSIZE_A4
    planilha.page_setup.fitToWidth = 1
    planilha.page_setup.fitToHeight = 1
    planilha.page_setup.horizontalCentered = True
    planilha.sheet_properties.pageSetUpPr.fitToPage = True
    planilha.page_margins = PageMargins(left=0.4, right=0.4, top=0.4, bottom=0.4, header=0.2, footer=0.2)
    planilha.sheet_view.showGridLines = False
    planilha.oddFooter.center.text = "DrogaClara · Escala 5x2"
    planilha.print_options.horizontalCentered = True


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
        _escrever_escala(escritor.book.create_sheet("Escala"), grade, foto)
    return buffer.getvalue()


def nome_arquivo(foto, codigo=None):
    cargo = foto.get("cargo") or "balconista"
    base = f"escala_filial{foto['id_loja']}_{cargo}_{foto['ano']}-{int(foto['mes']):02d}"
    if codigo:
        base = f"{base}_{codigo}"
    return f"{base}.xlsx"
