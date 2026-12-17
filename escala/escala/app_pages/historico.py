from datetime import date

import streamlit as st

from acesso import filiais_permitidas, pode_filial
from banco import listar_escalas, obter_escala
from grade import tabela_mensal
from modelo import CARGOS, CARGOS_HISTORICO, cargo_por_id
from painel import ID_LOJA_CLASS, MESES, painel_loja
from planilha import bytes_excel, nome_arquivo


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


parametros = painel_loja(mensal=True, equipe=False, mostrar_regras=False)

# st.caption(
#     "Escalas já gravadas. O código começa com o dia da gravação, "
#     "no formato ddmmaaaa, seguido de oito dígitos."
# )

with st.container(border=True):
    coluna_codigo, coluna_filial, coluna_ano, coluna_mes, coluna_cargo = st.columns(5)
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

st.subheader(registro["codigo"])
resumo_loja, resumo_comp, resumo_equipe, resumo_pico = st.columns(4)
resumo_loja.metric("Filial", f"{registro['id_loja']} · {registro['classificacao']}")
resumo_comp.metric("Competência", f"{MESES[registro['mes'] - 1]} {registro['ano']}")
resumo_equipe.metric(_rotulo_cargo(registro.get("cargo")), registro["qtd_balconistas"])
resumo_pico.metric("Pico", f"{registro['dia_pico']} · {registro['turno_pico']}")
st.caption(f"Gravada em {_data_legivel(registro['criado_em'])}.")
foto_registro = {
    "id_loja": registro["id_loja"],
    "classificacao": registro["classificacao"],
    "ano": registro["ano"],
    "mes": registro["mes"],
    "qtd_balconistas": registro["qtd_balconistas"],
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
}
st.download_button(
    "Exportar",
    data=bytes_excel(registro["grade"], foto_registro, registro["codigo"]),
    file_name=nome_arquivo(foto_registro, registro["codigo"]),
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary",
    icon=":material/download:",
    key="exportar_historico",
)
st.html(tabela_mensal(registro["grade"], registro["ano"], registro["mes"]))
