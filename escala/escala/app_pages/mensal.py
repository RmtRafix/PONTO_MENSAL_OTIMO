from datetime import date

import pandas as pd
import streamlit as st

from acesso import pode_filial
from banco import obter_escala_vigente, salvar_escala
from feriados import feriados_no_mes
from grade import SIGLA_DIA, editor_colorido, grade_do_editor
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
    minutos_da_jornada,
    opcoes_turno_funcoes,
    opcoes_turno_pessoa,
    quinto_dia_util,
    padrao_da_regra,
    regras_aplicaveis,
    regras_extras,
    resumo_horas,
    resumo_lideranca,
    rotulo_genero,
    texto_presenca,
)
from painel import MESES, painel_loja
from planilha import baixar_agora, bytes_excel, nome_arquivo


OPCOES_TRAVA = {
    "Travar escala semanal": "semanal",
    "Travar escala mensal": "mensal",
}


def _foto(loja, cargo, numeros):
    jornada = jornada_do_cargo(cargo)
    foto = {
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
        "jornada_min": jornada,
        "presenca": texto_presenca(jornada),
    }
    if cargo.get("funcoes") and numeros.get("funcoes"):
        foto["funcoes_qtd"] = tuple(
            (funcao["id"], int(numeros["funcoes"][funcao["id"]]))
            for funcao in cargo["funcoes"]
        )
        foto["so_dias_uteis"] = True
        foto["horas_trabalho"] = "42 h gerente, líder e subgerente; 40 h farmacêutico"
        foto["presenca"] = "9h24 e 9h"
        foto["jornadas_pessoas"] = tuple(
            minutos_da_jornada(funcao["horas_trabalho"])
            for funcao in cargo["funcoes"]
            for _ in range(int(numeros["funcoes"][funcao["id"]]))
        )
    return foto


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


def _texto_nome_funcao(funcao, valor, indice):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return f"{funcao['pessoa']} {indice}"
    texto = str(valor).strip()
    return texto or f"{funcao['pessoa']} {indice}"


def _equipe_funcao(cargo, funcao, qtd, validos):
    chave = f"equipe_{cargo['id']}_{funcao['id']}"
    guardado = st.session_state.get(chave)
    guardado = guardado if isinstance(guardado, dict) else {}
    nomes = list(guardado.get("nomes") or [])
    generos = list(guardado.get("generos") or [])
    turnos = list(guardado.get("turnos") or [])
    while len(nomes) < qtd:
        nomes.append(f"{funcao['pessoa']} {len(nomes) + 1}")
    while len(generos) < qtd:
        generos.append(GENERO_MASCULINO)
    while len(turnos) < qtd:
        turnos.append(TURNO_VARIAVEL)
    nomes = [_texto_nome_funcao(funcao, valor, indice) for indice, valor in enumerate(nomes[:qtd], 1)]
    generos = [codigo_genero(valor) for valor in generos[:qtd]]
    turnos = [codigo_turno_pessoa(valor, validos) for valor in turnos[:qtd]]
    return nomes, generos, turnos


def _persistir_funcao(cargo, funcao, nomes, generos, turnos):
    chave = f"equipe_{cargo['id']}_{funcao['id']}"
    guardado = st.session_state.get(chave)
    guardado = guardado if isinstance(guardado, dict) else {}
    nomes_full = list(guardado.get("nomes") or [])
    generos_full = list(guardado.get("generos") or [])
    turnos_full = list(guardado.get("turnos") or [])
    qtd = len(nomes)
    if len(nomes_full) < qtd:
        nomes_full.extend([""] * (qtd - len(nomes_full)))
    if len(generos_full) < qtd:
        generos_full.extend([GENERO_MASCULINO] * (qtd - len(generos_full)))
    if len(turnos_full) < qtd:
        turnos_full.extend([TURNO_VARIAVEL] * (qtd - len(turnos_full)))
    nomes_full[:qtd] = nomes
    generos_full[:qtd] = generos
    turnos_full[:qtd] = turnos
    st.session_state[chave] = {
        "nomes": nomes_full,
        "generos": generos_full,
        "turnos": turnos_full,
    }


def _nomes_funcoes(cargo, quantidades, opcoes_turno):
    faixas = {TURNO_VARIAVEL, TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO}
    validos = {codigo for codigo, _rotulo in opcoes_turno if codigo not in faixas}
    blocos = []
    for funcao in cargo["funcoes"]:
        qtd = int(quantidades[funcao["id"]])
        if qtd <= 0:
            continue
        nomes, generos, turnos = _equipe_funcao(cargo, funcao, qtd, validos)
        blocos.append((funcao, nomes, generos, turnos))
    if not blocos:
        st.caption("Informe pelo menos uma pessoa para montar a equipe.")
        return [], None, []
    rotulo_por_codigo = dict(opcoes_turno)
    quadro = pd.DataFrame({
        "Função": [funcao["pessoa"] for funcao, nomes, _, _ in blocos for _ in nomes],
        "Nome": [nome for _, nomes, _, _ in blocos for nome in nomes],
        "Gênero": [rotulo_genero(valor) for _, _, generos, _ in blocos for valor in generos],
        "Turno": [
            rotulo_por_codigo.get(codigo, TURNO_VARIAVEL)
            for _, _, _, turnos in blocos
            for codigo in turnos
        ],
    })
    contagem = "-".join(str(int(quantidades[funcao["id"]])) for funcao in cargo["funcoes"])
    editado = st.data_editor(
        quadro,
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        key=f"editor_funcoes_{cargo['id']}_{contagem}_{'-'.join(sorted(validos))}",
        column_config={
            "Função": st.column_config.TextColumn("Função", disabled=True),
            "Nome": st.column_config.TextColumn(
                "Nome",
                help="Troque pelo nome da pessoa. O padrão é a função e o número.",
                required=True,
            ),
            "Gênero": _coluna_genero(),
            "Turno": st.column_config.SelectboxColumn(
                "Turno",
                help=(
                    "A sigla vale de segunda a sexta. Sábado e domingo ficam em DSR. "
                    "O horário de cada função está na legenda. "
                    "Um turno deixa a pessoa nele o mês inteiro. "
                    "Variável usa o turno mais cedo e repete no mês. "
                    "Variável abertura fica nos três primeiros. "
                    "Variável fechamento, nos dois últimos."
                ),
                options=[rotulo for _codigo, rotulo in opcoes_turno],
                required=True,
            ),
        },
    )
    nomes_saida = []
    generos_saida = []
    turnos_saida = []
    cursor = 0
    for funcao, _nomes, _generos, _turnos in blocos:
        qtd = len(_nomes)
        fatia = editado.iloc[cursor:cursor + qtd]
        cursor += qtd
        nomes = [
            _texto_nome_funcao(funcao, valor, indice)
            for indice, valor in enumerate(fatia["Nome"], 1)
        ]
        generos = [codigo_genero(valor) for valor in fatia["Gênero"]]
        turnos = [codigo_turno_pessoa(valor, validos) for valor in fatia["Turno"]]
        _persistir_funcao(cargo, funcao, nomes, generos, turnos)
        nomes_saida.extend(nomes)
        generos_saida.extend(generos)
        turnos_saida.extend(turnos)
    return nomes_saida, turnos_saida, generos_saida


def _gerar_por_jornada(loja, cargo, numeros, regras, nomes, turnos, generos, por_nome):
    funcoes = []
    for funcao in cargo["funcoes"]:
        funcoes.extend([funcao] * int(numeros["funcoes"][funcao["id"]]))
    if len(funcoes) != len(nomes):
        raise ValueError("A equipe da aba não fecha com os nomes.")
    grupos = {}
    for indice, funcao in enumerate(funcoes):
        grupos.setdefault(funcao["horas_trabalho"], []).append(indice)
    por_indice = {}
    lacunas = []
    colunas = None
    for horas, indices in grupos.items():
        nomes_grupo = [nomes[indice] for indice in indices]
        turnos_grupo = [turnos[indice] for indice in indices] if turnos is not None else None
        generos_grupo = [generos[indice] for indice in indices]
        por_grupo = {nome: por_nome[nome] for nome in nomes_grupo if nome in por_nome}
        df = gerar_escala_mensal(
            loja["id_loja"],
            loja["classificacao"],
            len(indices),
            0,
            0,
            loja["dia_pico"],
            loja["turno_pico"],
            loja["ano"],
            loja["mes"],
            numeros["travar"],
            regras,
            0,
            0,
            0,
            0,
            jornada_min=minutos_da_jornada(horas),
            qtd_domingo=None,
            rotulo_equipe=cargo["rotulo"].lower(),
            continuidade=continuidade_por_id(por_grupo, nomes_grupo),
            turnos_pessoas=turnos_grupo,
            generos=generos_grupo,
            so_dias_uteis=True,
        )
        if colunas is None:
            colunas = list(df.columns)
        reais = []
        for _, serie in df.iterrows():
            if _eh_linha_lacuna(serie["Balconista"]):
                lacunas.append(serie)
            else:
                reais.append(serie)
        if len(reais) != len(indices):
            raise ValueError("A geração não devolveu uma linha para cada pessoa.")
        for indice, serie in zip(indices, reais):
            por_indice[indice] = serie
    linhas = [
        {coluna: por_indice[indice][coluna] for coluna in colunas}
        for indice in range(len(nomes))
    ]
    for serie in lacunas:
        linhas.append({coluna: serie[coluna] for coluna in colunas})
    return pd.DataFrame(linhas)


def _turnos_fora_da_funcao(loja, cargo, numeros, turnos):
    if not turnos:
        return ""
    faixa = decodificar_classificacao(loja["classificacao"])["Segunda"]
    problemas = []
    cursor = 0
    for funcao in cargo["funcoes"]:
        qtd = int(numeros["funcoes"][funcao["id"]])
        jornada = minutos_da_jornada(funcao["horas_trabalho"])
        existentes = set(calcular_horarios_turnos(faixa[0], faixa[1], jornada))
        presenca = texto_presenca(jornada)
        for indice in range(qtd):
            codigo = turnos[cursor + indice]
            if codigo in (TURNO_VARIAVEL, TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
                continue
            if codigo not in existentes:
                problemas.append(
                    f"{funcao['pessoa']} {indice + 1} marcou {codigo}, "
                    f"que não existe na presença de {presenca}."
                )
        cursor += qtd
    if not problemas:
        return ""
    return " ".join(problemas)


def _eh_linha_lacuna(valor):
    return str(valor).strip().lower().startswith("lacuna")


def _rotulo_lacuna(valor):
    partes = str(valor).strip().replace("_", " ").split()
    if len(partes) == 2 and partes[1].isdigit():
        return f"Lacuna {int(partes[1])}"
    return str(valor).strip().replace("_", " ")


def _mudou_base(foto, atual):
    return any(
        foto.get(chave) != atual.get(chave)
        for chave in ("id_loja", "classificacao", "ano", "mes", "cargo")
    )


def _funcoes_das_linhas(cargo, numeros, grade):
    if not cargo.get("funcoes"):
        return []
    pessoas = []
    for funcao in cargo["funcoes"]:
        pessoas.extend([funcao["pessoa"]] * int(numeros["funcoes"][funcao["id"]]))
    saida = []
    indice = 0
    for nome in grade["Balconista"]:
        if _eh_linha_lacuna(nome):
            saida.append("")
            continue
        saida.append(pessoas[indice] if indice < len(pessoas) else "")
        indice += 1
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


def _com_nomes(grade, nomes):
    saida = grade.copy()
    for coluna in saida.columns:
        if not str(coluna).isdigit():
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
    return [coluna for coluna in grade.columns if str(coluna).isdigit()]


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
    manter = [not item for item in marcados]
    gerada["grade"] = base.loc[manter].reset_index(drop=True)
    if gerada.get("funcoes"):
        gerada["funcoes"] = [
            funcao for funcao, fica in zip(gerada["funcoes"], manter) if fica
        ]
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


def _blocos_funcoes(classificacao, dia, regras, funcoes):
    blocos = []
    horas_vistas = set()
    for funcao in funcoes:
        horas = funcao["horas_trabalho"]
        if horas in horas_vistas:
            continue
        horas_vistas.add(horas)
        pessoas = [item["pessoa"] for item in funcoes if item["horas_trabalho"] == horas]
        blocos.append((
            horas,
            pessoas,
            detalhe_do_dia(classificacao, dia, regras, minutos_da_jornada(horas)),
        ))
    return blocos


def _config_grade(grade, foto, regras, cargo, classificacao=None, jornada_min=None, funcoes=None):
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
        if funcoes:
            config[coluna] = _coluna_funcoes(dia, quinto, feriados, classificacao, regras, funcoes)
            continue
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


def _coluna_funcoes(dia, quinto, feriados, classificacao, regras, funcoes):
    blocos = _blocos_funcoes(classificacao, dia, regras, funcoes)
    opcoes = []
    linhas = []
    if dia.weekday() >= 5:
        linhas.append("Esta equipe trabalha só de segunda a sexta. A geração deixa DSR.")
        opcoes.extend([DSR, FERIAS, FOLGA_BANCO])
        if dia in feriados:
            linhas.append(feriados[dia])
        return st.column_config.SelectboxColumn(
            _rotulo_coluna(dia, quinto, feriados),
            options=opcoes,
            required=True,
            help=" · ".join(linhas),
        )
    linhas.append("Trabalho de segunda a sexta.")
    for horas, pessoas, detalhe in blocos:
        if detalhe["horario"] is None:
            continue
        linhas.append(
            f"{', '.join(pessoas)}: presença de {texto_presenca(minutos_da_jornada(horas))}"
        )
        for codigo in detalhe["turnos"]:
            if codigo not in opcoes:
                opcoes.append(codigo)
            linhas.append(f"{codigo} · {detalhe['faixas'].get(codigo, codigo)}")
    if DSR not in opcoes:
        linhas.append(f"{DSR}: descanso semanal")
    linhas.append(f"{FERIAS}: férias")
    linhas.append(f"{FOLGA_BANCO}: folga banco de horas")
    if dia in feriados:
        linhas.append(feriados[dia])
    opcoes.extend([DSR, FERIAS, FOLGA_BANCO])
    return st.column_config.SelectboxColumn(
        _rotulo_coluna(dia, quinto, feriados),
        options=opcoes,
        required=True,
        help=" · ".join(linhas),
    )


def _mostrar_legenda_funcoes(classificacao, funcoes):
    faixa = decodificar_classificacao(classificacao)["Segunda"]
    blocos = []
    horas_vistas = set()
    for funcao in funcoes:
        if funcao["horas_trabalho"] in horas_vistas:
            continue
        horas_vistas.add(funcao["horas_trabalho"])
        pessoas = [item["pessoa"] for item in funcoes if item["horas_trabalho"] == funcao["horas_trabalho"]]
        blocos.append((funcao["horas_trabalho"], pessoas))
    colunas = st.columns(len(blocos) + 1)
    for coluna, (horas, pessoas) in zip(colunas, blocos):
        with coluna:
            jornada = minutos_da_jornada(horas)
            turnos = calcular_horarios_turnos(faixa[0], faixa[1], jornada)
            linhas = [
                f"<div style='font-weight:600;color:#173989'>Segunda a sexta · {texto_presenca(jornada)}</div>",
                f"<div>{', '.join(pessoas)}</div>",
            ]
            for codigo, horario in turnos.items():
                linhas.append(f"<div><b>{codigo}</b> · {horario}</div>")
            st.markdown(
                "<div style='font-size:0.92rem;line-height:1.45'>" + "".join(linhas) + "</div>",
                unsafe_allow_html=True,
            )
    with colunas[-1]:
        st.markdown("**Sábado e domingo**")
        st.caption("Folga. A geração deixa DSR.")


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
    quantidades = None
    if cargo.get("funcoes"):
        quantidades = {}
        colunas = st.columns(len(cargo["funcoes"]))
        for coluna, funcao in zip(colunas, cargo["funcoes"]):
            with coluna:
                quantidades[funcao["id"]] = _numero(
                    funcao["rotulo"],
                    range(0, 21),
                    funcao["padrao_qtd"],
                    f"qtd_{cid}_{funcao['id']}",
                    "Pessoas desta função na grade. Trabalham só de segunda a sexta.",
                )
        qtd = sum(quantidades.values())
        abertura = 0
        fechamento = 0
        simultaneos = 0
        campos = []
    else:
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
                "O turno marcado vale de segunda a sexta. Sábado e domingo ficam em DSR. "
                "Variável usa o turno mais cedo da faixa e repete no mês. "
                "Variável abertura fica nos três primeiros. Variável fechamento, nos dois últimos."
                if cargo.get("so_dias_uteis")
                else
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
    coluna_horas.caption(resumo_lideranca() if cargo.get("funcoes") else resumo_horas(cargo))
    extras = {}
    for regra in regras_extras(cargo):
        if cargo.get("turno_pessoa") and regra["id"] == "turno_mensal":
            continue
        # Fora da tela. Vale o que a sessão já guardou, ou o padrão da regra.
        chave = f"regra_{cid}_{regra['id']}"
        extras[regra["id"]] = bool(st.session_state.get(chave, padrao_da_regra(regra)))
    return {
        "qtd": qtd,
        "funcoes": quantidades,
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
if st.session_state.get("cargo_ativo") not in rotulos:
    st.session_state["cargo_ativo"] = "balconista"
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
if numeros.get("funcoes"):
    st.caption(
        " · ".join(
            f"{funcao['pessoa']}: {numeros['funcoes'][funcao['id']]}"
            for funcao in cargo["funcoes"]
        )
        + ". Trabalham só de segunda a sexta."
    )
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
    if cargo.get("funcoes"):
        _mostrar_legenda_funcoes(loja["classificacao"], cargo["funcoes"])
    else:
        _mostrar_legenda(loja["classificacao"], foto_atual["jornada_min"])

opcoes_turno = None
if cargo.get("funcoes"):
    opcoes_turno = opcoes_turno_funcoes(loja["classificacao"], cargo["funcoes"])
elif cargo.get("turno_pessoa"):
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
if cargo.get("funcoes"):
    nomes, turnos, generos = _nomes_funcoes(cargo, numeros["funcoes"], opcoes_turno)
else:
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
if gerada and _mudou_base(gerada["parametros"], foto_atual):
    st.session_state.pop(chave_gerada, None)
    st.session_state.pop(f"diagnostico_{cargo['id']}", None)
    gerada = None
    st.info("A filial ou a competência mudou. Gere a escala de novo.")
grade_tela = None
acao_grade = None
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
            cargo.get("funcoes"),
        )
        specs = []
        for coluna in _colunas_dia(grade_editor):
            item = config_grade[coluna]
            specs.append({
                "coluna": str(coluna),
                "opcoes": list(item["type_config"]["options"]),
                "ajuda": item.get("help") or "",
                "desabilitada": bool(item.get("disabled")),
            })
        versao_grade = int(gerada.get("versao", 0))
        chave_local = f"escala-grade-{cargo['id']}-{versao_grade}"
        valor_editor = editor_colorido(
            grade_editor,
            foto["ano"],
            foto["mes"],
            specs,
            cargo["pessoa"],
            f"grade_mensal_{cargo['id']}_{versao_grade}",
            chave_local,
            salvar_desabilitado=bool(
                gerada.get("codigo")
                and gerada.get("nomes_salvos") == nomes
                and not _diferente(foto, foto_atual)
                and _turnos_iguais(gerada["grade"], gerada.get("grade_salva"))
            ),
        )
        chave_pedido = f"grade_pedido_{cargo['id']}"
        acao_grade = None
        if valor_editor and valor_editor.get("pedido") != st.session_state.get(chave_pedido):
            st.session_state[chave_pedido] = valor_editor.get("pedido")
            editado = grade_do_editor(valor_editor, grade_editor)
            acao_grade = valor_editor.get("acao")
            estado_edicao = _aplicar_edicao(gerada, editado, acao_grade == "excluir")
            if acao_grade == "excluir" and estado_edicao == "tirou":
                gerada["versao"] = versao_grade + 1
                st.session_state[chave_gerada] = gerada
                st.rerun()
            elif acao_grade == "excluir" and estado_edicao == "nada":
                st.warning("Marque Excluir na pessoa ou na lacuna que sai da grade.")
            elif acao_grade == "excluir" and estado_edicao == "todos":
                st.warning("A grade precisa ficar com pelo menos uma linha.")
            st.session_state[chave_gerada] = gerada
            grade_tela = _com_nomes(gerada["grade"], nomes)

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
    gerar = st.button(
        "Gerar",
        type="primary",
        icon=":material/play_arrow:",
        width="stretch",
        key=f"gerar_mensal_{cargo['id']}",
    )
    if acao_grade == "exportar" and arquivo is not None:
        baixar_agora(arquivo, nome_xls)
        st.download_button(
            "Baixar planilha",
            data=arquivo,
            file_name=nome_xls,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            icon=":material/download:",
            width="stretch",
            key=f"exportar_mensal_{cargo['id']}_{gerada.get('versao', 0) if gerada else 0}",
        )

if gerar:
    if cargo["pico"] and not loja["dia_pico"]:
        st.error("**Falha na geração:** o dia de pico dos balconistas não está no datalake.")
    elif cargo.get("funcoes") and numeros["qtd"] < 1:
        st.error("**Falha na geração:** informe pelo menos uma pessoa em Liderança e Farma.")
    elif cargo.get("funcoes") and (fora := _turnos_fora_da_funcao(loja, cargo, numeros, turnos)):
        st.error(f"**Falha na geração:** {fora}")
    else:
        with st.spinner(f"Montando o mês de {cargo['rotulo'].lower()}..."):
            try:
                if cargo.get("funcoes"):
                    df_mes = _gerar_por_jornada(
                        loja, cargo, numeros, regras, nomes, turnos, generos, por_nome,
                    )
                else:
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
                    "funcoes": _funcoes_das_linhas(cargo, numeros, df_mes),
                    "codigo": None,
                    "nomes_salvos": None,
                    "grade_salva": None,
                    "versao": versao,
                }
                st.session_state.pop(f"diagnostico_{cargo['id']}", None)
                st.rerun()
            except ValueError as erro:
                st.error(f"**Falha na geração:** {erro}")

if acao_grade == "validar" and gerada and grade_tela is not None:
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
            so_dias_uteis=bool(foto.get("so_dias_uteis")),
            jornadas_pessoas=foto.get("jornadas_pessoas"),
        ),
    }

if acao_grade == "salvar" and gerada and grade_tela is not None:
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
            so_dias_uteis=bool(foto.get("so_dias_uteis")),
            jornadas_pessoas=foto.get("jornadas_pessoas"),
        ),
    }
    codigo, substituiu = salvar_escala(
        foto,
        _grade_para_salvar(grade_tela, gerada.get("funcoes") or []),
    )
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
