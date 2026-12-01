from datetime import date

import pandas as pd
import streamlit as st

from banco import salvar_escala
from feriados import feriados_no_mes
from grade import SIGLA_DIA, tabela_mensal
from modelo import detalhe_do_dia, diagnosticar_escala, gerar_escala_mensal, quinto_dia_util
from painel import MESES, painel_loja
from planilha import bytes_excel, nome_arquivo


def _foto(parametros):
    return {
        "id_loja": parametros["id_loja"],
        "classificacao": parametros["classificacao"],
        "qtd_balconistas": parametros["qtd_balconistas"],
        "min_simultaneos": parametros["min_simultaneos"],
        "min_simultaneos_domingo": parametros["min_simultaneos_domingo"],
        "min_fechamento": parametros["min_fechamento"],
        "min_fechamento_domingo": parametros["min_fechamento_domingo"],
        "simultaneos": parametros["simultaneos"],
        "simultaneos_domingo": parametros["simultaneos_domingo"],
        "dia_pico": parametros["dia_pico"],
        "turno_pico": parametros["turno_pico"],
        "ano": parametros["ano"],
        "mes": parametros["mes"],
        "travar": parametros["travar"],
    }


def _diferente(foto, parametros):
    return any(foto.get(chave) != parametros.get(chave) for chave in foto)


def _nome_padrao(indice):
    return f"Balconista {indice}"


def _texto_nome(valor, indice):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return _nome_padrao(indice)
    texto = str(valor).strip()
    return texto or _nome_padrao(indice)


def _preparar_nomes(qtd):
    guardados = st.session_state.get("nomes_balconistas")
    nomes = list(guardados) if isinstance(guardados, list) else []
    if len(nomes) < qtd:
        nomes.extend(_nome_padrao(indice) for indice in range(len(nomes) + 1, qtd + 1))
    return [_texto_nome(valor, indice) for indice, valor in enumerate(nomes[:qtd], 1)]


def _nomes_editados(qtd):
    quadro = pd.DataFrame({"Nome": _preparar_nomes(qtd)})
    editado = st.data_editor(
        quadro,
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        key=f"editor_nomes_{qtd}",
        column_config={
            "Nome": st.column_config.TextColumn(
                "Balconista",
                help="Começa como Balconista 1, Balconista 2… Troque pelo nome da pessoa.",
                required=True,
            )
        },
    )
    nomes = [_texto_nome(valor, indice) for indice, valor in enumerate(editado["Nome"], 1)]
    st.session_state["nomes_balconistas"] = nomes
    return nomes


def _com_nomes(grade, nomes):
    if len(grade) != len(nomes):
        return grade
    saida = grade.copy()
    saida["Balconista"] = nomes
    return saida


def _colunas_dia(grade):
    return [coluna for coluna in grade.columns if coluna != "Balconista"]


def _aplicar_edicao(gerada, editado):
    base = gerada["grade"]
    for coluna in _colunas_dia(base):
        if coluna not in editado.columns:
            continue
        base[coluna] = [str(valor).strip() for valor in editado[coluna]]
    gerada["grade"] = base
    return base


def _turnos_iguais(grade, salva):
    if grade is None or salva is None or len(grade) != len(salva):
        return False
    for coluna in _colunas_dia(grade):
        if coluna not in salva.columns:
            return False
        atual = [str(valor).strip() for valor in grade[coluna]]
        anterior = [str(valor).strip() for valor in salva[coluna]]
        if atual != anterior:
            return False
    return True


def _assinatura(grade):
    colunas = _colunas_dia(grade)
    return tuple(tuple(str(serie[coluna]).strip() for coluna in colunas) for _, serie in grade.iterrows())


def _rotulo_coluna(dia, quinto, feriados):
    if dia in feriados:
        marca = "Fer"
    elif dia.weekday() == 6:
        marca = "Dom"
    elif dia.weekday() == 5:
        marca = "Sáb"
    elif quinto is not None and dia == quinto:
        marca = "5º"
    else:
        marca = SIGLA_DIA[dia.weekday()]
    return f"{dia.day} {marca}"


def _config_grade(grade, foto, regras):
    quinto = quinto_dia_util(foto["ano"], foto["mes"])
    feriados = dict(feriados_no_mes(foto["ano"], foto["mes"]))
    config = {
        "Balconista": st.column_config.TextColumn("Balconista", disabled=True),
    }
    for coluna in _colunas_dia(grade):
        dia = date(foto["ano"], foto["mes"], int(coluna))
        detalhe = detalhe_do_dia(foto["classificacao"], dia, regras)
        linhas = []
        if detalhe["horario"] is None:
            linhas.append(f"{detalhe['nome']}: loja fechada")
        else:
            linhas.append(f"{detalhe['nome']}: {detalhe['horario'][0]} às {detalhe['horario'][1]}")
            for codigo in detalhe["turnos"]:
                linhas.append(f"{codigo}: {detalhe['faixas'].get(codigo, codigo)}")
        if dia in feriados:
            linhas.append(feriados[dia])
        linhas.append("F: folga")
        config[coluna] = st.column_config.SelectboxColumn(
            _rotulo_coluna(dia, quinto, feriados),
            options=detalhe["opcoes"],
            required=True,
            disabled=detalhe["opcoes"] == ["F"],
            help=" · ".join(linhas),
        )
    return config


def _mostrar_diagnostico(diag):
    if diag["erros"]:
        st.error("A escala quebrou regra dura.\n\n" + "\n\n".join(f"- {item}" for item in diag["erros"]))
    if diag["avisos"]:
        st.warning("Preferência fora do combinado.\n\n" + "\n\n".join(f"- {item}" for item in diag["avisos"]))
    for nota in diag["notas"]:
        st.caption(nota)
    if not diag["erros"] and not diag["avisos"]:
        st.success("A escala está dentro das regras ligadas agora.")


parametros = painel_loja(mensal=True)

st.caption(
    "Cada linha é um balconista e cada coluna é um dia do mês. "
    "A célula só aceita um turno daquele dia ou F. "
    "O horário de cada turno fica na barra lateral e no texto de ajuda da coluna. "
    "Valide depois de editar. Salvar grava mesmo se a validação apontar regra quebrada."
)

if parametros["dia_pico"] is None:
    st.error(
        "Esta filial não tem venda no datalake provisório, "
        "então o dia e o turno de pico não fecham."
    )
    st.stop()

competencia = f"{MESES[parametros['mes'] - 1]} {parametros['ano']}"
coluna_loja, coluna_class, coluna_comp, coluna_equipe, coluna_pico = st.columns(5)
coluna_loja.metric("Filial", parametros["id_loja"])
coluna_class.metric("Classificação", parametros["classificacao"])
coluna_comp.metric("Competência", competencia)
coluna_equipe.metric("Balconistas", parametros["qtd_balconistas"])
coluna_pico.metric("Pico", f"{parametros['dia_pico']} · {parametros['turno_pico']}")

st.caption("Os nomes começam em Balconista 1, Balconista 2… Escreva o nome da pessoa na linha.")
nomes = _nomes_editados(parametros["qtd_balconistas"])

caixa_botoes = st.container()
caixa_grade = st.container()

gerada = st.session_state.get("escala_gerada")
grade_tela = None
if gerada:
    with caixa_grade:
        foto = gerada["parametros"]
        if len(nomes) == len(gerada["grade"]):
            grade_tela = _com_nomes(gerada["grade"], nomes)
        else:
            grade_tela = gerada["grade"]
        if _diferente(foto, parametros):
            st.warning(
                "A barra lateral mudou depois da geração. "
                "A grade usa a filial, a equipe e a competência de quando ela foi gerada."
            )
        editado = st.data_editor(
            grade_tela,
            num_rows="fixed",
            hide_index=True,
            width="stretch",
            key=f"grade_mensal_{gerada.get('versao', 0)}",
            column_config=_config_grade(grade_tela, foto, gerada.get("regras")),
        )
        _aplicar_edicao(gerada, editado)
        st.session_state["escala_gerada"] = gerada
        if len(nomes) == len(gerada["grade"]):
            grade_tela = _com_nomes(gerada["grade"], nomes)
        else:
            grade_tela = gerada["grade"]
        st.caption(
            "T1 abre a loja. O último turno fecha. Os do meio começam perto da abertura, "
            "para o almoço pegar a equipe ainda no piso e o fechamento ficar no mínimo."
        )
        with st.expander("Grade colorida"):
            st.html(tabela_mensal(grade_tela, foto["ano"], foto["mes"]))

foto_tela = gerada["parametros"] if gerada else None
ja_salva = bool(
    gerada
    and gerada.get("codigo")
    and gerada.get("nomes_salvos") == nomes
    and foto_tela is not None
    and not _diferente(foto_tela, parametros)
    and _turnos_iguais(gerada["grade"], gerada.get("grade_salva"))
)
arquivo = None
nome_xls = "escala.xlsx"
if grade_tela is not None and foto_tela is not None:
    codigo_arquivo = gerada.get("codigo") if ja_salva else None
    arquivo = bytes_excel(grade_tela, foto_tela, codigo_arquivo)
    nome_xls = nome_arquivo(foto_tela, codigo_arquivo)

with caixa_botoes:
    botao_gerar, botao_validar, botao_salvar, botao_exportar = st.columns(4)
    gerar = botao_gerar.button(
        "Gerar",
        type="primary",
        icon=":material/play_arrow:",
        width="stretch",
        key="gerar_mensal",
    )
    validar = botao_validar.button(
        "Validar",
        type="primary",
        icon=":material/rule:",
        width="stretch",
        key="validar_mensal",
        disabled=grade_tela is None,
    )
    salvar = botao_salvar.button(
        "Salvar",
        type="primary",
        icon=":material/save:",
        width="stretch",
        key="salvar_mensal",
        disabled=grade_tela is None or ja_salva,
    )
    botao_exportar.download_button(
        "Exportar",
        data=arquivo or b"",
        file_name=nome_xls,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        icon=":material/download:",
        width="stretch",
        key="exportar_mensal",
        disabled=arquivo is None,
    )

if gerar:
    with st.spinner("Montando o mês, os turnos e as regras ligadas..."):
        try:
            df_mes = gerar_escala_mensal(
                parametros["id_loja"],
                parametros["classificacao"],
                parametros["qtd_balconistas"],
                parametros["min_simultaneos"],
                parametros["min_simultaneos_domingo"],
                parametros["dia_pico"],
                parametros["turno_pico"],
                parametros["ano"],
                parametros["mes"],
                parametros["travar"],
                parametros["regras"],
                parametros["min_fechamento"],
                parametros["min_fechamento_domingo"],
                parametros["simultaneos"],
                parametros["simultaneos_domingo"],
            )
            versao = st.session_state.get("versao_grade", 0) + 1
            st.session_state["versao_grade"] = versao
            st.session_state["escala_gerada"] = {
                "parametros": _foto(parametros),
                "regras": dict(parametros["regras"]),
                "grade": df_mes,
                "codigo": None,
                "nomes_salvos": None,
                "grade_salva": None,
                "versao": versao,
            }
            st.session_state.pop("diagnostico", None)
            st.rerun()
        except ValueError as erro:
            st.error(f"**Falha na geração:** {erro}")

if validar and gerada and grade_tela is not None:
    foto = gerada["parametros"]
    st.session_state["diagnostico"] = {
        "assinatura": _assinatura(gerada["grade"]),
        "resultado": diagnosticar_escala(
            grade_tela,
            foto["classificacao"],
            foto["min_simultaneos"],
            foto["min_simultaneos_domingo"],
            foto["dia_pico"],
            foto["turno_pico"],
            foto["ano"],
            foto["mes"],
            foto["travar"],
            parametros["regras"],
            foto.get("min_fechamento"),
            foto.get("min_fechamento_domingo"),
            foto.get("simultaneos", 0),
            foto.get("simultaneos_domingo"),
        ),
    }

if salvar and gerada and grade_tela is not None:
    foto = gerada["parametros"]
    st.session_state["diagnostico"] = {
        "assinatura": _assinatura(gerada["grade"]),
        "resultado": diagnosticar_escala(
            grade_tela,
            foto["classificacao"],
            foto["min_simultaneos"],
            foto["min_simultaneos_domingo"],
            foto["dia_pico"],
            foto["turno_pico"],
            foto["ano"],
            foto["mes"],
            foto["travar"],
            parametros["regras"],
            foto.get("min_fechamento"),
            foto.get("min_fechamento_domingo"),
            foto.get("simultaneos", 0),
            foto.get("simultaneos_domingo"),
        ),
    }
    codigo = salvar_escala(foto, grade_tela)
    gerada["codigo"] = codigo
    gerada["nomes_salvos"] = list(nomes)
    gerada["grade_salva"] = gerada["grade"].copy()
    st.session_state["escala_gerada"] = gerada
    st.rerun()

gerada = st.session_state.get("escala_gerada")
if not gerada:
    st.info("Gere a competência para revisar a grade e gravar um código.")
    st.stop()

foto = gerada["parametros"]
st.success(
    f"Escala de {MESES[foto['mes'] - 1]} {foto['ano']} "
    f"da filial {foto['id_loja']} ({foto['classificacao']})."
)
diagnostico = st.session_state.get("diagnostico")
if diagnostico and grade_tela is not None and diagnostico["assinatura"] == _assinatura(gerada["grade"]):
    _mostrar_diagnostico(diagnostico["resultado"])
elif diagnostico:
    st.info("A grade mudou depois da última validação.")

if gerada.get("codigo") and ja_salva:
    st.caption("Código desta gravação")
    st.code(gerada["codigo"], language=None)
