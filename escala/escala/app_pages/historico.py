from datetime import date

import pandas as pd
import streamlit as st

from acesso import filiais_permitidas, pode_filial
from banco import listar_escalas, obter_escala, obter_escala_vigente, salvar_escala
from grade import editor_colorido, grade_do_editor, tabela_mensal
from modelo import (
    CARGOS,
    CARGOS_HISTORICO,
    DSR,
    FERIAS,
    FOLGA_BANCO,
    ROTULO_FEMININO,
    ROTULO_MASCULINO,
    _ausencia_na_tela,
    cargo_por_id,
    codigo_genero,
    continuidade_por_nome,
    detalhe_do_dia,
    jornada_do_cargo,
    mes_anterior,
    minutos_da_jornada,
    regras_aplicaveis,
)
from painel import ID_LOJA_CLASS, MESES, painel_loja
from planilha import baixar_agora, bytes_excel, nome_arquivo


def _data_legivel(texto):
    data, hora = texto.replace("T", " ").split(" ")
    ano, mes, dia = data.split("-")
    return f"{dia}/{mes}/{ano} {hora[:5]}"


def _rotulo_cargo(cargo_id):
    if not cargo_id:
        return "Balconistas"
    try:
        return cargo_por_id(cargo_id)["rotulo"]
    except KeyError:
        return str(cargo_id)


def _eh_lacuna(valor):
    return str(valor).strip().lower().startswith("lacuna")


def _cargo_do_registro(registro):
    try:
        return cargo_por_id(registro.get("cargo") or "balconista")
    except KeyError:
        return cargo_por_id("balconista")


def _jornada_da_funcao(nome_funcao, cargo):
    texto = str(nome_funcao or "").strip().casefold()
    for funcao in cargo.get("funcoes") or ():
        if texto == funcao["pessoa"].casefold():
            return minutos_da_jornada(funcao["horas_trabalho"])
    return None


def _jornada_da_linha(nome, cargo):
    if cargo.get("funcoes"):
        texto = str(nome).strip().casefold()
        for funcao in cargo["funcoes"]:
            if texto.startswith(funcao["pessoa"].casefold()):
                return minutos_da_jornada(funcao["horas_trabalho"])
        return minutos_da_jornada(42)
    return jornada_do_cargo(cargo)


def _jornadas_da_grade(grade, cargo, funcoes=None):
    if not cargo.get("funcoes"):
        return None
    funcoes = list(funcoes or [])
    tem_funcao = any(str(item).strip() for item in funcoes)
    saida = []
    indice = 0
    for nome in grade["Balconista"]:
        funcao = funcoes[indice] if indice < len(funcoes) else ""
        indice += 1
        if _eh_lacuna(nome):
            continue
        jornada = _jornada_da_funcao(funcao, cargo) if tem_funcao else None
        saida.append(jornada if jornada is not None else _jornada_da_linha(nome, cargo))
    return tuple(saida)


def _grade_na_tela(grade):
    saida = grade.copy()
    for coluna in saida.columns:
        if not str(coluna).isdigit():
            continue
        saida[coluna] = [_ausencia_na_tela(valor) for valor in saida[coluna]]
    return saida


def _grade_para_salvar(grade, funcoes):
    saida = grade.copy()
    if not funcoes:
        return saida
    valores = list(funcoes)
    if len(valores) < len(saida):
        valores.extend([""] * (len(saida) - len(valores)))
    saida.insert(1, "Funcao", valores[: len(saida)])
    return saida


def _specs_edicao(grade, registro, cargo):
    regras = regras_aplicaveis(cargo)
    ano = int(registro["ano"])
    mes = int(registro["mes"])
    specs = []
    for coluna in grade.columns:
        if coluna in ("Balconista", "Excluir"):
            continue
        dia = date(ano, mes, int(coluna))
        if cargo.get("funcoes") or cargo.get("so_dias_uteis"):
            opcoes = []
            if dia.weekday() < 5:
                horas_vistas = set()
                funcoes = cargo.get("funcoes") or (
                    {"horas_trabalho": cargo["horas_trabalho"]},
                )
                for funcao in funcoes:
                    horas = funcao["horas_trabalho"]
                    if horas in horas_vistas:
                        continue
                    horas_vistas.add(horas)
                    detalhe = detalhe_do_dia(
                        registro["classificacao"],
                        dia,
                        regras,
                        minutos_da_jornada(horas),
                    )
                    for codigo in detalhe["turnos"]:
                        if codigo not in opcoes:
                            opcoes.append(codigo)
            opcoes.extend([DSR, FERIAS, FOLGA_BANCO])
            specs.append({
                "coluna": str(coluna),
                "opcoes": opcoes,
                "ajuda": "Segunda a sexta. Sábado e domingo ficam em DSR, FER ou FB.",
                "desabilitada": False,
            })
            continue
        detalhe = detalhe_do_dia(
            registro["classificacao"],
            dia,
            regras,
            jornada_do_cargo(cargo),
        )
        specs.append({
            "coluna": str(coluna),
            "opcoes": list(detalhe["opcoes"]),
            "ajuda": detalhe["nome"],
            "desabilitada": False,
        })
    return specs


def _foto_do_registro(registro, cargo, grade):
    reais = [nome for nome in grade["Balconista"] if not _eh_lacuna(nome)]
    return {
        "id_loja": registro["id_loja"],
        "classificacao": registro["classificacao"],
        "ano": registro["ano"],
        "mes": registro["mes"],
        "qtd_balconistas": len(reais) or registro["qtd_balconistas"],
        "min_simultaneos": registro["min_simultaneos"],
        "min_simultaneos_domingo": registro["min_simultaneos_domingo"],
        "min_fechamento": registro.get("min_fechamento"),
        "min_fechamento_domingo": registro.get("min_fechamento_domingo"),
        "simultaneos": registro.get("simultaneos"),
        "simultaneos_domingo": registro.get("simultaneos_domingo"),
        "dia_pico": registro["dia_pico"],
        "turno_pico": registro["turno_pico"],
        "cargo": registro.get("cargo") or "balconista",
        "cargo_rotulo": _rotulo_cargo(registro.get("cargo")),
        "qtd_domingo": registro.get("qtd_domingo"),
        "jornada_min": jornada_do_cargo(cargo),
        "travar": "mensal",
        "so_dias_uteis": bool(cargo.get("so_dias_uteis")),
    }


def _continuidade(registro, grade):
    ano_antes, mes_antes = mes_anterior(registro["ano"], registro["mes"])
    anterior = obter_escala_vigente(
        registro["id_loja"], ano_antes, mes_antes, registro.get("cargo") or "balconista"
    )
    if anterior is None:
        return {}
    nomes = [str(nome) for nome in grade["Balconista"] if not _eh_lacuna(nome)]
    return continuidade_por_nome(anterior["grade"], anterior["ano"], anterior["mes"], nomes)


def _generos_da_grade(grade, chave):
    nomes = [str(nome) for nome in grade["Balconista"] if not _eh_lacuna(nome)]
    guardados = st.session_state.get(chave) or {}
    linhas = []
    for nome in nomes:
        linhas.append({
            "Nome": nome,
            "Gênero": guardados.get(nome, ROTULO_MASCULINO),
        })
    editado = st.data_editor(
        pd.DataFrame(linhas),
        hide_index=True,
        width="stretch",
        disabled=["Nome"],
        column_config={
            "Gênero": st.column_config.SelectboxColumn(
                "Gênero",
                options=[ROTULO_MASCULINO, ROTULO_FEMININO],
                required=True,
            )
        },
        key=f"{chave}_editor",
    )
    generos = []
    mapa = {}
    for _, linha in editado.iterrows():
        rotulo = linha["Gênero"] if linha["Gênero"] in (ROTULO_MASCULINO, ROTULO_FEMININO) else ROTULO_MASCULINO
        mapa[str(linha["Nome"])] = rotulo
        generos.append(codigo_genero(rotulo))
    st.session_state[chave] = mapa
    return generos


def _mostrar_diagnostico(diag):
    if diag["erros"]:
        st.error("A escala quebrou regra dura.\n\n" + "\n\n".join(f"- {item}" for item in diag["erros"]))
    if diag["avisos"]:
        st.warning("Preferência fora do combinado.\n\n" + "\n\n".join(f"- {item}" for item in diag["avisos"]))
    for nota in diag["notas"]:
        st.caption(nota)
    if not diag["erros"] and not diag["avisos"]:
        st.success("A escala está dentro das regras ligadas agora.")


def _aplicar_edicao(grade, editado, excluir=False):
    base = grade.reset_index(drop=True).copy()
    editado = editado.reset_index(drop=True)
    if len(editado) != len(base):
        return base, "igual"
    if "Balconista" in editado.columns:
        base["Balconista"] = [str(valor).strip() for valor in editado["Balconista"]]
    for coluna in base.columns:
        if not str(coluna).isdigit() or coluna not in editado.columns:
            continue
        base[coluna] = [str(valor).strip() for valor in editado[coluna]]
    if not excluir or "Excluir" not in editado.columns:
        return base, "editou"
    marcados = [bool(valor) for valor in editado["Excluir"]]
    if not any(marcados):
        return base, "nada"
    if all(marcados):
        return base, "todos"
    return base.loc[[not item for item in marcados]].reset_index(drop=True), "tirou"


parametros = painel_loja(mensal=True, equipe=False, mostrar_regras=False)

# st.caption(
#     "Escalas já gravadas. O código começa com o dia da gravação, "
#     "no formato ddmmaaaa, seguido de oito dígitos."
# )

with st.container(border=True):
    coluna_codigo, coluna_filial, coluna_ano, coluna_mes, coluna_cargo = st.columns(5)
    if st.session_state.pop("hist_limpar_codigo", False):
        st.session_state["hist_codigo"] = ""
    codigo = coluna_codigo.text_input("Código", key="hist_codigo", placeholder="ddmmaaaa-")
    permitidas = filiais_permitidas()
    opcoes_filial = ["Todas", *permitidas]
    if "hist_filial" in st.session_state and st.session_state["hist_filial"] not in opcoes_filial:
        st.session_state["hist_filial"] = "Todas"
    filial = coluna_filial.selectbox(
        "Filial",
        opcoes_filial,
        index=opcoes_filial.index(parametros["id_loja"])
        if parametros["id_loja"] in opcoes_filial
        else 0,
        key="hist_filial",
    )
    ano_atual = date.today().year
    opcoes_ano = ["Todos", *range(ano_atual - 1, ano_atual + 2)]
    ano = coluna_ano.selectbox("Ano da escala", opcoes_ano, index=0, key="hist_ano")
    opcoes_mes = ["Todos", *MESES]
    mes = coluna_mes.selectbox("Mês da escala", opcoes_mes, index=0, key="hist_mes")
    cargos_filtro = [*CARGOS, *CARGOS_HISTORICO]
    opcoes_cargo = ["Todos", *[cargo["rotulo"] for cargo in cargos_filtro]]
    cargo_rotulo = coluna_cargo.selectbox("Cargo", opcoes_cargo, index=0, key="hist_cargo")
    cargo_filtro = None
    if cargo_rotulo != "Todos":
        cargo_filtro = next(cargo["id"] for cargo in cargos_filtro if cargo["rotulo"] == cargo_rotulo)
    usar_periodo = st.checkbox("Filtrar pela data de gravação", key="hist_periodo")
    criado_de = criado_ate = None
    if usar_periodo:
        coluna_de, coluna_ate = st.columns(2)
        criado_de = coluna_de.date_input("Gravada de", value=date.today().replace(day=1), key="hist_de")
        criado_ate = coluna_ate.date_input("Gravada até", value=date.today(), key="hist_ate")

id_loja = None if filial == "Todas" else int(filial)
if id_loja is not None and not pode_filial(id_loja):
    st.error("Esta filial não está no acesso deste usuário.")
    st.stop()
ano_filtro = None if ano == "Todos" else int(ano)
mes_filtro = None if mes == "Todos" else MESES.index(mes) + 1
encontradas = listar_escalas(
    id_loja=id_loja,
    ano=ano_filtro,
    mes=mes_filtro,
    codigo=codigo,
    criado_de=criado_de,
    criado_ate=criado_ate,
    cargo=cargo_filtro,
)
if not encontradas.empty:
    encontradas = encontradas[encontradas["id_loja"].astype(int).isin(filiais_permitidas())]
    encontradas = encontradas.reset_index(drop=True)

st.metric("Escalas encontradas", len(encontradas))
if encontradas.empty:
    st.info("Nenhuma escala gravada com esses filtros.")
    st.stop()

visao = encontradas.copy()
visao["Cargo"] = visao["cargo"].map(_rotulo_cargo)
visao["Criada em"] = visao["criado_em"].map(_data_legivel)
visao["Competência"] = visao.apply(
    lambda linha: f"{MESES[int(linha['mes']) - 1]} {int(linha['ano'])}",
    axis=1,
)
visao = visao.rename(
    columns={
        "codigo": "Código",
        "id_loja": "Filial",
        "classificacao": "Classificação",
        "qtd_balconistas": "Equipe",
        "dia_pico": "Dia de pico",
        "turno_pico": "Turno de pico",
    }
)
st.dataframe(
    visao[
        [
            "Código",
            "Criada em",
            "Filial",
            "Classificação",
            "Competência",
            "Cargo",
            "Equipe",
            "Dia de pico",
            "Turno de pico",
        ]
    ],
    width="stretch",
    hide_index=True,
    alt="Histórico de escalas gravadas",
)

escolhida = st.selectbox(
    "Abrir escala",
    encontradas["codigo"].tolist(),
    key="hist_abrir",
)
registro = obter_escala(escolhida)
if registro is None:
    st.error("Essa escala não está mais no banco.")
    st.stop()
if not pode_filial(registro["id_loja"]):
    st.error("Esta filial não está no acesso deste usuário.")
    st.stop()
registro["grade"] = _grade_na_tela(registro["grade"])
if "hist_funcoes" not in st.session_state or st.session_state.get("hist_funcoes_codigo") != registro["codigo"]:
    st.session_state["hist_funcoes"] = list(registro.get("funcoes") or [])
    st.session_state["hist_funcoes_codigo"] = registro["codigo"]

st.subheader(registro["codigo"])
resumo_loja, resumo_comp, resumo_equipe, resumo_pico = st.columns(4)
resumo_loja.metric("Filial", f"{registro['id_loja']} · {registro['classificacao']}")
resumo_comp.metric("Competência", f"{MESES[registro['mes'] - 1]} {registro['ano']}")
resumo_equipe.metric(_rotulo_cargo(registro.get("cargo")), registro["qtd_balconistas"])
resumo_pico.metric("Pico", f"{registro['dia_pico']} · {registro['turno_pico']}")
st.caption(f"Gravada em {_data_legivel(registro['criado_em'])}.")
salvo = st.session_state.pop("hist_salvo", None)
if salvo:
    codigo_novo, substituiu = salvo
    st.success(f"Escala gravada com o código {codigo_novo}.")
    if substituiu:
        st.caption("Esta gravação substituiu a escala anterior da mesma filial, cargo e mês.")
cargo = _cargo_do_registro(registro)
foto_registro = _foto_do_registro(registro, cargo, registro["grade"])

if st.session_state.get("hist_editando") not in (None, registro["codigo"]):
    st.session_state.pop("hist_editando", None)
    st.session_state.pop("hist_grade", None)

editando = st.session_state.get("hist_editando") == registro["codigo"]
coluna_editar, coluna_exportar = st.columns(2)
if not editando:
    if coluna_editar.button("Editar escala", type="primary", icon=":material/edit:", key="editar_historico"):
        st.session_state["hist_editando"] = registro["codigo"]
        st.session_state["hist_grade"] = registro["grade"].copy()
        st.session_state["hist_versao"] = int(st.session_state.get("hist_versao", 0)) + 1
        st.session_state["hist_funcoes"] = list(registro.get("funcoes") or [])
        st.rerun()
    coluna_exportar.download_button(
        "Exportar",
        data=bytes_excel(registro["grade"], foto_registro, registro["codigo"]),
        file_name=nome_arquivo(foto_registro, registro["codigo"]),
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        icon=":material/download:",
        key="exportar_historico",
    )
    st.html(tabela_mensal(registro["grade"], registro["ano"], registro["mes"]))
    st.stop()

st.caption(
    "A grade abaixo é a escala salva. Salvar, Exportar e Excluir marcados "
    "ficam na própria grade. Salvar substitui só a escala vigente desta filial, cargo e mês. "
    "As outras gravações do histórico continuam."
)
if coluna_editar.button("Cancelar edição", key="cancelar_edicao_historico"):
    st.session_state.pop("hist_editando", None)
    st.session_state.pop("hist_grade", None)
    st.rerun()

grade_edicao = st.session_state.get("hist_grade")
if grade_edicao is None:
    grade_edicao = registro["grade"].copy()
    st.session_state["hist_grade"] = grade_edicao

st.caption("O gênero não fica gravado na escala.")
generos = _generos_da_grade(grade_edicao, f"hist_generos_{registro['codigo']}")

grade_editor = grade_edicao.copy()
grade_editor.insert(0, "Excluir", False)
versao_grade = int(st.session_state.get("hist_versao", 0))
valor_editor = editor_colorido(
    grade_editor,
    registro["ano"],
    registro["mes"],
    _specs_edicao(grade_editor, registro, cargo),
    cargo["pessoa"],
    f"grade_historico_{registro['codigo']}_{versao_grade}",
    f"escala-historico-{registro['codigo']}-{versao_grade}",
    mostrar_validar=False,
)
acao = None
if valor_editor and valor_editor.get("pedido") != st.session_state.get("hist_pedido"):
    st.session_state["hist_pedido"] = valor_editor.get("pedido")
    editado = grade_do_editor(valor_editor, grade_editor)
    acao = valor_editor.get("acao")
    grade_nova, estado = _aplicar_edicao(grade_edicao, editado, acao == "excluir")
    st.session_state["hist_grade"] = grade_nova
    grade_edicao = grade_nova
    if acao == "excluir" and estado == "tirou":
        marcados = [bool(valor) for valor in editado["Excluir"]]
        funcoes = list(st.session_state.get("hist_funcoes") or [])
        if funcoes and len(funcoes) == len(marcados):
            st.session_state["hist_funcoes"] = [
                funcao for funcao, marcado in zip(funcoes, marcados) if not marcado
            ]
        st.session_state["hist_versao"] = versao_grade + 1
        st.rerun()
    elif acao == "excluir" and estado == "nada":
        st.warning("Marque Excluir na pessoa ou na lacuna que sai da grade.")
    elif acao == "excluir" and estado == "todos":
        st.warning("A grade precisa ficar com pelo menos uma linha.")

foto_registro = _foto_do_registro(registro, cargo, grade_edicao)
if acao == "exportar":
    arquivo = bytes_excel(grade_edicao, foto_registro, registro["codigo"])
    nome_xls = nome_arquivo(foto_registro, registro["codigo"])
    baixar_agora(arquivo, nome_xls)
    st.download_button(
        "Baixar planilha",
        data=arquivo,
        file_name=nome_xls,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        icon=":material/download:",
        key=f"exportar_historico_edicao_{versao_grade}",
    )

if acao == "salvar":
    if not pode_filial(registro["id_loja"]):
        st.error("Esta filial não está no acesso deste usuário.")
        st.stop()
    codigo_novo, substituiu = salvar_escala(
        foto_registro,
        _grade_para_salvar(grade_edicao, st.session_state.get("hist_funcoes") or []),
    )
    st.session_state["hist_abrir"] = codigo_novo
    st.session_state["hist_limpar_codigo"] = True
    st.session_state.pop("hist_editando", None)
    st.session_state.pop("hist_grade", None)
    st.session_state.pop("hist_funcoes", None)
    st.session_state.pop("hist_funcoes_codigo", None)
    st.session_state["hist_salvo"] = (codigo_novo, substituiu)
    st.rerun()
