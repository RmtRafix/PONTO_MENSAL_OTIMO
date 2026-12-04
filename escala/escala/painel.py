from datetime import date
from pathlib import Path

import streamlit as st

from datalake import carregar_bases, montar_referencia
from feriados import feriados_no_mes
from modelo import (
    DIAS_SEMANA,
    REGRAS,
    REGRAS_GERAIS,
    decodificar_classificacao,
    legenda_letras,
    padrao_da_regra,
    legenda_turnos,
    semana_fraca,
)


ID_LOJA_CLASS = {
    1: 'HEH', 2: 'FCA', 3: 'BAB', 4: 'IGF', 5: 'HEJ', 6: 'JHG', 7: 'IGF',
    8: 'IGK', 11: 'EFL', 12: 'ADK', 13: 'HFA', 14: 'HDA', 15: 'DDA', 16: 'HFA',
    17: 'HDA', 18: 'IGF', 19: 'CBC', 21: 'DDA', 22: 'GDA', 23: 'HDH', 24: 'HDA',
    25: 'IGF', 26: 'DDA', 27: 'IGF', 28: 'HDA', 29: 'IGF', 30: 'DEA', 31: 'IGD',
    32: 'HFL', 33: 'ADA', 34: 'IGF', 35: 'HDI', 36: 'IGE', 37: 'HFE', 38: 'HFK',
    39: 'DDA', 40: 'IGF', 41: 'IGF', 42: 'DDK', 43: 'HEH', 44: 'HDA',
}

MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]

OPCOES_TRAVA = {
    "Travar escala semanal": "semanal",
    "Travar escala mensal": "mensal",
}
LOGO_DROGA_CLARA = Path(__file__).resolve().parent / "assets" / "logo_completo.png"


@st.cache_data(show_spinner=False)
def _ler_datalake():
    return carregar_bases()


def colorir_celula(val):
    if isinstance(val, str):
        if val == "F" or "FOLGA" in val:
            return "background-color: #DFF2E8; color: #05553B"
        if val.startswith("T") and val[1:].isdigit():
            indice = int(val[1:])
            if indice <= 2:
                return "background-color: #E6F4FB; color: #173989"
            if indice <= 4:
                return "background-color: #C0D6F4; color: #0F1C3F"
            return "background-color: #173989; color: #FFFFFF"
        if "às" in val:
            return "background-color: #173989; color: #FFFFFF"
    return ""


def estilo_escala(df):
    colunas = [coluna for coluna in df.columns if coluna not in ('Loja', 'Classificação', 'Balconista')]
    return df.style.map(colorir_celula, subset=colunas)


def painel_loja(mensal=False, equipe=True, mostrar_regras=None):
    st.sidebar.image(LOGO_DROGA_CLARA, width="stretch")
    st.sidebar.header("Parâmetros da loja")
    id_loja = st.sidebar.selectbox(
        "Filial", ID_LOJA_CLASS, key="filial", persist_state="session"
    )
    classificacao = ID_LOJA_CLASS[id_loja]
    st.sidebar.markdown(f"**Classificação:** {classificacao}")
    st.sidebar.caption("Significado das letras")
    st.sidebar.markdown(legenda_letras(classificacao))

    qtd_balconistas = None
    min_simultaneos = None
    min_fechamento = None
    simultaneos = None
    min_simultaneos_domingo = None
    min_fechamento_domingo = None
    simultaneos_domingo = None
    if equipe:
        qtd_balconistas = st.sidebar.selectbox(
            "Balconistas Disponíveis",
            range(1, 21),
            index=4,
            key="qtd_balconistas",
            persist_state="session",
        )
        abre_domingo = decodificar_classificacao(classificacao)["Domingo"] is not None
        min_simultaneos = st.sidebar.selectbox(
            "Balconistas na abertura",
            range(0, 21),
            index=1,
            key="min_semana",
            persist_state="session",
            help="Quantas pessoas no T1. No dia que só tem um turno, vale este número.",
        )
        min_fechamento = st.sidebar.selectbox(
            "Balconistas no fechamento",
            range(0, 21),
            index=1,
            key="min_fechamento",
            persist_state="session",
            help="Quantas pessoas no último turno do dia. No dia que só tem T1, este número não entra.",
        )
        simultaneos = st.sidebar.selectbox(
            "Balconistas simultâneos",
            range(0, 21),
            index=3,
            key="simultaneos",
            persist_state="session",
            help=(
                "Quantas pessoas ao mesmo tempo no meio do expediente. "
                "A escala chega nesse número quando a 5x2 deixa. "
                "Abertura e fechamento continuam nas pontas."
            ),
        )
        if abre_domingo:
            opcoes_abertura = list(range(0, min_simultaneos + 1))
            atual_domingo = st.session_state.get("min_domingo")
            if atual_domingo not in opcoes_abertura:
                if isinstance(atual_domingo, int) and atual_domingo > opcoes_abertura[-1]:
                    st.session_state.min_domingo = opcoes_abertura[-1]
                else:
                    st.session_state.min_domingo = opcoes_abertura[0]
            min_simultaneos_domingo = st.sidebar.selectbox(
                "Abertura no domingo",
                opcoes_abertura,
                key="min_domingo",
                persist_state="session",
                help="Pessoas no T1 de domingo. Não passa da abertura de segunda a sábado.",
            )
            opcoes_fechamento = list(range(0, min_fechamento + 1))
            atual_fechamento = st.session_state.get("min_fechamento_domingo")
            if atual_fechamento not in opcoes_fechamento:
                if isinstance(atual_fechamento, int) and atual_fechamento > opcoes_fechamento[-1]:
                    st.session_state.min_fechamento_domingo = opcoes_fechamento[-1]
                else:
                    st.session_state.min_fechamento_domingo = opcoes_fechamento[0]
            min_fechamento_domingo = st.sidebar.selectbox(
                "Fechamento no domingo",
                opcoes_fechamento,
                key="min_fechamento_domingo",
                persist_state="session",
                help="Pessoas no último turno de domingo. Não passa do fechamento de segunda a sábado.",
            )
            opcoes_simultaneos = list(range(0, simultaneos + 1))
            if (
                "simultaneos_domingo" in st.session_state
                and st.session_state["simultaneos_domingo"] not in opcoes_simultaneos
            ):
                del st.session_state["simultaneos_domingo"]
            escolha_domingo = {}
            if "simultaneos_domingo" not in st.session_state:
                escolha_domingo["index"] = len(opcoes_simultaneos) - 1
            simultaneos_domingo = st.sidebar.selectbox(
                "Simultâneos no domingo",
                opcoes_simultaneos,
                key="simultaneos_domingo",
                persist_state="session",
                help="Pessoas ao mesmo tempo no meio do domingo. Não passa do simultâneo de segunda a sábado.",
                **escolha_domingo,
            )
        else:
            st.sidebar.caption("Esta filial não abre no domingo.")

    geral, uteis, fds = _ler_datalake()
    referencia = montar_referencia(geral, uteis, fds, id_loja, classificacao)
    if referencia is None:
        st.sidebar.error("Esta filial não tem venda no datalake provisório.")
        dia_pico = None
        turno_pico = None
    else:
        st.session_state["dia_pico_vendas"] = referencia["dia_pico"]
        dia_pico = st.sidebar.selectbox(
            "Dia de Pico (vendas)",
            DIAS_SEMANA,
            disabled=True,
            key="dia_pico_vendas",
            help=(
                "Dia com maior média de vendas, entre os dias em que a filial abre. "
                "O 5º dia útil de cada mês fica de fora, porque o pagamento puxa a média. "
                "Calculado no datalake e travado."
            ),
        )
        turno_pico = referencia["turno_pico"]
        st.sidebar.markdown(f"**Turno de pico:** {turno_pico} · {referencia['faixa_turno']}")
        st.sidebar.caption(
            f"Hora de pico: {referencia['hora_pico']:02d}:00. "
            "O turno é o que chega mais perto dessa hora. Calculado no datalake e travado."
        )

    if equipe:
        st.sidebar.caption("Turnos desta filial")
        st.sidebar.markdown(legenda_turnos(classificacao))

    ano = None
    mes = None
    regras = None
    travar = None
    if mostrar_regras is None:
        mostrar_regras = mensal
    if mensal:
        hoje = date.today()
        anos = list(range(hoje.year - 1, hoje.year + 3))
        ano = st.sidebar.selectbox(
            "Ano", anos, index=anos.index(hoje.year), key="ano_escala", persist_state="session"
        )
        mes = st.sidebar.selectbox(
            "Mês", MESES, index=hoje.month - 1, key="mes_escala", persist_state="session"
        )
        mes = MESES.index(mes) + 1
        if equipe:
            rotulo_trava = st.sidebar.selectbox(
                "Travamento da escala",
                list(OPCOES_TRAVA),
                key="travar_escala",
                persist_state="session",
                help=(
                    "Semanal: de segunda a sexta o turno não muda dentro da semana "
                    "e pode mudar na semana seguinte. "
                    "Mensal: o turno que a pessoa fizer vale o mês inteiro, "
                    "inclusive sábado e domingo."
                ),
            )
            travar = OPCOES_TRAVA[rotulo_trava]
        if mostrar_regras:
            lista = REGRAS if equipe else [regra for regra in REGRAS if regra["id"] in REGRAS_GERAIS]
            st.sidebar.caption("Regras gerais. Desligue e gere de novo. Validar usa o que estiver marcado.")
            grupo_atual = None
            for regra in lista:
                if regra["grupo"] != grupo_atual:
                    grupo_atual = regra["grupo"]
                    st.sidebar.markdown(f"**{grupo_atual}**")
                st.sidebar.checkbox(
                    regra["rotulo"],
                    value=padrao_da_regra(regra),
                    key=f"regra_{regra['id']}",
                    help=regra["ajuda"],
                    disabled=regra["fixa"],
                    persist_state="session",
                )
            regras = {
                regra["id"]: bool(
                    st.session_state.get(f"regra_{regra['id']}", padrao_da_regra(regra))
                )
                for regra in lista
            }
        feriados = feriados_no_mes(ano, mes)
        if feriados:
            st.sidebar.caption("Feriados neste mês")
            for dia, nome in feriados:
                st.sidebar.markdown(f"- **{dia.strftime('%d/%m')}** — {nome}")
            fraca = semana_fraca(ano, mes)
            if fraca is not None:
                st.sidebar.caption(
                    "A folga extra de quem trabalhar no feriado cai entre "
                    f"{fraca[0].strftime('%d/%m')} e {fraca[6].strftime('%d/%m')}."
                )
        else:
            st.sidebar.caption("Este mês não tem feriado nacional nem de Belo Horizonte.")

    return {
        "id_loja": id_loja,
        "classificacao": classificacao,
        "qtd_balconistas": qtd_balconistas,
        "min_simultaneos": min_simultaneos,
        "min_simultaneos_domingo": min_simultaneos_domingo,
        "min_fechamento": min_fechamento,
        "min_fechamento_domingo": min_fechamento_domingo,
        "simultaneos": simultaneos,
        "simultaneos_domingo": simultaneos_domingo,
        "dia_pico": dia_pico,
        "turno_pico": turno_pico,
        "referencia": referencia,
        "ano": ano,
        "mes": mes,
        "travar": travar,
        "regras": regras,
    }
