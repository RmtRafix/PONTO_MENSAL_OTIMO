from datetime import date
from html import escape
from pathlib import Path

import pandas as pd
import streamlit.components.v1 as components

from feriados import feriados_no_mes
from modelo import DIAS_SEMANA, quinto_dia_util

_EDITOR = components.declare_component(
    "grade_editavel",
    path=str(Path(__file__).resolve().parent / "componentes" / "grade_editavel"),
)


AZUL = "#173989"
AZUL_ESCURO = "#112B67"
TINTA = "#0F1C3F"
LINHA = "#E4E4E7"
BRISA = "#E6F4FB"
TINT = "#DCE5F9"
FOLGA = "#1F9D55"
FOLGA_TINTA = "#FFFFFF"
QUINTO = "#FFF0DB"
QUINTO_TINTA = "#5C3000"
VERMELHO = "#D0261E"
BRANCO = "#FFFFFF"
NOME = "#F4F7FC"
SIGLA_DIA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _eh_folga(valor):
    texto = str(valor).strip().upper()
    return texto in ("", "F", "DSR", "FER", "FB", "FOLGA") or texto.startswith("FOLGA")


def _eh_trabalho(valor):
    return not _eh_folga(valor)


def _celula(valor):
    texto = str(valor).strip().upper()
    if texto == "FER":
        return VERMELHO, BRANCO, "700"
    if texto == "FB":
        return QUINTO, QUINTO_TINTA, "700"
    if _eh_folga(valor) and str(valor).strip() not in ("",):
        return FOLGA, FOLGA_TINTA, "700"
    if isinstance(valor, str) and valor.startswith("T") and valor[1:].isdigit():
        return BRISA, AZUL, "600"
    return BRANCO, TINTA, "400"


def _cor_dia(dia, quinto, feriados):
    nome_feriado = feriados.get(dia)
    if dia.weekday() == 6 or nome_feriado:
        fundo, texto = VERMELHO, BRANCO
    elif dia.weekday() == 5:
        fundo, texto = AZUL_ESCURO, BRANCO
    elif quinto is not None and dia == quinto:
        fundo, texto = QUINTO, QUINTO_TINTA
    else:
        fundo, texto = AZUL, BRANCO
    titulo = DIAS_SEMANA[dia.weekday()]
    if nome_feriado:
        titulo = f"{titulo} · {nome_feriado}"
    return fundo, texto, titulo


def _canto(rotulo, z):
    return (
        "<th style='position:sticky;left:0;z-index:"
        f"{z};background:{AZUL};color:{BRANCO};text-align:left;padding:4px 10px;"
        f"border:1px solid {AZUL_ESCURO};font-weight:600;'>{escape(rotulo)}</th>"
    )


def _th_dia(conteudo, fundo, texto, titulo, miudo):
    tamanho = "10px" if miudo else "13px"
    return (
        f"<th title='{escape(titulo)}' "
        f"style='background:{fundo};color:{texto};padding:4px 0;"
        f"border:1px solid {LINHA};text-align:center;min-width:36px;"
        f"font-weight:600;font-size:{tamanho};'>{escape(conteudo)}</th>"
    )


def linha_trabalhando(df_mes):
    linha = {"Balconista": "Trabalhando"}
    for coluna in df_mes.columns:
        if not str(coluna).isdigit():
            continue
        linha[coluna] = sum(1 for valor in df_mes[coluna] if _eh_trabalho(valor))
    return pd.DataFrame([linha])


def editor_colorido(
    df_mes,
    ano,
    mes,
    colunas,
    nome_coluna,
    key,
    chave_local,
    salvar_desabilitado=False,
    mostrar_validar=True,
):
    # A edição fica no navegador. O Python só recebe a grade quando um botão pede.
    quinto = quinto_dia_util(ano, mes)
    feriados = dict(feriados_no_mes(ano, mes))
    por_coluna = {item["coluna"]: item for item in colunas}
    cabecalhos = []
    for coluna in df_mes.columns:
        if coluna in ("Balconista", "Excluir", "Funcao"):
            continue
        dia = date(ano, mes, int(coluna))
        fundo, texto, titulo = _cor_dia(dia, quinto, feriados)
        spec = por_coluna[str(coluna)]
        cabecalhos.append({
            "coluna": str(coluna),
            "sigla": SIGLA_DIA[dia.weekday()],
            "numero": str(coluna),
            "titulo": titulo,
            "ajuda": spec.get("ajuda") or titulo,
            "fundo": fundo,
            "texto": texto,
            "opcoes": list(spec["opcoes"]),
            "desabilitada": bool(spec.get("desabilitada")),
        })
    linhas = []
    for _, serie in df_mes.iterrows():
        nome = str(serie["Balconista"])
        linhas.append({
            "nome": nome,
            "lacuna": nome.strip().lower().startswith("lacuna"),
            "excluir": bool(serie["Excluir"]) if "Excluir" in df_mes.columns else False,
            "dias": {
                str(coluna): str(serie[coluna]).strip()
                for coluna in df_mes.columns
                if coluna not in ("Balconista", "Excluir", "Funcao")
            },
        })
    return _EDITOR(
        nome_coluna=nome_coluna,
        colunas=cabecalhos,
        linhas=linhas,
        chave_local=chave_local,
        salvar_desabilitado=bool(salvar_desabilitado),
        mostrar_validar=bool(mostrar_validar),
        default=None,
        key=key,
    )


def grade_do_editor(valor, base):
    if not valor or "linhas" not in valor or len(valor["linhas"]) != len(base):
        return base
    saida = base.copy().reset_index(drop=True)
    for indice, linha in enumerate(valor["linhas"]):
        if "Excluir" in saida.columns:
            saida.at[indice, "Excluir"] = bool(linha.get("excluir"))
        for coluna, celula in (linha.get("dias") or {}).items():
            if coluna in saida.columns:
                saida.at[indice, coluna] = str(celula).strip()
    return saida


def tabela_mensal(df_mes, ano, mes):
    quinto = quinto_dia_util(ano, mes)
    feriados = dict(feriados_no_mes(ano, mes))
    dias = []
    numeros = []
    for coluna in df_mes.columns:
        if not str(coluna).isdigit():
            continue
        dia = date(ano, mes, int(coluna))
        fundo, texto, titulo = _cor_dia(dia, quinto, feriados)
        dias.append(_th_dia(SIGLA_DIA[dia.weekday()], fundo, texto, titulo, True))
        numeros.append(_th_dia(str(coluna), fundo, texto, titulo, False))
    cabecalho_dia = _canto("Dia", 3) + "".join(dias)
    cabecalho_num = _canto("Balconista", 2) + "".join(numeros)

    linhas = []
    for _, serie in df_mes.iterrows():
        nome = str(serie["Balconista"])
        fundo_nome = "#FDE8E6" if nome.strip().lower().startswith("lacuna") else NOME
        celulas = [
            "<td style='position:sticky;left:0;z-index:1;background:"
            f"{fundo_nome};color:{TINTA};text-align:left;padding:5px 10px;"
            f"border:1px solid {LINHA};font-weight:600;white-space:nowrap;'>"
            f"{escape(nome)}</td>"
        ]
        for coluna in df_mes.columns:
            if not str(coluna).isdigit():
                continue
            valor = str(serie[coluna])
            fundo, texto, peso = _celula(valor)
            celulas.append(
                f"<td style='background:{fundo};color:{texto};text-align:center;"
                f"padding:5px 0;border:1px solid {LINHA};font-weight:{peso};"
                f"font-size:12px;'>{escape(valor)}</td>"
            )
        linhas.append(f"<tr>{''.join(celulas)}</tr>")

    totais = [
        "<td style='position:sticky;left:0;z-index:1;background:"
        f"{AZUL};color:{BRANCO};text-align:left;padding:5px 10px;"
        f"border:1px solid {AZUL_ESCURO};font-weight:700;white-space:nowrap;'>Trabalhando</td>"
    ]
    for coluna in df_mes.columns:
        if not str(coluna).isdigit():
            continue
        total = sum(1 for valor in df_mes[coluna] if _eh_trabalho(valor))
        totais.append(
            f"<td style='background:{TINT};color:{AZUL};text-align:center;"
            f"padding:5px 0;border:1px solid {LINHA};font-weight:700;"
            f"font-size:12px;'>{total}</td>"
        )
    linhas.append(f"<tr>{''.join(totais)}</tr>")

    legenda = (
        "<div style='display:flex;flex-wrap:wrap;gap:8px 14px;margin-top:8px;"
        f"color:{TINTA};font-size:12px;'>"
        f"<span style='background:{BRISA};color:{AZUL};padding:0 6px;border-radius:4px;'>T</span> turno"
        f"<span style='background:{FOLGA};color:{FOLGA_TINTA};padding:0 6px;border-radius:4px;'>DSR</span> descanso"
        f"<span style='background:{VERMELHO};color:{BRANCO};padding:0 6px;border-radius:4px;'>FER</span> férias"
        f"<span style='background:{QUINTO};color:{QUINTO_TINTA};padding:0 6px;border-radius:4px;'>FB</span> banco de horas"
        f"<span style='background:{AZUL_ESCURO};color:{BRANCO};padding:0 6px;border-radius:4px;'>sáb</span>"
        f"<span style='background:{VERMELHO};color:{BRANCO};padding:0 6px;border-radius:4px;'>dom / feriado</span>"
        f"<span style='background:{QUINTO};color:{QUINTO_TINTA};padding:0 6px;border-radius:4px;'>5º útil</span>"
        f"<span style='background:#FDE8E6;color:{TINTA};padding:0 6px;border-radius:4px;'>Lacuna</span> pessoa que falta"
        "</div>"
    )
    return (
        "<div style='overflow-x:auto;max-width:100%;background:#fff;"
        f"border:1px solid {LINHA};border-radius:10px;padding:4px;'>"
        "<table style='border-collapse:collapse;font-size:13px;white-space:nowrap;width:100%;'>"
        f"<thead><tr>{cabecalho_dia}</tr><tr>{cabecalho_num}</tr></thead>"
        f"<tbody>{''.join(linhas)}</tbody>"
        "</table></div>"
        + legenda
    )
