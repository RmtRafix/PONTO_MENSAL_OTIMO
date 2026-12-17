from datetime import date

import pandas as pd
import streamlit as st

from acesso import pode_filial
from banco import obter_escala_vigente, salvar_escala
from feriados import feriados_no_mes
from grade import SIGLA_DIA, linha_trabalhando, tabela_mensal
from modelo import (
    CARGOS,
    GENERO_MASCULINO,
    ROTULO_FEMININO,
    ROTULO_MASCULINO,
    TURNO_VARIAVEL,
    TURNO_VARIAVEL_ABERTURA,
    TURNO_VARIAVEL_FECHAMENTO,
    cargo_por_id,
    decodificar_classificacao,
    continuidade_por_id,
    continuidade_por_nome,
    DSR,
    FERIAS,
    FOLGA_BANCO,
    _ausencia_na_tela,
    detalhe_do_dia,
    diagnosticar_escala,
    gerar_escala_mensal,
    calcular_horarios_turnos,
    codigo_genero,
    codigo_turno_pessoa,
    jornada_do_cargo,
    mes_anterior,
    opcoes_turno_pessoa,
    quinto_dia_util,
    padrao_da_regra,
    regras_aplicaveis,
    regras_extras,
    resumo_horas,
    rotulo_genero,
    texto_presenca,
)
from painel import MESES, painel_loja
from planilha import bytes_excel, nome_arquivo


OPCOES_TRAVA = {
    "Travar escala semanal": "semanal",
    "Travar escala mensal": "mensal",
}


def _foto(loja, cargo, numeros):
    return {
        "id_loja": loja["id_loja"],
        "classificacao": loja["classificacao"],
        "qtd_balconistas": numeros["qtd"],
        "min_simultaneos": numeros["abertura"],
        "min_simultaneos_domingo": numeros["abertura_domingo"],
        "min_fechamento": numeros["fechamento"],
        "min_fechamento_domingo": numeros["fechamento_domingo"],
        "simultaneos": numeros["simultaneos"],
        "simultaneos_domingo": numeros["simultaneos_domingo"],
        "qtd_domingo": numeros["qtd_domingo"],
        "dia_pico": loja["dia_pico"] or "",
        "turno_pico": loja["turno_pico"] or "",
        "ano": loja["ano"],
        "mes": loja["mes"],
        "travar": numeros["travar"],
        "cargo": cargo["id"],
        "cargo_rotulo": cargo["rotulo"],
        "horas_trabalho": cargo["horas_trabalho"],
        "jornada_min": jornada_do_cargo(cargo),
        "presenca": texto_presenca(jornada_do_cargo(cargo)),
    }


def _diferente(foto, outra):
    return any(foto.get(chave) != outra.get(chave) for chave in foto)


def _nome_padrao(cargo, indice):
    return f"{cargo['pessoa']} {indice}"


def _texto_nome(cargo, valor, indice):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return _nome_padrao(cargo, indice)
    texto = str(valor).strip()
    return texto or _nome_padrao(cargo, indice)


def _preparar_nomes(cargo, qtd):
    chave = f"nomes_{cargo['id']}"
    guardados = st.session_state.get(chave)
    nomes = list(guardados) if isinstance(guardados, list) else []
    if len(nomes) < qtd:
        nomes.extend(_nome_padrao(cargo, indice) for indice in range(len(nomes) + 1, qtd + 1))
    return [_texto_nome(cargo, valor, indice) for indice, valor in enumerate(nomes[:qtd], 1)]


def _preparar_turnos(cargo, qtd, validos):
    chave = f"turnos_{cargo['id']}"
    guardados = st.session_state.get(chave)
    turnos = list(guardados) if isinstance(guardados, list) else []
    if len(turnos) < qtd:
        turnos.extend([TURNO_VARIAVEL] * (qtd - len(turnos)))
    return [codigo_turno_pessoa(valor, validos) for valor in turnos[:qtd]]


def _preparar_generos(cargo, qtd):
    chave = f"generos_{cargo['id']}"
    guardados = st.session_state.get(chave)
    generos = list(guardados) if isinstance(guardados, list) else []
    if len(generos) < qtd:
        generos.extend([GENERO_MASCULINO] * (qtd - len(generos)))
    return [codigo_genero(valor) for valor in generos[:qtd]]


def _coluna_genero():
    return st.column_config.SelectboxColumn(
        "Gênero",
        help=(
            "Masculino pode trabalhar dois domingos seguidos. "
            "Feminino não trabalha dois domingos seguidos e não é obrigada a trabalhar no domingo. "
            "Se o turno dela não existe no domingo, essa regra não entra."
        ),
        options=[ROTULO_MASCULINO, ROTULO_FEMININO],
        required=True,
    )


def _nomes_editados(cargo, qtd, opcoes_turno=None):
    nomes = _preparar_nomes(cargo, qtd)
    generos = _preparar_generos(cargo, qtd)
    coluna_nome = st.column_config.TextColumn(
        cargo["pessoa"],
        help=f"Começa como {cargo['pessoa']} 1, {cargo['pessoa']} 2… Troque pelo nome da pessoa.",
        required=True,
    )
    coluna_genero = _coluna_genero()
    if not opcoes_turno:
        quadro = pd.DataFrame({
            "Nome": nomes,
            "Gênero": [rotulo_genero(valor) for valor in generos],
        })
        editado = st.data_editor(
            quadro,
            num_rows="fixed",
            hide_index=True,
            width="stretch",
            key=f"editor_nomes_{cargo['id']}_{qtd}_genero",
            column_config={"Nome": coluna_nome, "Gênero": coluna_genero},
        )
        nomes = [_texto_nome(cargo, valor, indice) for indice, valor in enumerate(editado["Nome"], 1)]
        generos = [codigo_genero(valor) for valor in editado["Gênero"]]
        st.session_state[f"nomes_{cargo['id']}"] = nomes
        st.session_state[f"generos_{cargo['id']}"] = generos
        return nomes, None, generos

    faixas = {TURNO_VARIAVEL, TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO}
    validos = {codigo for codigo, _rotulo in opcoes_turno if codigo not in faixas}
    turnos = _preparar_turnos(cargo, qtd, validos)
    rotulo_por_codigo = dict(opcoes_turno)
    quadro = pd.DataFrame({
        "Nome": nomes,
        "Gênero": [rotulo_genero(valor) for valor in generos],
        "Turno": [rotulo_por_codigo.get(codigo, TURNO_VARIAVEL) for codigo in turnos],
    })
    editado = st.data_editor(
        quadro,
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        key=f"editor_nomes_{cargo['id']}_{qtd}_{'-'.join(sorted(validos))}_genero",
        column_config={
            "Nome": coluna_nome,
            "Gênero": coluna_genero,
            "Turno": st.column_config.SelectboxColumn(
                "Turno",
                help=(
                    "Um turno deixa a pessoa nele o mês inteiro. "
                    "No dia em que esse turno não existe, ela folga. "
                    "Variável pode mudar de turno para fechar a cobertura. "
                    "Variável abertura só usa os três primeiros turnos do dia. "
                    "Variável fechamento só usa os dois últimos."
                ),
                options=[rotulo for _codigo, rotulo in opcoes_turno],
                required=True,
            ),
        },
    )
    nomes = [_texto_nome(cargo, valor, indice) for indice, valor in enumerate(editado["Nome"], 1)]
    generos = [codigo_genero(valor) for valor in editado["Gênero"]]
    turnos = [codigo_turno_pessoa(valor, validos) for valor in editado["Turno"]]
    st.session_state[f"nomes_{cargo['id']}"] = nomes
    st.session_state[f"generos_{cargo['id']}"] = generos
    st.session_state[f"turnos_{cargo['id']}"] = turnos
    return nomes, turnos, generos


def _eh_linha_lacuna(valor):
    return str(valor).strip().lower().startswith("lacuna")


def _rotulo_lacuna(valor):
    partes = str(valor).strip().replace("_", " ").split()
    if len(partes) == 2 and partes[1].isdigit():
        return f"Lacuna {int(partes[1])}"
    return str(valor).strip().replace("_", " ")


def _com_nomes(grade, nomes):
    saida = grade.copy()
    for coluna in saida.columns:
        if coluna == "Balconista":
            continue
        saida[coluna] = [_ausencia_na_tela(valor) for valor in saida[coluna]]
    reais = [valor for valor in saida["Balconista"] if not _eh_linha_lacuna(valor)]
    if len(reais) != len(nomes):
        return saida
    indice = 0
    rotulos = []
    for valor in saida["Balconista"]:
        if _eh_linha_lacuna(valor):
            rotulos.append(_rotulo_lacuna(valor))
            continue
        rotulos.append(nomes[indice])
        indice += 1
    saida["Balconista"] = rotulos
    return saida


def _colunas_dia(grade):
    return [coluna for coluna in grade.columns if coluna not in ("Balconista", "Excluir")]


def _aplicar_edicao(gerada, editado, excluir=False):
    base = gerada["grade"].reset_index(drop=True)
    editado = editado.reset_index(drop=True)
    if len(editado) != len(base):
        return "igual"
    if "Balconista" in editado.columns:
        base["Balconista"] = [str(valor).strip() for valor in editado["Balconista"]]
    for coluna in _colunas_dia(base):
        if coluna not in editado.columns:
            continue
        base[coluna] = [str(valor).strip() for valor in editado[coluna]]
    if not excluir or "Excluir" not in editado.columns:
        gerada["grade"] = base
        return "editou"
    marcados = [bool(valor) for valor in editado["Excluir"]]
    if not any(marcados):
        gerada["grade"] = base
        return "nada"
    if all(marcados):
        gerada["grade"] = base
        return "todos"
    gerada["grade"] = base.loc[[not item for item in marcados]].reset_index(drop=True)
    gerada["codigo"] = None
    gerada["grade_salva"] = None
    gerada["nomes_salvos"] = None
    return "tirou"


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


def _config_grade(grade, foto, regras, cargo, classificacao=None, jornada_min=None):
    classificacao = classificacao or foto["classificacao"]
    if jornada_min is None:
        jornada_min = foto["jornada_min"]
    quinto = quinto_dia_util(foto["ano"], foto["mes"])
    feriados = dict(feriados_no_mes(foto["ano"], foto["mes"]))
    config = {
        "Balconista": st.column_config.TextColumn(cargo["pessoa"], disabled=True),
    }
    for coluna in _colunas_dia(grade):
        dia = date(foto["ano"], foto["mes"], int(coluna))
        detalhe = detalhe_do_dia(classificacao, dia, regras, jornada_min)
        linhas = []
        if detalhe["horario"] is None:
            linhas.append(f"{detalhe['nome']}: loja fechada. A geração deixa {DSR}.")
            linhas.append("Edição: T1 a T9, DSR, FER ou FB.")
        else:
            linhas.append(f"{detalhe['nome']}: {detalhe['horario'][0]} às {detalhe['horario'][1]}")
            for codigo in detalhe["turnos"]:
                linhas.append(f"{codigo}: {detalhe['faixas'].get(codigo, codigo)}")
        if dia in feriados:
            linhas.append(feriados[dia])
        if DSR in detalhe["opcoes"]:
            linhas.append(f"{DSR}: descanso semanal")
        if FERIAS in detalhe["opcoes"]:
            linhas.append(f"{FERIAS}: férias")
        if FOLGA_BANCO in detalhe["opcoes"]:
            linhas.append(f"{FOLGA_BANCO}: folga banco de horas")
        config[coluna] = st.column_config.SelectboxColumn(
            _rotulo_coluna(dia, quinto, feriados),
            options=detalhe["opcoes"],
            required=True,
            disabled=detalhe["opcoes"] == [DSR],
            help=" · ".join(linhas),
        )
    return config


def _mostrar_legenda(classificacao, jornada_min):
    horarios = decodificar_classificacao(classificacao)
    blocos = (
        ("Segunda a sexta", horarios["Segunda"]),
        ("Sábado", horarios["Sábado"]),
        ("Domingo", horarios["Domingo"]),
    )
    colunas = st.columns(3)
    for coluna, (nome, faixa) in zip(colunas, blocos):
        with coluna:
            if faixa is None:
                st.markdown(f"**{nome}**")
                st.caption("Loja fechada")
                continue
            turnos = calcular_horarios_turnos(faixa[0], faixa[1], jornada_min)
            codigos = list(turnos)
            linhas = [
                f"<div style='font-weight:600;color:#173989'>{nome} · {faixa[0]}–{faixa[1]}</div>"
            ]
            for codigo, horario in turnos.items():
                if codigo == codigos[0]:
                    papel = " abertura"
                elif codigo == codigos[-1] and len(codigos) > 1:
                    papel = " fechamento"
                else:
                    papel = ""
                linhas.append(f"<div><b>{codigo}</b>{papel} · {horario}</div>")
            st.markdown(
                "<div style='font-size:0.92rem;line-height:1.45'>" + "".join(linhas) + "</div>",
                unsafe_allow_html=True,
            )


def _mostrar_diagnostico(diag):
    if diag["erros"]:
        st.error("A escala quebrou regra dura.\n\n" + "\n\n".join(f"- {item}" for item in diag["erros"]))
    if diag["avisos"]:
        st.warning("Preferência fora do combinado.\n\n" + "\n\n".join(f"- {item}" for item in diag["avisos"]))
    for nota in diag["notas"]:
        st.caption(nota)
    if not diag["erros"] and not diag["avisos"]:
        st.success("A escala está dentro das regras ligadas agora.")


def _numero(rotulo, opcoes, padrao, chave, ajuda):
    opcoes = list(opcoes)
    if chave in st.session_state and st.session_state[chave] not in opcoes:
        atual = st.session_state[chave]
        if isinstance(atual, int) and opcoes and atual > opcoes[-1]:
            st.session_state[chave] = opcoes[-1]
        else:
            st.session_state[chave] = opcoes[0]
    indice = opcoes.index(padrao) if padrao in opcoes else 0
    extra = {} if chave in st.session_state else {"index": indice}
    return st.selectbox(
        rotulo,
        opcoes,
        key=chave,
        help=ajuda,
        persist_state="session",
        **extra,
    )


def _controles(cargo, abre_domingo):
    cid = cargo["id"]
    pessoa = cargo["pessoa"]
    qtd = _numero(
        f"{cargo['rotulo']} disponíveis",
        range(1, 21),
        cargo["padrao_qtd"],
        f"qtd_{cid}",
        "Quantas pessoas entram na grade deste cargo.",
    )
    abertura = 0
    fechamento = 0
    simultaneos = 0
    campos = []
    if cargo["abertura"]:
        campos.append(("abertura", f"{pessoa}s na abertura" if not pessoa.endswith("r") else f"{pessoa}es na abertura", range(0, 21), cargo["padrao_abertura"], "Pessoas no T1. No dia de um turno só, vale este número."))
    if cargo["fechamento"]:
        campos.append(("fechamento", f"{pessoa}s no fechamento" if not pessoa.endswith("r") else f"{pessoa}es no fechamento", range(0, 21), cargo["padrao_fechamento"], "Pessoas no último turno. No dia de um turno só, este número não entra."))
    if cargo["simultaneos"]:
        campos.append(("simultaneos", f"{pessoa}s simultâneos" if not pessoa.endswith("r") else f"{pessoa}es simultâneos", range(0, 21), cargo["padrao_simultaneos"], "Pessoas ao mesmo tempo no meio do expediente. A escala sobe até esse número quando a 5x2 deixa."))
    rotulos = {
        "balconista": {
            "abertura": "Balconistas na abertura",
            "fechamento": "Balconistas no fechamento",
            "simultaneos": "Balconistas simultâneos",
        },
        "fiscal": {
            "abertura": "Fiscais na abertura",
            "fechamento": "Fiscais no fechamento",
            "simultaneos": "Fiscais simultâneos",
        },
        "lider": {
            "abertura": "Líder de loja na abertura",
            "fechamento": "Líder de loja no fechamento",
            "simultaneos": "Líder de loja simultâneos",
        },
        "farmaceutico": {
            "simultaneos": "Farmacêuticos simultâneos",
        },
        "operador": {
            "abertura": "Operadores na abertura",
            "fechamento": "Operadores no fechamento",
            "simultaneos": "Operadores simultâneos",
        },
        "faxineira": {
            "abertura": "Faxineiras na abertura",
            "fechamento": "Faxineiras no fechamento",
            "simultaneos": "Faxineiras simultâneas",
        },
        "repositor": {
            "abertura": "Repositores na abertura",
            "fechamento": "Repositores no fechamento",
            "simultaneos": "Repositores simultâneos",
        },
    }
    if campos:
        colunas = st.columns(len(campos))
        for coluna, (chave, _rotulo, opcoes, padrao, ajuda) in zip(colunas, campos):
            with coluna:
                valor = _numero(rotulos[cid][chave], opcoes, padrao, f"{chave}_{cid}", ajuda)
            if chave == "abertura":
                abertura = valor
            elif chave == "fechamento":
                fechamento = valor
            else:
                simultaneos = valor

    abertura_domingo = None
    fechamento_domingo = None
    simultaneos_domingo = None
    qtd_domingo = None
    if cargo["domingo"] and abre_domingo:
        piso_abertura = max(abertura, 0)
        opcoes_abertura = list(range(0, piso_abertura + 1))
        opcoes_fechamento = list(range(0, fechamento + 1))
        opcoes_simultaneos = list(range(0, simultaneos + 1))
        st.caption("Domingo usa cobertura própria e não passa dos números de segunda a sábado.")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            qtd_domingo_piso = max(
                opcoes_abertura[-1] if abertura else 0,
                opcoes_fechamento[-1] if fechamento else 0,
            )
            if qtd_domingo_piso > qtd:
                st.error("A abertura ou o fechamento de domingo passa da equipe.")
                qtd_domingo = qtd_domingo_piso
            else:
                qtd_domingo = _numero(
                    f"{cargo['rotulo']} disponíveis aos domingos",
                    range(qtd_domingo_piso, qtd + 1),
                    qtd,
                    f"qtd_domingo_{cid}",
                    "No máximo estas pessoas trabalham em cada domingo. As outras ficam de folga nesse dia.",
                )
        nome = "Fiscais" if pessoa == "Fiscal" else (
            f"{pessoa}es" if pessoa.endswith("r") else f"{pessoa}s"
        )
        with c2:
            abertura_domingo = _numero(
                f"{nome} na abertura aos domingos",
                opcoes_abertura,
                opcoes_abertura[0],
                f"abertura_domingo_{cid}",
                "Pessoas no T1 de domingo. Não passa da abertura de segunda a sábado.",
            )
        with c3:
            fechamento_domingo = _numero(
                f"{nome} no fechamento aos domingos",
                opcoes_fechamento,
                opcoes_fechamento[0],
                f"fechamento_domingo_{cid}",
                "Pessoas no último turno de domingo. Não passa do fechamento de segunda a sábado.",
            )
        with c4:
            simultaneos_domingo = _numero(
                f"{nome} simultâneos aos domingos",
                opcoes_simultaneos,
                opcoes_simultaneos[-1],
                f"simultaneos_domingo_{cid}",
                "Pessoas ao mesmo tempo no meio do domingo. Não passa do simultâneo de segunda a sábado.",
            )
    elif abre_domingo:
        abertura_domingo = abertura
        fechamento_domingo = fechamento
        simultaneos_domingo = simultaneos

    coluna_trava, coluna_horas = st.columns([1, 2], vertical_alignment="center")
    with coluna_trava:
        # A opção semanal continua na lista e no solver. A tela não deixa escolher.
        st.session_state[f"travar_{cid}"] = "Travar escala mensal"
        rotulo_trava = st.selectbox(
            "Travamento da escala",
            list(OPCOES_TRAVA),
            key=f"travar_{cid}",
            disabled=True,
            persist_state="session",
            help=(
                "O turno de cada pessoa fica na tabela. "
                "Quem tem um turno fica nele o mês inteiro. Variável pode mudar de turno. "
                "Variável abertura fica nos três primeiros. Variável fechamento, nos dois últimos. "
                "A opção semanal continua no código."
                if cargo.get("turno_pessoa")
                else
                "Travado em escala mensal: o turno que a pessoa fizer vale o mês inteiro, "
                "inclusive sábado e domingo. A opção semanal continua no código."
            ),
        )
    coluna_horas.caption(resumo_horas(cargo))
    extras = {}
    for regra in regras_extras(cargo):
        if cargo.get("turno_pessoa") and regra["id"] == "turno_mensal":
            continue
        # Fora da tela. Vale o que a sessão já guardou, ou o padrão da regra.
        chave = f"regra_{cid}_{regra['id']}"
        extras[regra["id"]] = bool(st.session_state.get(chave, padrao_da_regra(regra)))
    return {
        "qtd": qtd,
        "abertura": abertura,
        "fechamento": fechamento,
        "simultaneos": simultaneos,
        "abertura_domingo": abertura_domingo,
        "fechamento_domingo": fechamento_domingo,
        "simultaneos_domingo": simultaneos_domingo,
        "qtd_domingo": qtd_domingo,
        "travar": OPCOES_TRAVA[rotulo_trava],
        "extras": extras,
    }


def _regras_da_tela(loja, cargo, numeros):
    regras = dict(loja["regras"] or {})
    regras.update(numeros["extras"])
    return regras_aplicaveis(cargo, regras)


loja = painel_loja(mensal=True, equipe=False)
abre_domingo = decodificar_classificacao(loja["classificacao"])["Domingo"] is not None

# st.caption(
#     "Cada aba é um cargo. Os números e o travamento ficam aqui. "
#     "As regras do cargo e as gerais continuam valendo. Gerar monta só a aba aberta."
# )

rotulos = {cargo["id"]: cargo["rotulo"] for cargo in CARGOS}
escolha = st.segmented_control(
    "Cargo",
    list(rotulos),
    default="balconista",
    format_func=rotulos.get,
    key="cargo_ativo",
    label_visibility="collapsed",
    width="stretch",
    persist_state="session",
)
cargo = cargo_por_id(escolha or "balconista")
numeros = _controles(cargo, abre_domingo)
regras = _regras_da_tela(loja, cargo, numeros)
foto_atual = _foto(loja, cargo, numeros)

competencia = f"{MESES[loja['mes'] - 1]} {loja['ano']}"
coluna_loja, coluna_class, coluna_comp, coluna_equipe, coluna_pico = st.columns(5)
coluna_loja.metric("Filial", loja["id_loja"])
coluna_class.metric("Classificação", loja["classificacao"])
coluna_comp.metric("Competência", competencia)
coluna_equipe.metric(cargo["rotulo"], numeros["qtd"])
if cargo["pico"] and loja["dia_pico"]:
    coluna_pico.metric("Pico", f"{loja['dia_pico']} · {loja['turno_pico']}")
else:
    coluna_pico.metric("Presença do turno", foto_atual["presenca"])

if cargo["pico"] and not loja["dia_pico"]:
    st.error(
        "Esta filial não tem venda no datalake provisório, "
        "então o dia e o turno de pico dos balconistas não fecham."
    )

with st.container(border=True):
    st.caption("Horários dos turnos")
    _mostrar_legenda(loja["classificacao"], foto_atual["jornada_min"])

opcoes_turno = None
if cargo.get("turno_pessoa"):
    opcoes_turno = opcoes_turno_pessoa(loja["classificacao"], foto_atual["jornada_min"])
    # st.caption(
    #     f"Escolha o gênero e o turno de cada {cargo['pessoa'].lower()}. "
    #     "Quem tem um turno fica nele o mês inteiro, inclusive sábado e domingo. "
    #     "No dia em que esse turno não existe, a pessoa folga. "
    #     "Variável pode mudar de turno para fechar a cobertura. "
    #     "Variável abertura só usa os três primeiros turnos do dia. "
    #     "Variável fechamento só usa os dois últimos. "
    #     "Feminino não trabalha dois domingos seguidos e não é obrigada a trabalhar no domingo. "
    #     "Se o turno dela não existe nesse dia, essa regra não entra. "
    #     "Masculino pode trabalhar dois domingos seguidos."
    # )
else:
    st.caption(f"Os nomes começam em {cargo['pessoa']} 1, {cargo['pessoa']} 2… Escreva o nome da pessoa na linha.")
nomes, turnos, generos = _nomes_editados(cargo, numeros["qtd"], opcoes_turno)
if turnos is not None:
    foto_atual["turnos_pessoas"] = tuple(turnos)
foto_atual["generos"] = tuple(generos)
ano_antes, mes_antes = mes_anterior(loja["ano"], loja["mes"])
registro_anterior = obter_escala_vigente(loja["id_loja"], ano_antes, mes_antes, cargo["id"])
por_nome = {}
if registro_anterior is not None:
    por_nome = continuidade_por_nome(
        registro_anterior["grade"],
        registro_anterior["ano"],
        registro_anterior["mes"],
        nomes,
    )
if por_nome:
    st.caption(
        f"Continua a escala de {MESES[mes_antes - 1]} {ano_antes} "
        f"para {len(por_nome)} pessoa(s) com o mesmo nome."
    )
elif registro_anterior is not None:
    st.caption(
        f"Há escala salva em {MESES[mes_antes - 1]} {ano_antes}, "
        "mas nenhum nome igual. Este mês começa do zero."
    )
continuidade = continuidade_por_id(por_nome, nomes)

caixa_botoes = st.container()
caixa_grade = st.container()
chave_gerada = f"escala_{cargo['id']}"
gerada = st.session_state.get(chave_gerada)
grade_tela = None
if gerada:
    with caixa_grade:
        foto = gerada["parametros"]
        grade_tela = _com_nomes(gerada["grade"], nomes)
        lacunas = [valor for valor in gerada["grade"]["Balconista"] if _eh_linha_lacuna(valor)]
        if lacunas:
            st.warning(
                f"A equipe não fecha as regras ligadas. "
                f"A grade inclui {len(lacunas)} lacuna(s): "
                "pessoas que faltam para a cobertura e a jornada serem respeitadas."
            )
        if _diferente(foto, foto_atual):
            st.warning(
                "Os parâmetros mudaram depois da geração. "
                "A grade usa a filial, a equipe e a competência de quando ela foi gerada."
            )
        grade_editor = grade_tela.copy()
        grade_editor.insert(0, "Excluir", False)
        config_grade = _config_grade(
            grade_editor,
            foto,
            gerada.get("regras"),
            cargo,
            loja["classificacao"],
            foto_atual["jornada_min"],
        )
        config_grade["Excluir"] = st.column_config.CheckboxColumn(
            "Excluir",
            help="Marque a pessoa ou a lacuna e use o botão para tirá-la antes de salvar.",
            default=False,
        )
        editado = st.data_editor(
            grade_editor,
            num_rows="fixed",
            hide_index=True,
            width="stretch",
            key=f"grade_mensal_{cargo['id']}_{gerada.get('versao', 0)}",
            column_config=config_grade,
        )
        excluir = st.button(
            "Excluir marcados",
            icon=":material/person_remove:",
            key=f"excluir_mensal_{cargo['id']}",
        )
        estado_edicao = _aplicar_edicao(gerada, editado, excluir)
        if excluir and estado_edicao == "tirou":
            gerada["versao"] = int(gerada.get("versao", 0)) + 1
            st.session_state[chave_gerada] = gerada
            st.rerun()
        elif excluir and estado_edicao == "nada":
            st.warning("Marque Excluir na pessoa ou na lacuna que sai da grade.")
        elif excluir and estado_edicao == "todos":
            st.warning("A grade precisa ficar com pelo menos uma linha.")
        st.session_state[chave_gerada] = gerada
        grade_tela = _com_nomes(gerada["grade"], nomes)
        st.caption("Pessoas trabalhando em cada dia. Lacuna entra na conta.")
        st.dataframe(linha_trabalhando(grade_tela), hide_index=True, width="stretch")
        with st.expander("Grade colorida"):
            st.html(tabela_mensal(grade_tela, foto["ano"], foto["mes"]))

foto_tela = gerada["parametros"] if gerada else None
ja_salva = bool(
    gerada
    and gerada.get("codigo")
    and gerada.get("nomes_salvos") == nomes
    and foto_tela is not None
    and not _diferente(foto_tela, foto_atual)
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
        key=f"gerar_mensal_{cargo['id']}",
    )
    validar = botao_validar.button(
        "Validar",
        type="primary",
        icon=":material/rule:",
        width="stretch",
        key=f"validar_mensal_{cargo['id']}",
        disabled=grade_tela is None,
    )
    salvar = botao_salvar.button(
        "Salvar",
        type="primary",
        icon=":material/save:",
        width="stretch",
        key=f"salvar_mensal_{cargo['id']}",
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
        key=f"exportar_mensal_{cargo['id']}",
        disabled=arquivo is None,
    )

if gerar:
    if cargo["pico"] and not loja["dia_pico"]:
        st.error("**Falha na geração:** o dia de pico dos balconistas não está no datalake.")
    else:
        with st.spinner(f"Montando o mês de {cargo['rotulo'].lower()}..."):
            try:
                df_mes = gerar_escala_mensal(
                    loja["id_loja"],
                    loja["classificacao"],
                    numeros["qtd"],
                    numeros["abertura"],
                    numeros["abertura_domingo"],
                    loja["dia_pico"],
                    loja["turno_pico"],
                    loja["ano"],
                    loja["mes"],
                    numeros["travar"],
                    regras,
                    numeros["fechamento"],
                    numeros["fechamento_domingo"],
                    numeros["simultaneos"],
                    numeros["simultaneos_domingo"],
                    jornada_min=foto_atual["jornada_min"],
                    qtd_domingo=numeros["qtd_domingo"],
                    rotulo_equipe=cargo["rotulo"].lower(),
                    continuidade=continuidade,
                    turnos_pessoas=turnos,
                    generos=generos,
                )
                versao = st.session_state.get(f"versao_{cargo['id']}", 0) + 1
                st.session_state[f"versao_{cargo['id']}"] = versao
                st.session_state[chave_gerada] = {
                    "parametros": foto_atual,
                    "regras": dict(regras),
                    "grade": df_mes,
                    "codigo": None,
                    "nomes_salvos": None,
                    "grade_salva": None,
                    "versao": versao,
                }
                st.session_state.pop(f"diagnostico_{cargo['id']}", None)
                st.rerun()
            except ValueError as erro:
                st.error(f"**Falha na geração:** {erro}")

if validar and gerada and grade_tela is not None:
    foto = gerada["parametros"]
    st.session_state[f"diagnostico_{cargo['id']}"] = {
        "assinatura": _assinatura(gerada["grade"]),
        "resultado": diagnosticar_escala(
            grade_tela,
            loja["classificacao"],
            foto["min_simultaneos"],
            foto["min_simultaneos_domingo"],
            foto["dia_pico"],
            foto["turno_pico"],
            foto["ano"],
            foto["mes"],
            foto["travar"],
            regras,
            foto.get("min_fechamento"),
            foto.get("min_fechamento_domingo"),
            foto.get("simultaneos", 0),
            foto.get("simultaneos_domingo"),
            jornada_min=foto["jornada_min"],
            qtd_domingo=foto.get("qtd_domingo"),
            auditar_fechamento=cargo["fechamento"],
            continuidade=por_nome,
            turnos_pessoas=turnos,
            generos=generos,
        ),
    }

if salvar and gerada and grade_tela is not None:
    foto = gerada["parametros"]
    if not pode_filial(foto["id_loja"]):
        st.error("Esta filial não está no acesso deste usuário.")
        st.stop()
    st.session_state[f"diagnostico_{cargo['id']}"] = {
        "assinatura": _assinatura(gerada["grade"]),
        "resultado": diagnosticar_escala(
            grade_tela,
            loja["classificacao"],
            foto["min_simultaneos"],
            foto["min_simultaneos_domingo"],
            foto["dia_pico"],
            foto["turno_pico"],
            foto["ano"],
            foto["mes"],
            foto["travar"],
            regras,
            foto.get("min_fechamento"),
            foto.get("min_fechamento_domingo"),
            foto.get("simultaneos", 0),
            foto.get("simultaneos_domingo"),
            jornada_min=foto["jornada_min"],
            qtd_domingo=foto.get("qtd_domingo"),
            auditar_fechamento=cargo["fechamento"],
            continuidade=por_nome,
            turnos_pessoas=turnos,
            generos=generos,
        ),
    }
    codigo, substituiu = salvar_escala(foto, grade_tela)
    gerada["codigo"] = codigo
    gerada["substituiu"] = substituiu
    gerada["nomes_salvos"] = list(nomes)
    gerada["grade_salva"] = gerada["grade"].copy()
    st.session_state[chave_gerada] = gerada
    st.rerun()

gerada = st.session_state.get(chave_gerada)
if not gerada:
    st.info(f"Gere a competência de {cargo['rotulo'].lower()} para revisar a grade e gravar um código.")
    st.stop()

foto = gerada["parametros"]
st.success(
    f"Escala de {cargo['rotulo'].lower()} de {MESES[foto['mes'] - 1]} {foto['ano']} "
    f"da filial {foto['id_loja']} ({foto['classificacao']})."
)
diagnostico = st.session_state.get(f"diagnostico_{cargo['id']}")
if diagnostico and grade_tela is not None and diagnostico["assinatura"] == _assinatura(gerada["grade"]):
    _mostrar_diagnostico(diagnostico["resultado"])
elif diagnostico:
    st.info("A grade mudou depois da última validação.")

if gerada.get("codigo") and ja_salva:
    st.caption("Código desta gravação")
    st.code(gerada["codigo"], language=None)
    if gerada.get("substituiu"):
        st.caption("Esta gravação substituiu a escala anterior da mesma filial, cargo e mês.")
