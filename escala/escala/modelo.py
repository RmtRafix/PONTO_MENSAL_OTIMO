import calendar
from datetime import date, datetime, timedelta

import pandas as pd
from ortools.sat.python import cp_model

from feriados import feriados_no_mes


DIAS_SEMANA = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']
INTERVALO_MIN = 60
FORMATO_HORA = "%H:%M"


def minutos_da_jornada(horas_trabalho):
    # O intervalo de 1 h entra na presença e só existe nos 5 dias trabalhados.
    # 42 h de trabalho viram 8h24 + 1 h = 9h24 por turno, 47 h de presença na semana.
    # 40 h viram 8 h + 1 h = 9 h por turno, 45 h de presença.
    # Não são 49 h nem 47 h no farmacêutico: isso somaria intervalo também nos dois dias de folga.
    return (int(horas_trabalho) * 60) // 5 + INTERVALO_MIN


def texto_presenca(minutos):
    horas, resto = divmod(int(minutos), 60)
    if resto:
        return f"{horas}h{resto:02d}"
    return f"{horas}h"


JORNADA_MIN = minutos_da_jornada(42)
JORNADA = timedelta(minutes=JORNADA_MIN)
DESCANSO_MINIMO = 11 * 60
# Da abertura até o turno que fecha a loja, o início seguinte fica uma hora depois.
PASSO_TURNO = 60

PESO_PICO = 1000
PESO_EMPATE = 10
PESO_TURNO_PICO = 1
PESO_DUAS_FOLGAS = 500
PESO_FDS_SEGUIDO = 100
PESO_FOLGA_FDS = 30
PESO_TETO_FDS = 5
PESO_QUINTO = 1500
PESO_TURNO_SEMANAL = 20
PESO_INICIO = 1
PESO_ESPALHAR = 25
PESO_FECHAMENTO = 40
PESO_SIMULTANEO = 80
# Acima disso a geração trata o mês como inviável. A tentativa menor sobe até aqui.
TETO_LACUNAS = 16
TURNO_VARIAVEL = "Variável"
TURNO_VARIAVEL_ABERTURA = "Variável abertura"
TURNO_VARIAVEL_FECHAMENTO = "Variável fechamento"
DSR = "DSR"
FERIAS = "FER"
FOLGA_BANCO = "FB"
TURNOS_LOJA_FECHADA = [f"T{indice}" for indice in range(1, 10)]
GENERO_MASCULINO = "M"
GENERO_FEMININO = "F"
ROTULO_MASCULINO = "Masculino"
ROTULO_FEMININO = "Feminino"

REGRAS = [
    {
        "id": "um_turno_por_dia",
        "grupo": "Duras",
        "rotulo": "Um turno por dia",
        "ajuda": "A célula do dia só aceita um turno ou folga. Continua ligada.",
        "fixa": True,
    },
    {
        "id": "loja_fechada",
        "grupo": "Duras",
        "rotulo": "Loja fechada sem trabalho",
        "ajuda": "No dia sem expediente todo mundo fica de folga. Essa folga entra nas duas folgas da semana.",
        "fixa": False,
    },
    {
        "id": "escala_5x2",
        "grupo": "Duras",
        "rotulo": "Cinco turnos de sábado a sexta",
        "ajuda": "Na semana de sábado a sexta há exatamente 5 turnos, então exatamente 2 folgas. Dia de loja fechada conta como folga. A semana que entra no mês seguinte fica para ele completar.",
        "fixa": False,
    },
    {
        "id": "max_cinco_seguidos",
        "grupo": "Duras",
        "rotulo": "No máximo cinco dias de trabalho seguidos",
        "ajuda": "Vale em qualquer sequência do mês, com ou sem virada de semana. Não é de segunda a sexta. No sexto dia seguido tem de haver folga.",
        "fixa": False,
    },
    {
        "id": "descanso_11h",
        "grupo": "Duras",
        "rotulo": "Descanso de 11 horas",
        "ajuda": "Entre o fim de um turno e o início do próximo dia sobram pelo menos 11 horas.",
        "fixa": False,
    },
    {
        "id": "max_duas_folgas",
        "grupo": "Duras",
        "rotulo": "No máximo duas folgas seguidas",
        "ajuda": "Três folgas em dias corridos não entra, inclusive na virada da semana.",
        "fixa": False,
    },
    {
        "id": "max_folgas_7dias",
        "grupo": "Duras",
        "rotulo": "No máximo cinco trabalhos a cada 7 dias",
        "ajuda": "Em qualquer 7 dias corridos há pelo menos 2 folgas e no máximo 3. A terceira só aparece na janela que atravessa a sexta. A semana de sábado a sexta continua com 2. Não desliga.",
        "fixa": True,
    },
    {
        "id": "max_dois_domingos",
        "grupo": "Duras",
        "rotulo": "No máximo dois domingos seguidos",
        "ajuda": "Se trabalhar dois domingos, o domingo seguinte é folga. Vale na virada do mês. Não desliga.",
        "fixa": True,
    },
    {
        "id": "dia_pico",
        "grupo": "Duras",
        "rotulo": "Dia de pico mais cheio",
        "ajuda": "Pelo menos o dobro do mínimo e ninguém a mais em outro dia da semana.",
        "fixa": False,
        "padrao": False,
    },
    {
        "id": "feriado",
        "grupo": "Duras",
        "rotulo": "Feriado com folga extra",
        "ajuda": "O feriado usa a cobertura de domingo. A semana não ganha uma terceira folga.",
        "fixa": False,
        "padrao": False,
    },
    {
        "id": "turno_mensal",
        "grupo": "Duras",
        "rotulo": "Turno travado no mês",
        "ajuda": "Só vale com o travamento mensal. A pessoa usa um turno o mês inteiro.",
        "fixa": False,
    },
    {
        "id": "pref_duas_folgas",
        "grupo": "Preferências",
        "rotulo": "Reduzir duas folgas seguidas",
        "ajuda": "Empurra o par de folgas para o mínimo que a cobertura deixar, inclusive sábado com domingo.",
        "fixa": False,
    },
    {
        "id": "pref_fim_de_semana",
        "grupo": "Preferências",
        "rotulo": "Revezar fim de semana",
        "ajuda": "Evita a mesma pessoa de folga em dois fins de semana seguidos.",
        "fixa": False,
    },
    {
        "id": "pref_quinto_dia",
        "grupo": "Preferências",
        "rotulo": "Menos folga no 5º dia útil",
        "ajuda": "Reduz a folga nesse dia. Não obriga folga zero.",
        "fixa": False,
    },
    {
        "id": "pref_turno_semanal",
        "grupo": "Preferências",
        "rotulo": "Mesmo turno de segunda a sexta",
        "ajuda": "Dentro da semana, quando o travamento está em semanal.",
        "fixa": False,
    },
    {
        "id": "pref_pico",
        "grupo": "Preferências",
        "rotulo": "Encolher o dia de pico",
        "ajuda": "Menor pico que ainda seja o dia mais cheio, com gente no turno de pico.",
        "fixa": False,
    },
    {
        "id": "pref_inicio",
        "grupo": "Preferências",
        "rotulo": "Turnos do início do dia",
        "ajuda": "Espalha a equipe nos turnos da manhã e deixa o fechamento no mínimo.",
        "fixa": False,
    },
]

# Valem para qualquer cargo. Pico, fim de semana e turno do início ficam no cargo.
REGRAS_GERAIS = (
    "um_turno_por_dia",
    "loja_fechada",
    "escala_5x2",
    "max_cinco_seguidos",
    "descanso_11h",
    "max_duas_folgas",
    "max_folgas_7dias",
    "max_dois_domingos",
    "feriado",
    "pref_duas_folgas",
    "pref_quinto_dia",
)
REGRAS_TRAVA = ("turno_mensal", "pref_turno_semanal")

CARGOS = (
    {
        "id": "balconista",
        "rotulo": "Balconistas",
        "pessoa": "Balconista",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": True,
        "pref_inicio": True,
        "pico": True,
        "fim_de_semana": True,
        "turno_pessoa": True,
        "padrao_qtd": 5,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 3,
    },
    {
        "id": "fiscal",
        "rotulo": "Fiscais de loja",
        "pessoa": "Fiscal",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": True,
        "pref_inicio": False,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 3,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 1,
    },
    {
        "id": "lideranca",
        "rotulo": "Liderança e Farma",
        "pessoa": "Nome",
        "horas_trabalho": 42,
        "abertura": False,
        "fechamento": False,
        "simultaneos": False,
        "domingo": False,
        "pref_inicio": False,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "so_dias_uteis": True,
        "funcoes": (
            {
                "id": "gerente",
                "rotulo": "Gerentes disponíveis",
                "pessoa": "Gerente",
                "horas_trabalho": 42,
                "padrao_qtd": 1,
            },
            {
                "id": "farmaceutico",
                "rotulo": "Farmacêuticos disponíveis",
                "pessoa": "Farmacêutico",
                "horas_trabalho": 40,
                "padrao_qtd": 1,
            },
            {
                "id": "lider",
                "rotulo": "Líderes de loja disponíveis",
                "pessoa": "Líder",
                "horas_trabalho": 42,
                "padrao_qtd": 1,
            },
            {
                "id": "subgerente",
                "rotulo": "Subgerentes disponíveis",
                "pessoa": "Subgerente",
                "horas_trabalho": 42,
                "padrao_qtd": 1,
            },
        ),
        "padrao_qtd": 4,
        "padrao_abertura": 0,
        "padrao_fechamento": 0,
        "padrao_simultaneos": 0,
    },
    {
        "id": "operador",
        "rotulo": "Operadores de loja",
        "pessoa": "Operador",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": True,
        "pref_inicio": True,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 3,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 1,
    },
    {
        "id": "faxineira",
        "rotulo": "Faxineiras",
        "pessoa": "Faxineira",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": False,
        "pref_inicio": False,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 3,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 1,
    },
    {
        "id": "repositor",
        "rotulo": "Repositores",
        "pessoa": "Repositor",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": False,
        "pref_inicio": False,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 3,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 1,
    },
)

# Fora das abas. O histórico ainda abre escala gravada com esses cargos.
CARGOS_HISTORICO = (
    {
        "id": "lider",
        "rotulo": "Líder de loja",
        "pessoa": "Líder",
        "horas_trabalho": 42,
        "abertura": True,
        "fechamento": True,
        "simultaneos": True,
        "domingo": False,
        "pref_inicio": False,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 3,
        "padrao_abertura": 1,
        "padrao_fechamento": 1,
        "padrao_simultaneos": 1,
    },
    {
        "id": "farmaceutico",
        "rotulo": "Farmacêuticos",
        "pessoa": "Farmacêutico",
        "horas_trabalho": 40,
        "abertura": False,
        "fechamento": False,
        "simultaneos": True,
        "domingo": False,
        "pref_inicio": True,
        "pico": False,
        "fim_de_semana": False,
        "turno_pessoa": True,
        "padrao_qtd": 2,
        "padrao_abertura": 0,
        "padrao_fechamento": 0,
        "padrao_simultaneos": 1,
    },
)

TABELA_SEG_SEX = {
    'A': ('05:50', '21:14'), 'B': ('05:50', '22:14'), 'C': ('05:50', '23:14'),
    'D': ('06:20', '21:44'), 'E': ('06:20', '22:44'), 'F': ('06:30', '20:34'),
    'G': ('06:50', '20:14'), 'H': ('06:50', '21:14'), 'I': ('06:50', '22:14'),
    'J': ('06:50', '23:14'), 'K': ('05:20', '21:44'), 'L': ('06:50', '20:40')
}

TABELA_SABADO = {
    'A': ('05:50', '22:14'), 'B': ('05:50', '23:14'), 'C': ('06:30', '19:34'),
    'D': ('06:50', '19:14'), 'E': ('06:50', '20:14'), 'F': ('06:50', '21:14'),
    'G': ('06:50', '22:14'), 'H': ('06:50', '23:14'), 'I': ('05:20', '19:44'),
    'J': ('06:50', '18:40')
}

TABELA_DOMINGO = {
    'A': None,
    'B': ('05:50', '22:14'), 'C': ('05:50', '23:14'), 'D': ('06:50', '19:14'),
    'E': ('06:50', '20:14'), 'F': ('06:50', '22:14'), 'G': ('06:50', '23:14'),
    'H': ('07:50', '14:14'), 'I': ('06:50', '21:14'), 'J': ('07:50', '16:14'),
    'K': ('07:50', '16:30'), 'L': ('07:50', '20:14'), 'M': ('07:50', '19:14'),
    'N': ('06:50', '16:14'), 'O': ('06:50', '14:14')
}

def decodificar_classificacao(classificacao):
    c_seg_sex, c_sab, c_dom = classificacao[0], classificacao[1], classificacao[2]
    return {
        'Segunda': TABELA_SEG_SEX[c_seg_sex], 'Terça': TABELA_SEG_SEX[c_seg_sex],
        'Quarta': TABELA_SEG_SEX[c_seg_sex], 'Quinta': TABELA_SEG_SEX[c_seg_sex],
        'Sexta': TABELA_SEG_SEX[c_seg_sex], 'Sábado': TABELA_SABADO[c_sab],
        'Domingo': TABELA_DOMINGO[c_dom]
    }


def padrao_da_regra(regra):
    return bool(regra.get("padrao", True))


def normalizar_regras(regras=None):
    saida = {item["id"]: padrao_da_regra(item) for item in REGRAS}
    if regras:
        for chave, valor in regras.items():
            if chave in saida:
                saida[chave] = bool(valor)
    saida["um_turno_por_dia"] = True
    saida["max_dois_domingos"] = True
    saida["max_folgas_7dias"] = True
    return saida


def cargo_por_id(cargo_id):
    for cargo in (*CARGOS, *CARGOS_HISTORICO):
        if cargo["id"] == cargo_id:
            return cargo
    raise KeyError(cargo_id)


def resumo_lideranca():
    return (
        "Gerente, líder de loja e subgerente têm 42 h de trabalho na semana, presença de 9h24. "
        "Farmacêutico tem 40 h, presença de 9h. "
        "Todos trabalham só de segunda a sexta. Sábado e domingo ficam em DSR."
    )


def jornada_do_cargo(cargo):
    return minutos_da_jornada(cargo["horas_trabalho"])


def resumo_horas(cargo):
    minutos = jornada_do_cargo(cargo)
    presenca = texto_presenca(minutos)
    trabalho = texto_presenca(minutos - INTERVALO_MIN)
    semana = texto_presenca(minutos * 5)
    return (
        f"{cargo['horas_trabalho']} h de trabalho na semana, sem contar o intervalo. "
        f"São 5 dias: cada turno longo é {trabalho} de trabalho mais 1 h de intervalo, "
        f"presença de {presenca}. Cinco turnos longos somam {semana} de presença. "
        f"O intervalo não existe no dia de folga. "
        f"Se a loja abre menos que {presenca}, o turno vai da abertura ao fechamento."
    )


def regras_permitidas(cargo):
    ids = set(REGRAS_GERAIS) | set(REGRAS_TRAVA)
    if cargo["pref_inicio"]:
        ids.add("pref_inicio")
    if cargo["pico"]:
        ids.update(("dia_pico", "pref_pico"))
    if cargo["fim_de_semana"]:
        ids.add("pref_fim_de_semana")
    return ids


def regras_extras(cargo):
    permitidas = regras_permitidas(cargo) - set(REGRAS_GERAIS)
    return [regra for regra in REGRAS if regra["id"] in permitidas]


def regras_aplicaveis(cargo, regras=None):
    saida = normalizar_regras(regras)
    permitidas = regras_permitidas(cargo)
    for chave in saida:
        if chave not in permitidas:
            saida[chave] = False
    return saida


def _minutos_jornada(jornada_min):
    if jornada_min is None:
        return JORNADA_MIN
    return int(jornada_min)


def _span_turnos(horario_abertura, horario_fechamento, jornada_min=None):
    abertura = datetime.strptime(horario_abertura, FORMATO_HORA)
    fechamento = datetime.strptime(horario_fechamento, FORMATO_HORA)
    jornada = _minutos_jornada(jornada_min)
    minutos = int((fechamento - abertura).total_seconds() // 60)
    span = minutos - jornada
    return abertura, fechamento, jornada, max(span, 0)


def _deslocamentos_turnos(span):
    # O primeiro começa na abertura. Os seguintes, de hora em hora.
    # Para no primeiro horário em que o turno alcança o fechamento.
    if span <= 0:
        return [0]
    resto = span % PASSO_TURNO
    ultimo = span if resto == 0 else span + (PASSO_TURNO - resto)
    return list(range(0, ultimo + 1, PASSO_TURNO))


def quantidade_turnos(horario_abertura, horario_fechamento, jornada_min=None):
    _, _, _, span = _span_turnos(horario_abertura, horario_fechamento, jornada_min)
    return len(_deslocamentos_turnos(span))


def calcular_horarios_turnos(horario_abertura, horario_fechamento, jornada_min=None):
    abertura, fechamento, jornada, span = _span_turnos(
        horario_abertura, horario_fechamento, jornada_min
    )

    def faixa(inicio, fim):
        return f"{inicio.strftime(FORMATO_HORA)} às {fim.strftime(FORMATO_HORA)}"

    turnos = {}
    for indice, deslocamento in enumerate(_deslocamentos_turnos(span), start=1):
        inicio = abertura + timedelta(minutes=deslocamento)
        fim = min(inicio + timedelta(minutes=jornada), fechamento)
        turnos[f"T{indice}"] = faixa(inicio, fim)
    return turnos


def expediente_tem_um_turno(horario_abertura, horario_fechamento, jornada_min=None):
    return quantidade_turnos(horario_abertura, horario_fechamento, jornada_min) == 1


def turnos_do_horario(horario, regras=None, jornada_min=None):
    if horario is None:
        ativas = normalizar_regras(regras)
        if ativas["loja_fechada"]:
            return []
        return ["T1"]
    return list(calcular_horarios_turnos(horario[0], horario[1], jornada_min))


def texto_expediente(horario):
    if horario is None:
        return "fechada"
    return f"{horario[0]} às {horario[1]}"


def legenda_letras(classificacao):
    letra_semana, letra_sabado, letra_domingo = classificacao[0], classificacao[1], classificacao[2]
    return (
        f"- **{letra_semana}** — segunda a sexta, {texto_expediente(TABELA_SEG_SEX[letra_semana])}\n"
        f"- **{letra_sabado}** — sábado, {texto_expediente(TABELA_SABADO[letra_sabado])}\n"
        f"- **{letra_domingo}** — domingo, {texto_expediente(TABELA_DOMINGO[letra_domingo])}"
    )


def legenda_turnos(classificacao, jornada_min=None):
    horarios = decodificar_classificacao(classificacao)
    blocos = (
        ("Segunda a sexta", horarios["Segunda"]),
        ("Sábado", horarios["Sábado"]),
        ("Domingo", horarios["Domingo"]),
    )
    partes = []
    for nome, faixa in blocos:
        if faixa is None:
            partes.append(f"**{nome}:** fechada")
            continue
        turnos = calcular_horarios_turnos(faixa[0], faixa[1], jornada_min)
        linhas = [f"**{nome}** ({texto_expediente(faixa)}) — {len(turnos)} turno(s)"]
        codigos = list(turnos)
        for codigo, horario_turno in turnos.items():
            if codigo == codigos[0]:
                papel = "abertura"
            elif codigo == codigos[-1] and len(codigos) > 1:
                papel = "fechamento"
            else:
                papel = "início"
            linhas.append(f"- {codigo} {papel}: {horario_turno}")
        if len(set(turnos.values())) == 1:
            linhas.append("- O expediente cabe num turno só.")
        partes.append("\n".join(linhas))
    return "\n\n".join(partes)


def _minutos(hhmm):
    hora, minuto = hhmm.split(":")
    return int(hora) * 60 + int(minuto)


def turnos_que_cobrem_o_meio(horario_abertura, horario_fechamento, jornada_min=None):
    intervalos = intervalos_turnos(horario_abertura, horario_fechamento, jornada_min)
    meio = (_minutos(horario_abertura) + _minutos(horario_fechamento)) / 2
    return [
        turno
        for turno, (inicio, fim) in intervalos.items()
        if inicio <= meio < fim
    ]


def intervalos_turnos(horario_abertura, horario_fechamento, jornada_min=None):
    faixas = calcular_horarios_turnos(horario_abertura, horario_fechamento, jornada_min)
    intervalos = {}
    for turno, texto in faixas.items():
        inicio, fim = texto.split(" às ")
        intervalos[turno] = (_minutos(inicio), _minutos(fim))
    return intervalos


def pares_sem_descanso(horarios_loja, jornada_min=None):
    pares = []
    for indice, nome in enumerate(DIAS_SEMANA):
        seguinte = DIAS_SEMANA[(indice + 1) % 7]
        atual = horarios_loja[nome]
        proximo = horarios_loja[seguinte]
        if atual is None or proximo is None:
            continue
        turnos_atual = intervalos_turnos(atual[0], atual[1], jornada_min)
        turnos_proximo = intervalos_turnos(proximo[0], proximo[1], jornada_min)
        for turno, (_, fim) in turnos_atual.items():
            for turno_seguinte, (inicio, _) in turnos_proximo.items():
                if (24 * 60 - fim) + inicio < DESCANSO_MINIMO:
                    pares.append((nome, turno, seguinte, turno_seguinte))
    return pares


def validar_parametros(
    horarios_loja,
    min_simultaneos,
    min_simultaneos_domingo,
    dia_pico,
    min_fechamento,
    min_fechamento_domingo,
    qtd_domingo=None,
    exigir_pico=True,
):
    domingo_aberto = horarios_loja['Domingo'] is not None
    if domingo_aberto:
        if min_simultaneos_domingo is None or min_fechamento_domingo is None:
            raise ValueError("Informe a abertura e o fechamento do domingo.")
        if min_simultaneos_domingo > min_simultaneos:
            raise ValueError(
                "A abertura de domingo não pode ser maior que a abertura de segunda a sábado."
            )
        if min_fechamento_domingo > min_fechamento:
            raise ValueError(
                "O fechamento de domingo não pode ser maior que o fechamento de segunda a sábado."
            )
        if qtd_domingo is not None and (
            qtd_domingo < min_simultaneos_domingo or qtd_domingo < min_fechamento_domingo
        ):
            raise ValueError(
                "Os disponíveis no domingo não cobrem a abertura ou o fechamento desse dia."
            )
    if exigir_pico:
        if dia_pico not in horarios_loja or horarios_loja[dia_pico] is None:
            raise ValueError("O dia de pico cai num dia em que a filial está fechada.")
    return domingo_aberto


def alvo_do_meio(nome, eh_feriado, domingo_aberto, simultaneos, simultaneos_domingo):
    if simultaneos_domingo is None:
        simultaneos_domingo = simultaneos
    if (eh_feriado or nome == "Domingo") and domingo_aberto:
        return simultaneos_domingo
    return simultaneos


def termo_meio(model, x, balconistas, dia, turnos_disponiveis, horario, alvo, nome, jornada_min=None):
    if horario is None or not alvo:
        return None
    cobrem = [
        turno
        for turno in turnos_que_cobrem_o_meio(horario[0], horario[1], jornada_min)
        if turno in turnos_disponiveis
    ]
    if not cobrem:
        return None
    presentes = [x[(balconista, dia, turno)] for balconista in balconistas for turno in cobrem]
    teto = model.NewIntVar(0, alvo, f"meio_{nome}")
    model.Add(teto <= sum(presentes))
    return teto


def pisos_do_dia(
    nome,
    eh_feriado,
    domingo_aberto,
    abertura,
    fechamento,
    abertura_domingo,
    fechamento_domingo,
):
    if (eh_feriado or nome == "Domingo") and domingo_aberto:
        return abertura_domingo, fechamento_domingo
    return abertura, fechamento


def gerar_escala_filial(
    id_loja,
    classificacao,
    qtd_balconistas,
    min_simultaneos,
    min_simultaneos_domingo,
    dia_pico,
    turno_pico,
    min_fechamento=None,
    min_fechamento_domingo=None,
    simultaneos=0,
    simultaneos_domingo=None,
):
    horarios_loja = decodificar_classificacao(classificacao)
    dias_semana = DIAS_SEMANA
    turnos_por_dia = {
        dia: turnos_do_horario(horarios_loja[dia])
        for dia in dias_semana
    }
    balconistas = [f'Balconista_{i}' for i in range(1, qtd_balconistas + 1)]
    if min_fechamento is None:
        min_fechamento = min_simultaneos
    if min_fechamento_domingo is None:
        min_fechamento_domingo = min_simultaneos_domingo
    domingo_aberto = validar_parametros(
        horarios_loja,
        min_simultaneos,
        min_simultaneos_domingo,
        dia_pico,
        min_fechamento,
        min_fechamento_domingo,
    )

    model = cp_model.CpModel()

    x = {}
    for b in balconistas:
        for d in dias_semana:
            for t in turnos_por_dia[d]:
                x[(b, d, t)] = model.NewBoolVar(f'x_{b}_{d}_{t}')

    def trabalhos(balconista, dia):
        return [x[(balconista, dia, turno)] for turno in turnos_por_dia[dia]]

    for b in balconistas:
        model.Add(sum(var for d in dias_semana for var in trabalhos(b, d)) == 5)
        for d in dias_semana:
            do_dia = trabalhos(b, d)
            if do_dia:
                model.Add(sum(do_dia) <= 1)

    for d in dias_semana:
        turnos = turnos_por_dia[d]
        if not turnos:
            continue
        abertura, fechamento = pisos_do_dia(
            d, False, domingo_aberto, min_simultaneos, min_fechamento,
            min_simultaneos_domingo, min_fechamento_domingo,
        )
        model.Add(sum(x[(b, d, turnos[0])] for b in balconistas) >= abertura)
        if len(turnos) > 1:
            model.Add(sum(x[(b, d, turnos[-1])] for b in balconistas) >= fechamento)

    def pessoas_no_dia(dia):
        return sum(var for b in balconistas for var in trabalhos(b, dia))

    minimo_pico = min_simultaneos_domingo if dia_pico == 'Domingo' else min_simultaneos
    no_pico = pessoas_no_dia(dia_pico)
    # Piso do dia de pico: o dobro do mínimo simultâneo. Folga continua permitida.
    model.Add(no_pico >= 2 * minimo_pico)

    empates = []
    for d in dias_semana:
        if d == dia_pico or horarios_loja[d] is None:
            continue
        presentes = pessoas_no_dia(d)
        model.Add(no_pico >= presentes)
        empate = model.NewBoolVar(f'empate_{d}')
        model.Add(presentes == no_pico).OnlyEnforceIf(empate)
        model.Add(presentes <= no_pico - 1).OnlyEnforceIf(empate.Not())
        empates.append(empate)

    if turno_pico in turnos_por_dia[dia_pico]:
        no_turno_pico = sum(x[(b, dia_pico, turno_pico)] for b in balconistas)
    else:
        no_turno_pico = 0
    meios = []
    for dia in dias_semana:
        termo = termo_meio(
            model, x, balconistas, dia, turnos_por_dia[dia], horarios_loja[dia],
            alvo_do_meio(dia, False, domingo_aberto, simultaneos, simultaneos_domingo),
            dia,
        )
        if termo is not None:
            meios.append(termo)
    # Menor dia de pico que ainda seja o mais cheio, com folga permitida.
    # O turno de pico só desempata, sem puxar todo mundo para esse dia.
    # O meio do dia sobe até o simultâneo pedido, sem passar dele.
    model.Minimize(
        no_pico * PESO_PICO
        + sum(empates) * PESO_EMPATE
        - no_turno_pico * PESO_TURNO_PICO
        - sum(meios) * PESO_SIMULTANEO
    )

    solver = cp_model.CpSolver()
    status = solver.Solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        escala = []
        for b in balconistas:
            linha = {'Loja': id_loja, 'Classificação': classificacao, 'Balconista': b}
            for d in dias_semana:
                horario_dia = horarios_loja[d]
                mapa_horas = calcular_horarios_turnos(horario_dia[0], horario_dia[1]) if horario_dia else {}
                trabalhou = False
                for t in turnos_por_dia[d]:
                    if solver.Value(x[(b, d, t)]) == 1:
                        linha[d] = mapa_horas.get(t, t)
                        trabalhou = True
                if not trabalhou:
                    linha[d] = DSR
            escala.append(linha)
        return pd.DataFrame(escala)

    detalhe_domingo = (
        f" e {min_simultaneos_domingo} no domingo"
        if domingo_aberto
        else ""
    )
    raise ValueError(
        f"Inviável matematicamente. Com {qtd_balconistas} balconistas, "
        f"mínimo de {min_simultaneos} de segunda a sábado{detalhe_domingo}, "
        f"e o dia de pico ({dia_pico}) precisando de pelo menos {2 * minimo_pico} pessoas, "
        "as regras de folga e cobertura não fecham."
    )


def quinto_dia_util(ano, mes):
    feriados = {dia for dia, _nome in feriados_no_mes(ano, mes)}
    uteis = 0
    ultimo = calendar.monthrange(ano, mes)[1]
    for dia in range(1, ultimo + 1):
        data = date(ano, mes, dia)
        if data.weekday() >= 5 or data in feriados:
            continue
        uteis += 1
        if uteis == 5:
            return data
    return None


def _semanas_do_mes(ano, mes):
    primeiro = date(ano, mes, 1)
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    ultimo = date(ano, mes, ultimo_dia)
    segunda = primeiro - timedelta(days=primeiro.weekday())
    semanas = []
    cursor = segunda
    while cursor <= ultimo:
        semanas.append([cursor + timedelta(days=i) for i in range(7)])
        cursor += timedelta(days=7)
    return semanas


def _semanas_de_sabado(ano, mes):
    # A 5x2 conta de sábado a sexta. A semana de segunda a domingo segue em _semanas_do_mes.
    primeiro = date(ano, mes, 1)
    ultimo = date(ano, mes, calendar.monthrange(ano, mes)[1])
    inicio = primeiro - timedelta(days=(primeiro.weekday() - 5) % 7)
    semanas = []
    cursor = inicio
    while cursor <= ultimo:
        semanas.append([cursor + timedelta(days=i) for i in range(7)])
        cursor += timedelta(days=7)
    return semanas


def _loja_aberta_no_dia(horarios_loja, dia):
    return horarios_loja[DIAS_SEMANA[dia.weekday()]] is not None


def _trabalhos_da_semana(horarios_loja, semana):
    # Loja fechada já é folga. Com dois dias fechados ou menos, o alvo continua 5.
    abertos = sum(1 for dia in semana if _loja_aberta_no_dia(horarios_loja, dia))
    return min(5, abertos)


def semana_fraca(ano, mes):
    # A 3ª semana de vendas: a terceira segunda-feira que cai dentro do mês, até o domingo.
    candidatas = [
        semana
        for semana in _semanas_do_mes(ano, mes)
        if semana[0].year == ano and semana[0].month == mes
    ]
    if not candidatas:
        return None
    if len(candidatas) >= 3:
        return candidatas[2]
    return candidatas[-1]


def _codigo_dia(solver, x, balconista, dia, turnos):
    for turno in turnos:
        if solver.Value(x[(balconista, dia, turno)]) == 1:
            return turno
    return DSR


def opcoes_turno_pessoa(classificacao, jornada_min=None):
    # O horário mostrado é o de segunda a sexta. Sábado e domingo usam o mesmo código quando ele existe.
    horarios = decodificar_classificacao(classificacao)
    faixas = {}
    for nome in ("Segunda", "Sábado", "Domingo"):
        faixa = horarios[nome]
        if faixa is None:
            continue
        for codigo, texto in calcular_horarios_turnos(faixa[0], faixa[1], jornada_min).items():
            if nome == "Segunda" or codigo not in faixas:
                faixas[codigo] = texto
    opcoes = [
        (TURNO_VARIAVEL, TURNO_VARIAVEL),
        (TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_ABERTURA),
        (TURNO_VARIAVEL_FECHAMENTO, TURNO_VARIAVEL_FECHAMENTO),
    ]
    for codigo in sorted(faixas, key=lambda item: int(item[1:])):
        opcoes.append((codigo, f"{codigo} · {faixas[codigo]}"))
    return opcoes


def opcoes_turno_funcoes(classificacao, funcoes):
    # A sigla é a mesma. O horário de cada função fica na legenda, porque a presença muda.
    codigos = []
    vistos = set()
    for funcao in funcoes:
        jornada = minutos_da_jornada(funcao["horas_trabalho"])
        for codigo, _rotulo in opcoes_turno_pessoa(classificacao, jornada):
            if codigo in (TURNO_VARIAVEL, TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
                continue
            if codigo in vistos:
                continue
            vistos.add(codigo)
            codigos.append(codigo)
    codigos.sort(key=lambda item: int(item[1:]))
    return [
        (TURNO_VARIAVEL, TURNO_VARIAVEL),
        (TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_ABERTURA),
        (TURNO_VARIAVEL_FECHAMENTO, TURNO_VARIAVEL_FECHAMENTO),
        *[(codigo, codigo) for codigo in codigos],
    ]


def _texto_opcao(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    return str(valor).strip()


def codigo_turno_pessoa(valor, validos=None):
    texto = _texto_opcao(valor)
    chave = texto.casefold()
    if not chave or chave in ("variável", "variavel"):
        return TURNO_VARIAVEL
    if chave in ("variável abertura", "variavel abertura"):
        return TURNO_VARIAVEL_ABERTURA
    if chave in ("variável fechamento", "variavel fechamento"):
        return TURNO_VARIAVEL_FECHAMENTO
    codigo = texto.split("·", 1)[0].strip().upper()
    if len(codigo) >= 2 and codigo[0] == "T" and codigo[1:].isdigit():
        if validos is not None and codigo not in validos:
            return TURNO_VARIAVEL
        return codigo
    return TURNO_VARIAVEL


def turnos_da_faixa(turnos, codigo):
    # A faixa é a do dia. No expediente de um turno só, abertura e fechamento cabem nele.
    if codigo == TURNO_VARIAVEL_ABERTURA:
        return list(turnos[:3])
    if codigo == TURNO_VARIAVEL_FECHAMENTO:
        return list(turnos[-2:])
    return list(turnos)


def turno_existe_no_domingo(codigo, turnos):
    # Turno marcado que o domingo não tem: a regra da mulher não entra.
    if not turnos:
        return False
    codigo = codigo_turno_pessoa(codigo)
    if codigo == TURNO_VARIAVEL:
        return True
    if codigo in (TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
        return bool(turnos_da_faixa(turnos, codigo))
    return codigo in turnos


def codigo_genero(valor):
    chave = _texto_opcao(valor).casefold()
    if chave in ("f", "feminino", "mulher"):
        return GENERO_FEMININO
    return GENERO_MASCULINO


def rotulo_genero(valor):
    if codigo_genero(valor) == GENERO_FEMININO:
        return ROTULO_FEMININO
    return ROTULO_MASCULINO


def detalhe_do_dia(classificacao, data, regras=None, jornada_min=None):
    horarios = decodificar_classificacao(classificacao)
    nome = DIAS_SEMANA[data.weekday()]
    horario = horarios[nome]
    turnos = turnos_do_horario(horario, regras, jornada_min)
    faixas = calcular_horarios_turnos(horario[0], horario[1], jornada_min) if horario else {}
    # Loja fechada: o solver grava DSR. A edição aceita T1 a T9, DSR, FER e FB.
    if horario is None:
        opcoes = TURNOS_LOJA_FECHADA + [DSR, FERIAS, FOLGA_BANCO]
    else:
        opcoes = turnos + [DSR, FERIAS, FOLGA_BANCO]
    return {
        "nome": nome,
        "horario": horario,
        "turnos": turnos,
        "faixas": faixas,
        "opcoes": opcoes,
    }


def mes_anterior(ano, mes):
    if int(mes) == 1:
        return int(ano) - 1, 12
    return int(ano), int(mes) - 1


def _nome_chave(nome):
    return " ".join(str(nome).strip().casefold().split())


def _eh_lacuna(nome):
    return _nome_chave(nome).startswith("lacuna")


def _marcada_folga(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return False
    texto = str(valor).strip().upper()
    return texto in {DSR, FERIAS, FOLGA_BANCO, "F", "FOLGA"} or texto.startswith("FOLGA")


def _celula_folga(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return True
    texto = str(valor).strip()
    if not texto:
        return True
    return _marcada_folga(texto)


def _celula_trabalho(valor):
    if valor is None:
        return False
    texto = str(valor).strip()
    return bool(texto) and not _celula_folga(texto)


def continuidade_por_nome(grade, ano, mes, nomes):
    # Cada linha salva casa com um nome atual e não serve duas vezes.
    if grade is None or not len(grade) or not nomes:
        return {}
    disponiveis = []
    for _, serie in grade.iterrows():
        dias = {}
        for coluna in grade.columns:
            if coluna == "Balconista":
                continue
            dias[date(int(ano), int(mes), int(coluna))] = str(serie[coluna]).strip()
        disponiveis.append((_nome_chave(serie["Balconista"]), dias))
    casados = {}
    for nome in nomes:
        chave = _nome_chave(nome)
        for indice, (anterior, dias) in enumerate(disponiveis):
            if anterior != chave:
                continue
            casados[nome] = dias
            disponiveis.pop(indice)
            break
    return casados


def continuidade_por_id(por_nome, nomes):
    saida = {}
    for indice, nome in enumerate(nomes, 1):
        dias = por_nome.get(nome)
        if dias:
            saida[f"Balconista_{indice}"] = dias
    return saida


def _sabado_e_domingo(hoje, amanha):
    return hoje.weekday() == 5 and amanha.weekday() == 6


def domingos_entre(inicio, fim):
    if inicio > fim:
        return []
    cursor = inicio + timedelta(days=(6 - inicio.weekday()) % 7)
    dias = []
    while cursor <= fim:
        dias.append(cursor)
        cursor += timedelta(days=7)
    return dias


def _fds_no_passado(passado, sabado, domingo, domingo_aberto):
    if passado is None:
        return None
    if not domingo_aberto:
        valor = passado.get(sabado)
        if valor is None:
            return None
        return _celula_folga(valor)
    sabado_valor = passado.get(sabado)
    domingo_valor = passado.get(domingo)
    if sabado_valor is None or domingo_valor is None:
        return None
    return _celula_folga(sabado_valor) and _celula_folga(domingo_valor)


def lacunas_necessarias(
    datas,
    turnos_por_data,
    horarios_loja,
    feriados_mes,
    domingo_aberto,
    min_simultaneos,
    min_fechamento,
    min_simultaneos_domingo,
    min_fechamento_domingo,
    simultaneos,
    simultaneos_domingo,
    regras,
    minimo_pico,
    qtd,
):
    # Vale para qualquer cargo: a conta usa os pisos que a chamada trouxe.
    demanda = 0
    for dia in datas:
        turnos = turnos_por_data[dia]
        if not turnos or horarios_loja[DIAS_SEMANA[dia.weekday()]] is None:
            continue
        nome = DIAS_SEMANA[dia.weekday()]
        feriado = bool(regras["feriado"] and dia in feriados_mes)
        abertura, fechamento = pisos_do_dia(
            nome,
            feriado,
            domingo_aberto,
            min_simultaneos,
            min_fechamento,
            min_simultaneos_domingo,
            min_fechamento_domingo,
        )
        precisa = abertura if len(turnos) == 1 else abertura + fechamento
        alvo = alvo_do_meio(
            nome, feriado, domingo_aberto, simultaneos, simultaneos_domingo
        )
        demanda = max(demanda, precisa, int(alvo or 0))
    if regras["dia_pico"]:
        demanda = max(demanda, 2 * minimo_pico)
    precisa_gente = (demanda * 7 + 4) // 5 + 3
    return max(0, precisa_gente - int(qtd))


def gerar_escala_mensal(
    id_loja,
    classificacao,
    qtd_balconistas,
    min_simultaneos,
    min_simultaneos_domingo,
    dia_pico,
    turno_pico,
    ano,
    mes,
    travar="semanal",
    regras=None,
    min_fechamento=None,
    min_fechamento_domingo=None,
    simultaneos=0,
    simultaneos_domingo=None,
    jornada_min=None,
    qtd_domingo=None,
    rotulo_equipe="balconistas",
    continuidade=None,
    lacunas_extra=0,
    turnos_pessoas=None,
    generos=None,
    so_dias_uteis=False,
):
    if travar not in ("semanal", "mensal"):
        raise ValueError("O travamento da escala é semanal ou mensal.")
    regras = normalizar_regras(regras)
    jornada_min = _minutos_jornada(jornada_min)
    if min_fechamento is None:
        min_fechamento = min_simultaneos
    if min_fechamento_domingo is None:
        min_fechamento_domingo = min_simultaneos_domingo
    horarios_loja = decodificar_classificacao(classificacao)
    balconistas = [f'Balconista_{i}' for i in range(1, qtd_balconistas + 1)]
    domingo_aberto = validar_parametros(
        horarios_loja,
        min_simultaneos,
        min_simultaneos_domingo,
        dia_pico,
        min_fechamento,
        min_fechamento_domingo,
        qtd_domingo,
        bool(regras["dia_pico"] or regras["pref_pico"]),
    )
    datas = [
        date(ano, mes, dia)
        for dia in range(1, calendar.monthrange(ano, mes)[1] + 1)
    ]
    no_mes = set(datas)
    semanas = _semanas_do_mes(ano, mes)
    indice_pico = DIAS_SEMANA.index(dia_pico) if dia_pico in DIAS_SEMANA else -1
    minimo_pico = min_simultaneos_domingo if dia_pico == 'Domingo' else min_simultaneos
    feriados_mes = {dia for dia, _nome in feriados_no_mes(ano, mes)}
    feriados_abertos = [
        dia
        for dia in datas
        if dia in feriados_mes and horarios_loja[DIAS_SEMANA[dia.weekday()]] is not None
    ]
    dias_fracos = []
    semana_da_folga = semana_fraca(ano, mes)
    if semana_da_folga is not None:
        dias_fracos = [dia for dia in semana_da_folga if dia in no_mes]
    folga_extra = (
        regras["feriado"]
        and regras["escala_5x2"]
        and len(dias_fracos) == 7
        and bool(feriados_abertos)
    )
    turnos_por_data = {
        dia: turnos_do_horario(horarios_loja[DIAS_SEMANA[dia.weekday()]], regras, jornada_min)
        for dia in datas
    }
    if int(lacunas_extra) == 0:
        falta = lacunas_necessarias(
            datas,
            turnos_por_data,
            horarios_loja,
            feriados_mes,
            domingo_aberto,
            min_simultaneos,
            min_fechamento,
            min_simultaneos_domingo,
            min_fechamento_domingo,
            simultaneos,
            simultaneos_domingo,
            regras,
            minimo_pico,
            qtd_balconistas,
        )
        if falta > 0:
            return gerar_escala_mensal(
                id_loja,
                classificacao,
                qtd_balconistas,
                min_simultaneos,
                min_simultaneos_domingo,
                dia_pico,
                turno_pico,
                ano,
                mes,
                travar,
                regras,
                min_fechamento,
                min_fechamento_domingo,
                simultaneos,
                simultaneos_domingo,
                jornada_min,
                qtd_domingo,
                rotulo_equipe,
                continuidade,
                min(TETO_LACUNAS, falta),
                turnos_pessoas,
                generos,
                so_dias_uteis,
            )

    # Lacuna é gente que falta. Entra só quando a equipe real não fecha.
    # Ociosa não trabalha. Ativa segue as mesmas regras duras da equipe.
    lacunas = [f"Lacuna_{i}" for i in range(1, int(lacunas_extra) + 1)]
    equipe = [*balconistas, *lacunas]

    model = cp_model.CpModel()
    x = {}
    for balconista in equipe:
        for dia in datas:
            for turno in turnos_por_data[dia]:
                x[(balconista, dia, turno)] = model.NewBoolVar(
                    f"x_{balconista}_{dia.isoformat()}_{turno}"
                )

    def vars_pessoa_dia(balconista, dia):
        return [x[(balconista, dia, turno)] for turno in turnos_por_data[dia]]

    lacuna_ativa = {
        lacuna: model.NewBoolVar(f"lacuna_ativa_{lacuna}")
        for lacuna in lacunas
    }
    for lacuna, ativa in lacuna_ativa.items():
        trabalhos = [
            x[(lacuna, dia, turno)]
            for dia in datas
            for turno in turnos_por_data[dia]
        ]
        if trabalhos:
            model.Add(sum(trabalhos) == 0).OnlyEnforceIf(ativa.Not())
        else:
            model.Add(ativa == 0)

    for balconista in equipe:
        for dia in datas:
            do_dia = vars_pessoa_dia(balconista, dia)
            if do_dia:
                model.Add(sum(do_dia) <= 1)

    # Segunda a sexta é trabalho. Sábado e domingo é folga, mesmo com a loja aberta.
    if so_dias_uteis:
        for dia in datas:
            alvo = 1 if dia.weekday() < 5 else 0
            for pessoa in equipe:
                variaveis = vars_pessoa_dia(pessoa, dia)
                if not variaveis:
                    continue
                if pessoa in lacuna_ativa:
                    model.Add(sum(variaveis) == alvo).OnlyEnforceIf(lacuna_ativa[pessoa])
                else:
                    model.Add(sum(variaveis) == alvo)

    def exigir_trabalhos(pessoa, soma, alvo):
        # Exatamente o alvo na semana de sábado a sexta. Loja fechada não tem variável e já é folga.
        if pessoa in lacuna_ativa:
            model.Add(soma == alvo).OnlyEnforceIf(lacuna_ativa[pessoa])
        else:
            model.Add(soma == alvo)

    def limitar_trabalhos(pessoa, soma, inferior, superior):
        # Semana que termina no mês seguinte: os dias que faltam ainda podem completar os 5.
        if pessoa in lacuna_ativa:
            model.Add(soma >= inferior).OnlyEnforceIf(lacuna_ativa[pessoa])
            model.Add(soma <= superior).OnlyEnforceIf(lacuna_ativa[pessoa])
        else:
            model.Add(soma >= inferior)
            model.Add(soma <= superior)

    def pisos(dia):
        nome = DIAS_SEMANA[dia.weekday()]
        return pisos_do_dia(
            nome,
            bool(regras["feriado"] and dia in feriados_mes),
            domingo_aberto,
            min_simultaneos,
            min_fechamento,
            min_simultaneos_domingo,
            min_fechamento_domingo,
        )

    for dia in datas:
        turnos = turnos_por_data[dia]
        if not turnos or horarios_loja[DIAS_SEMANA[dia.weekday()]] is None:
            continue
        abertura, fechamento = pisos(dia)
        model.Add(sum(x[(b, dia, turnos[0])] for b in equipe) >= abertura)
        if len(turnos) > 1:
            model.Add(sum(x[(b, dia, turnos[-1])] for b in equipe) >= fechamento)
        nome = DIAS_SEMANA[dia.weekday()]
        horario = horarios_loja[nome]
        alvo = alvo_do_meio(
            nome,
            bool(regras["feriado"] and dia in feriados_mes),
            domingo_aberto,
            simultaneos,
            simultaneos_domingo,
        )
        if not horario or not alvo:
            continue
        cobrem = [
            turno
            for turno in turnos_que_cobrem_o_meio(horario[0], horario[1], jornada_min)
            if turno in turnos
        ]
        if cobrem:
            # O número pedido no meio entra na cobertura. Se a equipe não chega, a lacuna completa.
            model.Add(sum(x[(b, dia, turno)] for b in equipe for turno in cobrem) >= int(alvo))

    primeiro = datas[0]
    antes = {}
    if continuidade:
        for pessoa, dias in continuidade.items():
            recorte = {
                dia: valor
                for dia, valor in dias.items()
                if isinstance(dia, date) and dia < primeiro
            }
            if recorte:
                antes[pessoa] = recorte

    if regras["escala_5x2"]:
        for semana in _semanas_de_sabado(ano, mes):
            dias_semana = [dia for dia in semana if dia in no_mes]
            dias_antes = [dia for dia in semana if dia < primeiro]
            dias_depois = [dia for dia in semana if dia > datas[-1]]
            alvo = _trabalhos_da_semana(horarios_loja, semana)
            if not dias_antes and not dias_depois:
                for pessoa in equipe:
                    variaveis = [var for dia in dias_semana for var in vars_pessoa_dia(pessoa, dia)]
                    exigir_trabalhos(pessoa, sum(variaveis), alvo)
                continue
            if dias_antes and not dias_depois:
                for balconista in balconistas:
                    passado = antes.get(balconista)
                    if not passado or any(dia not in passado for dia in dias_antes):
                        continue
                    trabalhos_antes = sum(
                        1 for dia in dias_antes if _celula_trabalho(passado[dia])
                    )
                    variaveis = [var for dia in dias_semana for var in vars_pessoa_dia(balconista, dia)]
                    restante = alvo - trabalhos_antes
                    if restante < 0:
                        model.Add(sum(variaveis) == 0)
                    else:
                        model.Add(sum(variaveis) == restante)
                continue
            if dias_depois and not dias_antes:
                abertos_depois = sum(
                    1 for dia in dias_depois if _loja_aberta_no_dia(horarios_loja, dia)
                )
                inferior = max(0, alvo - abertos_depois)
                for pessoa in equipe:
                    variaveis = [var for dia in dias_semana for var in vars_pessoa_dia(pessoa, dia)]
                    limitar_trabalhos(pessoa, sum(variaveis), inferior, alvo)

    def pessoas_no_dia(dia, grupo=None):
        grupo = equipe if grupo is None else grupo
        variaveis = [var for b in grupo for var in vars_pessoa_dia(b, dia)]
        if not variaveis:
            return 0
        return sum(variaveis)

    if qtd_domingo is not None:
        for dia in datas:
            nome = DIAS_SEMANA[dia.weekday()]
            if nome != "Domingo" or horarios_loja[nome] is None:
                continue
            # O teto é dos disponíveis da equipe. Lacuna é gente que falta, fora dessa conta.
            model.Add(pessoas_no_dia(dia, balconistas) <= int(qtd_domingo))

    # Homem: dois domingos trabalhados obrigam folga no seguinte.
    # Mulher: não trabalha dois domingos seguidos e não é obrigada a trabalhar.
    # Se o turno dela não existe no domingo, essa regra não entra.
    # Lacuna segue o homem, porque não está na tabela. A virada do mês entra.
    if horarios_loja["Domingo"] is not None:
        domingos = domingos_entre(primeiro - timedelta(days=14), datas[-1])
        turnos_domingo = turnos_do_horario(horarios_loja["Domingo"], regras, jornada_min)

        def limitar_dois_domingos(pessoa, passado):
            for indice in range(len(domingos) - 2):
                janela = domingos[indice:indice + 3]
                if all(dia < primeiro for dia in janela):
                    continue
                termos_domingo = []
                constante = 0
                incompleto = False
                for dia in janela:
                    if dia < primeiro:
                        if not passado or dia not in passado:
                            incompleto = True
                            break
                        if _celula_trabalho(passado[dia]):
                            constante += 1
                        continue
                    termos_domingo.extend(vars_pessoa_dia(pessoa, dia))
                if incompleto or not termos_domingo or constante > 2:
                    continue
                model.Add(sum(termos_domingo) <= 2 - constante)

        def proibir_dois_domingos_mulher(pessoa, passado):
            for indice in range(len(domingos) - 1):
                anterior, seguinte = domingos[indice], domingos[indice + 1]
                if seguinte < primeiro:
                    continue
                if anterior < primeiro:
                    if not passado or anterior not in passado or not _celula_trabalho(passado[anterior]):
                        continue
                    termos = vars_pessoa_dia(pessoa, seguinte)
                    if termos:
                        model.Add(sum(termos) == 0)
                    continue
                termos_anterior = vars_pessoa_dia(pessoa, anterior)
                termos_seguinte = vars_pessoa_dia(pessoa, seguinte)
                if not termos_anterior or not termos_seguinte:
                    continue
                model.Add(sum(termos_anterior) + sum(termos_seguinte) <= 1)

        for indice, pessoa in enumerate(equipe):
            passado = antes.get(pessoa)
            bruto = None
            if generos is not None and indice < qtd_balconistas and indice < len(generos):
                bruto = generos[indice]
            codigo = TURNO_VARIAVEL
            if turnos_pessoas is not None and indice < qtd_balconistas and indice < len(turnos_pessoas):
                codigo = codigo_turno_pessoa(turnos_pessoas[indice])
            mulher = indice < qtd_balconistas and codigo_genero(bruto) == GENERO_FEMININO
            if mulher and turno_existe_no_domingo(codigo, turnos_domingo):
                proibir_dois_domingos_mulher(pessoa, passado)
            elif not mulher:
                limitar_dois_domingos(pessoa, passado)

    picos = []
    empates = []
    turnos_pico = []
    for semana in semanas:
        dias_semana = [dia for dia in semana if dia in no_mes]
        dia_do_pico = next((dia for dia in dias_semana if dia.weekday() == indice_pico), None)
        if dia_do_pico is None or dia_do_pico in feriados_mes:
            continue
        if not regras["dia_pico"] and not regras["pref_pico"]:
            continue
        no_pico = pessoas_no_dia(dia_do_pico)
        if regras["dia_pico"]:
            model.Add(no_pico >= 2 * minimo_pico)
        if regras["pref_pico"]:
            picos.append(no_pico)
            if turno_pico in turnos_por_data[dia_do_pico]:
                turnos_pico.append(sum(x[(b, dia_do_pico, turno_pico)] for b in equipe))
        for dia in dias_semana:
            if dia == dia_do_pico or horarios_loja[DIAS_SEMANA[dia.weekday()]] is None:
                continue
            presentes = pessoas_no_dia(dia)
            if regras["dia_pico"]:
                model.Add(no_pico >= presentes)
            if regras["dia_pico"] and regras["pref_pico"]:
                empate = model.NewBoolVar(f"empate_{dia.isoformat()}")
                model.Add(presentes == no_pico).OnlyEnforceIf(empate)
                model.Add(presentes <= no_pico - 1).OnlyEnforceIf(empate.Not())
                empates.append(empate)

    if regras["descanso_11h"]:
        for dia in datas:
            seguinte = dia + timedelta(days=1)
            if seguinte not in no_mes:
                continue
            nome = DIAS_SEMANA[dia.weekday()]
            nome_seguinte = DIAS_SEMANA[seguinte.weekday()]
            for nome_atual, turno, nome_prox, turno_seguinte in pares_sem_descanso(horarios_loja, jornada_min):
                if nome_atual != nome or nome_prox != nome_seguinte:
                    continue
                if turno not in turnos_por_data[dia] or turno_seguinte not in turnos_por_data[seguinte]:
                    continue
                for balconista in equipe:
                    model.Add(
                        x[(balconista, dia, turno)] + x[(balconista, seguinte, turno_seguinte)] <= 1
                    )
        vespera = primeiro - timedelta(days=1)
        nome_vespera = DIAS_SEMANA[vespera.weekday()]
        nome_primeiro = DIAS_SEMANA[primeiro.weekday()]
        for balconista, passado in antes.items():
            if balconista not in balconistas:
                continue
            valor = passado.get(vespera)
            if not _celula_trabalho(valor):
                continue
            for nome_atual, turno, nome_prox, turno_seguinte in pares_sem_descanso(horarios_loja, jornada_min):
                if nome_atual != nome_vespera or turno != valor or nome_prox != nome_primeiro:
                    continue
                if turno_seguinte not in turnos_por_data.get(primeiro, []):
                    continue
                if (balconista, primeiro, turno_seguinte) not in x:
                    continue
                model.Add(x[(balconista, primeiro, turno_seguinte)] == 0)

    # No máximo cinco dias de trabalho seguidos, em qualquer data. A virada da semana não abre exceção.
    folga_dia = {}
    if (
        regras["max_duas_folgas"]
        or regras["pref_duas_folgas"]
        or regras["max_cinco_seguidos"]
        or regras["max_folgas_7dias"]
    ):
        for balconista in equipe:
            for dia in datas:
                folga = model.NewBoolVar(f"folga_{balconista}_{dia.isoformat()}")
                variaveis = vars_pessoa_dia(balconista, dia)
                if variaveis:
                    model.Add(folga + sum(variaveis) == 1)
                else:
                    model.Add(folga == 1)
                folga_dia[(balconista, dia)] = folga
    if regras["max_duas_folgas"]:
        for pessoa in equipe:
            for indice in range(len(datas) - 2):
                janela = datas[indice:indice + 3]
                limite = sum(folga_dia[(pessoa, dia)] for dia in janela)
                if pessoa in lacuna_ativa:
                    model.Add(limite <= 2).OnlyEnforceIf(lacuna_ativa[pessoa])
                else:
                    model.Add(limite <= 2)
        for balconista, passado in antes.items():
            if balconista not in balconistas:
                continue
            for deslocamento in (2, 1):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=i) for i in range(3)]
                if any(dia < primeiro and dia not in passado for dia in janela):
                    continue
                constante = 0
                termos = []
                for dia in janela:
                    if dia < primeiro:
                        if _celula_folga(passado[dia]):
                            constante += 1
                    elif (balconista, dia) in folga_dia:
                        termos.append(folga_dia[(balconista, dia)])
                if termos and constante <= 2:
                    model.Add(sum(termos) <= 2 - constante)
    if regras["max_cinco_seguidos"]:
        for balconista in equipe:
            for indice in range(len(datas) - 5):
                janela = datas[indice:indice + 6]
                model.Add(sum(folga_dia[(balconista, dia)] for dia in janela) >= 1)
            passado = antes.get(balconista)
            if not passado:
                continue
            for deslocamento in range(1, 6):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=passo) for passo in range(6)]
                if any(dia < primeiro and dia not in passado for dia in janela):
                    continue
                constante = sum(
                    1 for dia in janela if dia < primeiro and _celula_folga(passado[dia])
                )
                if constante >= 1:
                    continue
                termos = [
                    folga_dia[(balconista, dia)]
                    for dia in janela
                    if dia >= primeiro and (balconista, dia) in folga_dia
                ]
                if termos:
                    model.Add(sum(termos) >= 1)

    if regras["max_folgas_7dias"]:
        # Pelo menos 2 folgas: no máximo 5 trabalhos. No máximo 3: a terceira é a
        # emenda de sexta para sábado, e a semana de sábado a sexta continua com 2.
        for pessoa in equipe:
            for indice in range(len(datas) - 6):
                janela = datas[indice:indice + 7]
                soma = sum(folga_dia[(pessoa, dia)] for dia in janela)
                if pessoa in lacuna_ativa:
                    model.Add(soma >= 2).OnlyEnforceIf(lacuna_ativa[pessoa])
                    model.Add(soma <= 3).OnlyEnforceIf(lacuna_ativa[pessoa])
                else:
                    model.Add(soma >= 2)
                    model.Add(soma <= 3)
            passado = antes.get(pessoa)
            if not passado:
                continue
            for deslocamento in range(1, 7):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=passo) for passo in range(7)]
                if any(dia < primeiro and dia not in passado for dia in janela):
                    continue
                constante = sum(
                    1 for dia in janela if dia < primeiro and _celula_folga(passado[dia])
                )
                if constante > 3:
                    continue
                termos_folga = [
                    folga_dia[(pessoa, dia)]
                    for dia in janela
                    if dia >= primeiro and (pessoa, dia) in folga_dia
                ]
                if not termos_folga:
                    continue
                if pessoa in lacuna_ativa:
                    if constante < 2:
                        model.Add(sum(termos_folga) >= 2 - constante).OnlyEnforceIf(lacuna_ativa[pessoa])
                    model.Add(sum(termos_folga) <= 3 - constante).OnlyEnforceIf(lacuna_ativa[pessoa])
                else:
                    if constante < 2:
                        model.Add(sum(termos_folga) >= 2 - constante)
                    model.Add(sum(termos_folga) <= 3 - constante)

    # Cada par de duas folgas seguidas entra no objetivo, inclusive sábado com domingo.
    duas_seguidas = []
    if regras["pref_duas_folgas"]:
        for balconista in balconistas:
            for indice in range(len(datas) - 1):
                hoje = datas[indice]
                amanha = datas[indice + 1]
                par = model.NewBoolVar(f"duas_folgas_{balconista}_{hoje.isoformat()}")
                soma = folga_dia[(balconista, hoje)] + folga_dia[(balconista, amanha)]
                model.Add(soma == 2).OnlyEnforceIf(par)
                model.Add(soma <= 1).OnlyEnforceIf(par.Not())
                duas_seguidas.append(par)
        vespera = primeiro - timedelta(days=1)
        for balconista, passado in antes.items():
            if balconista not in balconistas or not _celula_folga(passado.get(vespera)):
                continue
            if (balconista, primeiro) not in folga_dia:
                continue
            duas_seguidas.append(folga_dia[(balconista, primeiro)])

    # Folga de fim de semana é preferência. Domingo fechado fica fixo para todo mundo.
    folgas_por_pessoa = {balconista: [] for balconista in balconistas}
    rotulos_fds = []
    ancora_fds = None
    if regras["pref_fim_de_semana"]:
        for semana in semanas:
            sabado = semana[5]
            domingo = semana[6]
            if not domingo_aberto:
                if sabado not in no_mes:
                    continue
                rotulo = sabado.strftime("%d/%m")
            else:
                if sabado not in no_mes or domingo not in no_mes:
                    continue
                rotulo = f"{sabado.strftime('%d/%m')}–{domingo.strftime('%d/%m')}"
            rotulos_fds.append(rotulo)
            if ancora_fds is None:
                ancora_fds = (sabado, domingo)
            for balconista in balconistas:
                if domingo_aberto:
                    variaveis = vars_pessoa_dia(balconista, sabado) + vars_pessoa_dia(balconista, domingo)
                else:
                    variaveis = vars_pessoa_dia(balconista, sabado)
                folga = model.NewBoolVar(f"folga_fds_{balconista}_{sabado.isoformat()}")
                if variaveis:
                    trabalhou = sum(variaveis)
                    model.Add(trabalhou == 0).OnlyEnforceIf(folga)
                    model.Add(trabalhou >= 1).OnlyEnforceIf(folga.Not())
                else:
                    model.Add(folga == 1)
                folgas_por_pessoa[balconista].append(folga)

    seguidos = []
    folgas_todas = []
    for balconista, folgas in folgas_por_pessoa.items():
        folgas_todas.extend(folgas)
        for anterior, atual in zip(folgas, folgas[1:]):
            seguido = model.NewBoolVar(f"fds_seguido_{balconista}_{anterior.Name()}")
            model.Add(anterior + atual == 2).OnlyEnforceIf(seguido)
            model.Add(anterior + atual <= 1).OnlyEnforceIf(seguido.Not())
            seguidos.append(seguido)

    if regras["pref_fim_de_semana"] and ancora_fds and antes:
        sabado_prev = ancora_fds[0] - timedelta(days=7)
        domingo_prev = ancora_fds[1] - timedelta(days=7)
        for balconista, folgas in folgas_por_pessoa.items():
            if not folgas or balconista not in antes:
                continue
            passado = antes[balconista]
            if domingo_prev < primeiro:
                if _fds_no_passado(passado, sabado_prev, domingo_prev, domingo_aberto) is True:
                    seguidos.append(folgas[0])
                continue
            if sabado_prev not in passado or not _celula_folga(passado[sabado_prev]):
                continue
            vars_domingo = vars_pessoa_dia(balconista, domingo_prev)
            if not vars_domingo:
                seguidos.append(folgas[0])
                continue
            folga_domingo = model.NewBoolVar(f"folga_domingo_antes_{balconista}")
            model.Add(sum(vars_domingo) == 0).OnlyEnforceIf(folga_domingo)
            model.Add(sum(vars_domingo) >= 1).OnlyEnforceIf(folga_domingo.Not())
            par = model.NewBoolVar(f"fds_antes_{balconista}")
            model.AddBoolAnd([folga_domingo, folgas[0]]).OnlyEnforceIf(par)
            model.AddBoolOr([folga_domingo.Not(), folgas[0].Not()]).OnlyEnforceIf(par.Not())
            seguidos.append(par)

    teto_folga = None
    if regras["pref_fim_de_semana"] and len(rotulos_fds) >= 2:
        teto_folga = model.NewIntVar(0, len(rotulos_fds), "teto_folga_fds")
        for folgas in folgas_por_pessoa.values():
            if folgas:
                model.Add(sum(folgas) <= teto_folga)

    # Semanal: de segunda a sexta o turno se repete dentro da semana, quando der.
    # Mensal: o turno que a pessoa fizer vale todos os dias do mês.
    # A tabela escolhe o turno de cada pessoa. Variável fica fora dessa trava.
    # Variável abertura só entra nos três primeiros turnos do dia.
    # Variável fechamento só entra nos dois últimos.
    escalas_usadas = []
    codigos_mes = []
    for dia in datas:
        for turno in turnos_por_data[dia]:
            if turno not in codigos_mes:
                codigos_mes.append(turno)

    def travar_um_turno(balconista):
        usos = []
        for turno in codigos_mes:
            trabalhos = [
                x[(balconista, dia, turno)]
                for dia in datas
                if turno in turnos_por_data[dia]
            ]
            usa = model.NewBoolVar(f"trava_mes_{balconista}_{turno}")
            if trabalhos:
                model.AddMaxEquality(usa, trabalhos)
            else:
                model.Add(usa == 0)
            usos.append(usa)
        if usos:
            model.Add(sum(usos) <= 1)

    def travar_turno_escolhido(balconista, codigo):
        for dia in datas:
            for turno in turnos_por_data[dia]:
                if turno != codigo:
                    model.Add(x[(balconista, dia, turno)] == 0)

    def limitar_faixa(balconista, codigo):
        for dia in datas:
            turnos = turnos_por_data[dia]
            permitidos = set(turnos_da_faixa(turnos, codigo))
            for turno in turnos:
                if turno not in permitidos:
                    model.Add(x[(balconista, dia, turno)] == 0)

    if turnos_pessoas is not None:
        validos = set(codigos_mes)
        for indice, balconista in enumerate(balconistas):
            bruto = turnos_pessoas[indice] if indice < len(turnos_pessoas) else TURNO_VARIAVEL
            codigo = codigo_turno_pessoa(bruto, validos)
            if codigo == TURNO_VARIAVEL:
                continue
            if codigo in (TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
                limitar_faixa(balconista, codigo)
                continue
            travar_turno_escolhido(balconista, codigo)
        if travar == "mensal" and regras["turno_mensal"]:
            for lacuna in lacunas:
                travar_um_turno(lacuna)
    elif travar == "mensal" and regras["turno_mensal"]:
        for balconista in equipe:
            travar_um_turno(balconista)
    elif regras["pref_turno_semanal"]:
        for indice_semana, semana in enumerate(semanas):
            dias_uteis = [dia for dia in semana[:5] if dia in no_mes]
            dias_uteis_antes = [dia for dia in semana[:5] if dia < primeiro]
            if not dias_uteis:
                continue
            turnos_uteis = turnos_por_data[dias_uteis[0]]
            for balconista in equipe:
                passado = antes.get(balconista, {})
                turnos_fixos = set()
                if passado and all(dia in passado for dia in dias_uteis_antes):
                    turnos_fixos = {
                        passado[dia]
                        for dia in dias_uteis_antes
                        if _celula_trabalho(passado[dia]) and passado[dia] in turnos_uteis
                    }
                if len(dias_uteis) < 2 and not turnos_fixos:
                    continue
                for turno in turnos_uteis:
                    presentes = [
                        x[(balconista, dia, turno)]
                        for dia in dias_uteis
                        if turno in turnos_por_data[dia]
                    ]
                    if not presentes and turno not in turnos_fixos:
                        continue
                    usa = model.NewBoolVar(f"usa_{balconista}_{indice_semana}_{turno}")
                    if turno in turnos_fixos:
                        model.Add(usa == 1)
                    else:
                        model.AddMaxEquality(usa, presentes)
                    escalas_usadas.append(usa)

    termos = []
    if regras["pref_pico"] and picos:
        termos.append(sum(picos) * PESO_PICO)
    if regras["pref_pico"] and empates:
        termos.append(sum(empates) * PESO_EMPATE)
    if regras["pref_pico"] and turnos_pico:
        termos.append(sum(turnos_pico) * -PESO_TURNO_PICO)
    if regras["pref_fim_de_semana"] and seguidos:
        termos.append(sum(seguidos) * PESO_FDS_SEGUIDO)
    if regras["pref_duas_folgas"] and duas_seguidas:
        termos.append(sum(duas_seguidas) * PESO_DUAS_FOLGAS)
    if regras["pref_fim_de_semana"] and folgas_todas:
        # Prefere revezar a folga, sem pesar mais que o dia de pico.
        termos.append(sum(folgas_todas) * -PESO_FOLGA_FDS)
    if teto_folga is not None:
        termos.append(teto_folga * PESO_TETO_FDS)
    quinto = quinto_dia_util(ano, mes)
    if (
        regras["pref_quinto_dia"]
        and quinto in no_mes
        and horarios_loja[DIAS_SEMANA[quinto.weekday()]] is not None
    ):
        # Menos folgas possível no 5º dia útil, sem obrigar folga zero.
        termos.append(pessoas_no_dia(quinto) * -PESO_QUINTO)
    if regras["pref_turno_semanal"] and escalas_usadas:
        termos.append(sum(escalas_usadas) * PESO_TURNO_SEMANAL)
    if regras["pref_inicio"]:
        for dia in datas:
            turnos = turnos_por_data[dia]
            if len(turnos) < 2 or horarios_loja[DIAS_SEMANA[dia.weekday()]] is None:
                continue
            for indice, turno in enumerate(turnos):
                if indice == 0:
                    continue
                termos.append(sum(x[(b, dia, turno)] for b in equipe) * (indice * PESO_INICIO))
            contagens = []
            for turno in turnos[:-1]:
                contagem = model.NewIntVar(0, len(equipe), f"contagem_{dia.isoformat()}_{turno}")
                model.Add(contagem == sum(x[(b, dia, turno)] for b in equipe))
                contagens.append(contagem)
            maior = model.NewIntVar(0, len(equipe), f"maior_inicio_{dia.isoformat()}")
            model.AddMaxEquality(maior, contagens)
            termos.append(maior * PESO_ESPALHAR)
            termos.append(sum(x[(b, dia, turnos[-1])] for b in equipe) * PESO_FECHAMENTO)
    for dia in datas:
        nome = DIAS_SEMANA[dia.weekday()]
        termo = termo_meio(
            model,
            x,
            equipe,
            dia,
            turnos_por_data[dia],
            horarios_loja[nome],
            alvo_do_meio(
                nome,
                bool(regras["feriado"] and dia in feriados_mes),
                domingo_aberto,
                simultaneos,
                simultaneos_domingo,
            ),
            dia.isoformat(),
            jornada_min,
        )
        if termo is not None:
            termos.append(termo * -PESO_SIMULTANEO)

    if so_dias_uteis:
        # Sem cobertura para completar, Variável fica num turno só: o mais cedo da faixa.
        for indice, pessoa in enumerate(balconistas):
            codigo = TURNO_VARIAVEL
            if turnos_pessoas is not None and indice < len(turnos_pessoas):
                codigo = codigo_turno_pessoa(turnos_pessoas[indice], set(codigos_mes))
            if codigo not in (TURNO_VARIAVEL, TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
                continue
            usos = []
            vistos = []
            for dia in datas:
                for turno in turnos_por_data[dia]:
                    if turno not in vistos:
                        vistos.append(turno)
            for turno in vistos:
                trabalhos = [
                    x[(pessoa, dia, turno)]
                    for dia in datas
                    if (pessoa, dia, turno) in x
                ]
                if not trabalhos:
                    continue
                usa = model.NewBoolVar(f"usa_util_{pessoa}_{turno}")
                model.AddMaxEquality(usa, trabalhos)
                usos.append(usa)
                passo = int(turno[1:]) - 1
                if passo:
                    termos.append(sum(trabalhos) * passo * PESO_INICIO)
            if len(usos) > 1:
                termos.append(sum(usos) * PESO_TURNO_SEMANAL)

    def pool_de_lacunas():
        # Gente a mais para a cobertura diária caber na 5x2, com folga para as 11 h.
        falta = lacunas_necessarias(
            datas,
            turnos_por_data,
            horarios_loja,
            feriados_mes,
            domingo_aberto,
            min_simultaneos,
            min_fechamento,
            min_simultaneos_domingo,
            min_fechamento_domingo,
            simultaneos,
            simultaneos_domingo,
            regras,
            minimo_pico,
            qtd_balconistas,
        )
        return min(TETO_LACUNAS, max(falta, 4))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 30
    if lacuna_ativa:
        # Primeiro a menor quantidade de lacunas. Depois as preferências, com essa quantidade fixa.
        model.Minimize(sum(lacuna_ativa.values()))
        status = solver.Solve(model)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            usadas = int(sum(solver.Value(var) for var in lacuna_ativa.values()))
            model.Add(sum(lacuna_ativa.values()) == usadas)
            model.Minimize(sum(termos) if termos else 0)
            solver_pref = cp_model.CpSolver()
            solver_pref.parameters.max_time_in_seconds = 30
            status_pref = solver_pref.Solve(model)
            if status_pref in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                solver = solver_pref
                status = status_pref
    else:
        model.Minimize(sum(termos) if termos else 0)
        status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # A conta inicial não vê turno travado. Se ficou curta, abre o teto e usa o mínimo que fecha.
        if status != cp_model.UNKNOWN and int(lacunas_extra) < TETO_LACUNAS:
            return gerar_escala_mensal(
                id_loja,
                classificacao,
                qtd_balconistas,
                min_simultaneos,
                min_simultaneos_domingo,
                dia_pico,
                turno_pico,
                ano,
                mes,
                travar,
                regras,
                min_fechamento,
                min_fechamento_domingo,
                simultaneos,
                simultaneos_domingo,
                jornada_min,
                qtd_domingo,
                rotulo_equipe,
                continuidade,
                TETO_LACUNAS,
                turnos_pessoas,
                generos,
                so_dias_uteis,
            )
        if not lacunas_extra:
            return gerar_escala_mensal(
                id_loja,
                classificacao,
                qtd_balconistas,
                min_simultaneos,
                min_simultaneos_domingo,
                dia_pico,
                turno_pico,
                ano,
                mes,
                travar,
                regras,
                min_fechamento,
                min_fechamento_domingo,
                simultaneos,
                simultaneos_domingo,
                jornada_min,
                qtd_domingo,
                rotulo_equipe,
                continuidade,
                pool_de_lacunas(),
                turnos_pessoas,
                generos,
                so_dias_uteis,
            )
        if status == cp_model.UNKNOWN:
            raise ValueError(
                "O mês não fechou no tempo limite. Gere de novo ou reduza a equipe."
            )
        complemento = ""
        if antes:
            complemento = " O mês anterior entra nessa conta para quem tem o mesmo nome."
        if so_dias_uteis:
            raise ValueError(
                f"Inviável matematicamente para {rotulo_equipe}. "
                "A equipe trabalha só de segunda a sexta e as regras ligadas não fecham, "
                f"nem com gente a mais.{complemento}"
            )
        raise ValueError(
            f"Inviável matematicamente para {rotulo_equipe}. "
            f"Com {qtd_balconistas} pessoas, a cobertura, a semana de sábado a sexta "
            "e as regras ligadas não fecham, nem com gente a mais."
            f"{complemento}"
        )

    linhas = []
    indice_lacuna = 0
    for pessoa in equipe:
        if pessoa in lacuna_ativa and solver.Value(lacuna_ativa[pessoa]) == 0:
            continue
        nome = pessoa
        if pessoa in lacuna_ativa:
            indice_lacuna += 1
            nome = f"Lacuna_{indice_lacuna}"
        linha = {"Balconista": nome}
        for dia in datas:
            linha[str(dia.day)] = _codigo_dia(solver, x, pessoa, dia, turnos_por_data[dia])
        linhas.append(linha)
    return pd.DataFrame(linhas)


def _coluna_do_dia(grade, dia):
    if str(dia.day) in grade.columns:
        return str(dia.day)
    if dia.day in grade.columns:
        return dia.day
    return None


def _texto_celula(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    return str(valor).strip()


def _ausencia_na_tela(valor):
    # Escala antiga gravou F. Na tela e na validação isso é DSR.
    texto = _texto_celula(valor)
    chave = texto.upper()
    if chave in {"F", "FOLGA"} or chave.startswith("FOLGA"):
        return DSR
    return texto


def _data_curta(dia):
    return dia.strftime("%d/%m")


def diagnosticar_escala(
    grade,
    classificacao,
    min_simultaneos,
    min_simultaneos_domingo,
    dia_pico,
    turno_pico,
    ano,
    mes,
    travar="semanal",
    regras=None,
    min_fechamento=None,
    min_fechamento_domingo=None,
    simultaneos=0,
    simultaneos_domingo=None,
    jornada_min=None,
    qtd_domingo=None,
    auditar_fechamento=True,
    continuidade=None,
    turnos_pessoas=None,
    generos=None,
    so_dias_uteis=False,
    jornadas_pessoas=None,
):
    regras = normalizar_regras(regras)
    jornada_min = _minutos_jornada(jornada_min)
    if min_fechamento is None:
        min_fechamento = min_simultaneos
    if min_fechamento_domingo is None:
        min_fechamento_domingo = min_simultaneos_domingo
    horarios_loja = decodificar_classificacao(classificacao)
    domingo_aberto = horarios_loja["Domingo"] is not None
    datas = [
        date(ano, mes, dia)
        for dia in range(1, calendar.monthrange(ano, mes)[1] + 1)
    ]
    no_mes = set(datas)
    semanas = _semanas_do_mes(ano, mes)
    feriados_mes = dict(feriados_no_mes(ano, mes))
    feriados_abertos = [
        dia
        for dia in datas
        if dia in feriados_mes and horarios_loja[DIAS_SEMANA[dia.weekday()]] is not None
    ]
    semana_da_folga = semana_fraca(ano, mes)
    dias_fracos = []
    if semana_da_folga is not None:
        dias_fracos = [dia for dia in semana_da_folga if dia in no_mes]
    folga_extra = (
        regras["feriado"]
        and regras["escala_5x2"]
        and len(dias_fracos) == 7
        and bool(feriados_abertos)
    )
    detalhes = {dia: detalhe_do_dia(classificacao, dia, regras, jornada_min) for dia in datas}
    cache_detalhe = {}

    def detalhe_jornada(dia, jornada):
        chave = (dia, int(jornada))
        if chave not in cache_detalhe:
            cache_detalhe[chave] = detalhe_do_dia(classificacao, dia, regras, int(jornada))
        return cache_detalhe[chave]

    erros = []
    avisos = []
    notas = []

    def ler(serie, dia):
        coluna = _coluna_do_dia(grade, dia)
        if coluna is None:
            return ""
        return _ausencia_na_tela(serie[coluna])

    def pisos(dia):
        nome = DIAS_SEMANA[dia.weekday()]
        return pisos_do_dia(
            nome,
            bool(regras["feriado"] and dia in feriados_mes),
            domingo_aberto,
            min_simultaneos,
            min_fechamento,
            min_simultaneos_domingo,
            min_fechamento_domingo,
        )

    grade_ok = []
    jornadas_linhas = []
    indice_real = 0
    for _, serie in grade.iterrows():
        nome = str(serie["Balconista"])
        if _eh_lacuna(nome) or jornadas_pessoas is None or indice_real >= len(jornadas_pessoas):
            jornada_linha = jornada_min
        else:
            jornada_linha = _minutos_jornada(jornadas_pessoas[indice_real])
        if not _eh_lacuna(nome):
            indice_real += 1
        jornadas_linhas.append(jornada_linha)
        linha = {}
        for dia in datas:
            valor = ler(serie, dia)
            opcoes = detalhe_jornada(dia, jornada_linha)["opcoes"]
            if valor not in opcoes:
                erros.append(
                    f"{_data_curta(dia)}, {nome}: \"{valor or 'vazio'}\" não é turno, DSR, férias nem folga banco deste dia."
                )
            if so_dias_uteis and dia.weekday() >= 5 and _celula_trabalho(valor):
                erros.append(
                    f"{nome}: {valor} em {_data_curta(dia)}. Esta equipe trabalha só de segunda a sexta."
                )
            linha[dia] = valor
        grade_ok.append((nome, linha))

    primeiro = datas[0]
    antes = {}
    if continuidade:
        for nome, dias in continuidade.items():
            recorte = {
                dia: valor
                for dia, valor in dias.items()
                if isinstance(dia, date) and dia < primeiro
            }
            if recorte:
                antes[_nome_chave(nome)] = recorte

    if regras["escala_5x2"] or folga_extra:
        for semana in _semanas_de_sabado(ano, mes):
            dias_semana = [dia for dia in semana if dia in no_mes]
            dias_antes = [dia for dia in semana if dia < primeiro]
            dias_depois = [dia for dia in semana if dia > datas[-1]]
            if not regras["escala_5x2"]:
                continue
            alvo = _trabalhos_da_semana(horarios_loja, semana)
            inicio = _data_curta(semana[0])
            fim = _data_curta(semana[-1])
            if not dias_antes and not dias_depois:
                for nome, linha in grade_ok:
                    trabalhos = sum(1 for dia in dias_semana if linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
                    if trabalhos != alvo:
                        erros.append(
                            f"{nome}: {trabalhos} turnos na semana {inicio}–{fim}. "
                            f"A semana de sábado a sexta pede {alvo}. "
                            "Dia de loja fechada conta como folga."
                        )
                continue
            if dias_antes and not dias_depois:
                for nome, linha in grade_ok:
                    passado = antes.get(_nome_chave(nome))
                    if not passado or any(dia not in passado for dia in dias_antes):
                        continue
                    trabalhos = sum(1 for dia in dias_antes if _celula_trabalho(passado[dia]))
                    trabalhos += sum(1 for dia in dias_semana if linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
                    if trabalhos != alvo:
                        erros.append(
                            f"{nome}: {trabalhos} turnos na semana {inicio}–{fim}, "
                            f"contando o mês anterior. A semana de sábado a sexta pede {alvo}."
                        )
                continue
            if dias_depois and not dias_antes:
                abertos_depois = sum(
                    1 for dia in dias_depois if _loja_aberta_no_dia(horarios_loja, dia)
                )
                inferior = max(0, alvo - abertos_depois)
                for nome, linha in grade_ok:
                    trabalhos = sum(1 for dia in dias_semana if linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
                    if trabalhos < inferior or trabalhos > alvo:
                        erros.append(
                            f"{nome}: {trabalhos} turnos de {inicio} a {_data_curta(dias_semana[-1])}. "
                            f"Essa semana termina em {fim} e pede de {inferior} a {alvo} turnos "
                            "até aqui, para fechar em 5."
                        )

    if regras["max_cinco_seguidos"]:
        def _trabalhou_na_linha(nome, linha, dia):
            if dia < primeiro:
                passado = antes.get(_nome_chave(nome))
                if not passado or dia not in passado:
                    return None
                return _celula_trabalho(passado[dia])
            return linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO)

        for nome, linha in grade_ok:
            for indice in range(len(datas) - 5):
                janela = datas[indice:indice + 6]
                if all(linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO) for dia in janela):
                    erros.append(
                        f"{nome}: seis dias de trabalho seguidos, de {_data_curta(janela[0])} "
                        f"a {_data_curta(janela[-1])}. Não pode passar de cinco, com ou sem virada de semana."
                    )
            for deslocamento in range(1, 6):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=passo) for passo in range(6)]
                marcas = [_trabalhou_na_linha(nome, linha, dia) for dia in janela]
                if any(marca is None for marca in marcas):
                    continue
                if all(marcas):
                    erros.append(
                        f"{nome}: seis dias de trabalho seguidos, de {_data_curta(janela[0])} "
                        f"a {_data_curta(janela[-1])}, contando o mês anterior."
                    )

    if regras["max_folgas_7dias"]:
        def _folga_na_linha(nome, linha, dia):
            if dia < primeiro:
                passado = antes.get(_nome_chave(nome))
                if not passado or dia not in passado:
                    return None
                return _celula_folga(passado[dia])
            return _celula_folga(linha[dia])

        for nome, linha in grade_ok:
            for indice in range(len(datas) - 6):
                janela = datas[indice:indice + 7]
                folgas = sum(1 for dia in janela if _celula_folga(linha[dia]))
                trabalhos = 7 - folgas
                if trabalhos > 5:
                    erros.append(
                        f"{nome}: {trabalhos} trabalhos de {_data_curta(janela[0])} a "
                        f"{_data_curta(janela[-1])}. Em 7 dias corridos o máximo é 5."
                    )
                elif folgas > 3:
                    erros.append(
                        f"{nome}: {folgas} folgas de {_data_curta(janela[0])} a "
                        f"{_data_curta(janela[-1])}. Em 7 dias corridos o máximo é 3."
                    )
            for deslocamento in range(1, 7):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=passo) for passo in range(7)]
                marcas = [_folga_na_linha(nome, linha, dia) for dia in janela]
                if any(marca is None for marca in marcas):
                    continue
                folgas = sum(marcas)
                trabalhos = 7 - folgas
                if trabalhos > 5:
                    erros.append(
                        f"{nome}: {trabalhos} trabalhos de {_data_curta(janela[0])} a "
                        f"{_data_curta(janela[-1])}, contando o mês anterior. "
                        "Em 7 dias corridos o máximo é 5."
                    )
                elif folgas > 3:
                    erros.append(
                        f"{nome}: {folgas} folgas de {_data_curta(janela[0])} a "
                        f"{_data_curta(janela[-1])}, contando o mês anterior. "
                        "Em 7 dias corridos o máximo é 3."
                    )

    for dia in datas:
        detalhe = detalhes[dia]
        if detalhe["horario"] is None or not detalhe["turnos"]:
            continue
        piso_abertura, piso_fechamento = pisos(dia)
        abertura = detalhe["turnos"][0]
        presentes_abertura = sum(1 for _, linha in grade_ok if linha[dia] == abertura)
        if presentes_abertura < piso_abertura:
            erros.append(
                f"{_data_curta(dia)}: abertura {abertura} com {presentes_abertura} "
                f"pessoa(s). A abertura pede {piso_abertura}."
            )
        if len(detalhe["turnos"]) > 1:
            turno_fechamento = detalhe["turnos"][-1]
            presentes_fechamento = sum(1 for _, linha in grade_ok if linha[dia] == turno_fechamento)
            if presentes_fechamento < piso_fechamento:
                erros.append(
                    f"{_data_curta(dia)}: fechamento {turno_fechamento} com {presentes_fechamento} "
                    f"pessoa(s). O fechamento pede {piso_fechamento}."
                )
        if detalhe["horario"] is not None:
            alvo = alvo_do_meio(
                detalhe["nome"],
                bool(regras["feriado"] and dia in feriados_mes),
                domingo_aberto,
                simultaneos,
                simultaneos_domingo,
            )
            cobrem = set(turnos_que_cobrem_o_meio(detalhe["horario"][0], detalhe["horario"][1], jornada_min))
            no_meio = sum(1 for _, linha in grade_ok if linha[dia] in cobrem)
            if alvo and no_meio < alvo:
                erros.append(
                    f"{_data_curta(dia)}: {no_meio} pessoa(s) no meio do expediente. "
                    f"O simultâneo pede {alvo}."
                )

    if qtd_domingo is not None:
        for dia in datas:
            if DIAS_SEMANA[dia.weekday()] != "Domingo" or detalhes[dia]["horario"] is None:
                continue
            presentes = sum(
                1
                for nome, linha in grade_ok
                if not _eh_lacuna(nome) and linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO)
            )
            if presentes > int(qtd_domingo):
                erros.append(
                    f"{_data_curta(dia)}: {presentes} pessoa(s) no domingo. "
                    f"Os disponíveis nesse dia são {int(qtd_domingo)}."
                )

    if horarios_loja["Domingo"] is not None:
        domingos = domingos_entre(primeiro - timedelta(days=14), datas[-1])

        def marca_domingo(dia, linha, passado):
            if dia < primeiro:
                if not passado or dia not in passado:
                    return None
                return _celula_trabalho(passado[dia])
            return linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO)

        def erros_dois_domingos(nome, linha, passado):
            for indice in range(len(domingos) - 2):
                janela = domingos[indice:indice + 3]
                if all(dia < primeiro for dia in janela):
                    continue
                marcas = [marca_domingo(dia, linha, passado) for dia in janela]
                if any(marca is None for marca in marcas) or sum(marcas) <= 2:
                    continue
                datas_txt = ", ".join(_data_curta(dia) for dia in janela)
                erros.append(
                    f"{nome}: trabalhou três domingos seguidos ({datas_txt}). "
                    "Depois de dois domingos, o seguinte é folga."
                )

        def erros_dois_domingos_mulher(nome, linha, passado):
            for indice in range(len(domingos) - 1):
                anterior, seguinte = domingos[indice], domingos[indice + 1]
                if seguinte < primeiro:
                    continue
                marca_anterior = marca_domingo(anterior, linha, passado)
                marca_seguinte = marca_domingo(seguinte, linha, passado)
                if marca_anterior and marca_seguinte:
                    erros.append(
                        f"{nome}: trabalhou os domingos {_data_curta(anterior)} e {_data_curta(seguinte)}. "
                        "Mulher não trabalha dois domingos seguidos."
                    )

        turnos_domingo = turnos_do_horario(horarios_loja["Domingo"], regras, jornada_min)
        indice_pessoa = 0
        for nome, linha in grade_ok:
            passado = antes.get(_nome_chave(nome))
            if _eh_lacuna(nome):
                erros_dois_domingos(nome, linha, passado)
                continue
            bruto = None
            if generos is not None and indice_pessoa < len(generos):
                bruto = generos[indice_pessoa]
            codigo = TURNO_VARIAVEL
            if turnos_pessoas is not None and indice_pessoa < len(turnos_pessoas):
                codigo = codigo_turno_pessoa(turnos_pessoas[indice_pessoa])
            indice_pessoa += 1
            if codigo_genero(bruto) == GENERO_FEMININO:
                if turno_existe_no_domingo(codigo, turnos_domingo):
                    erros_dois_domingos_mulher(nome, linha, passado)
            else:
                erros_dois_domingos(nome, linha, passado)

    if regras["dia_pico"] and dia_pico in DIAS_SEMANA:
        indice_pico = DIAS_SEMANA.index(dia_pico)
        minimo_pico = min_simultaneos_domingo if dia_pico == "Domingo" else min_simultaneos
        for semana in semanas:
            dias_semana = [dia for dia in semana if dia in no_mes]
            dia_do_pico = next((dia for dia in dias_semana if dia.weekday() == indice_pico), None)
            if dia_do_pico is None or dia_do_pico in feriados_mes:
                continue
            no_pico = sum(1 for _, linha in grade_ok if linha[dia_do_pico] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
            if no_pico < 2 * minimo_pico:
                erros.append(
                    f"{_data_curta(dia_do_pico)} é dia de pico com {no_pico} pessoa(s). "
                    f"O dobro do mínimo é {2 * minimo_pico}."
                )
            for dia in dias_semana:
                if dia == dia_do_pico or detalhes[dia]["horario"] is None:
                    continue
                presentes = sum(1 for _, linha in grade_ok if linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
                if no_pico < presentes:
                    erros.append(
                        f"{_data_curta(dia_do_pico)} tem {no_pico} pessoa(s) e "
                        f"{_data_curta(dia)} tem {presentes}. O pico não pode ficar menor."
                    )

    if regras["descanso_11h"]:
        for (nome, linha), jornada_linha in zip(grade_ok, jornadas_linhas):
            for dia, seguinte in zip(datas, datas[1:]):
                turno = linha[dia]
                turno_seguinte = linha[seguinte]
                if not _celula_trabalho(turno) or not _celula_trabalho(turno_seguinte):
                    continue
                atual = detalhe_jornada(dia, jornada_linha)["faixas"]
                proximo = detalhe_jornada(seguinte, jornada_linha)["faixas"]
                if turno not in atual or turno_seguinte not in proximo:
                    continue
                _, fim = atual[turno].split(" às ")
                inicio, _ = proximo[turno_seguinte].split(" às ")
                if (24 * 60 - _minutos(fim)) + _minutos(inicio) < DESCANSO_MINIMO:
                    erros.append(
                        f"{nome}: {turno} em {_data_curta(dia)} e {turno_seguinte} em "
                        f"{_data_curta(seguinte)} não deixam 11 horas de descanso."
                    )
        vespera = primeiro - timedelta(days=1)
        nome_vespera = DIAS_SEMANA[vespera.weekday()]
        for (nome, linha), jornada_linha in zip(grade_ok, jornadas_linhas):
            passado = antes.get(_nome_chave(nome))
            if not passado:
                continue
            turno = passado.get(vespera)
            turno_seguinte = linha[primeiro]
            if not _celula_trabalho(turno) or not _celula_trabalho(turno_seguinte):
                continue
            faixa_anterior = calcular_horarios_turnos(
                horarios_loja[nome_vespera][0],
                horarios_loja[nome_vespera][1],
                jornada_linha,
            ) if horarios_loja[nome_vespera] else {}
            faixa_atual = detalhe_jornada(primeiro, jornada_linha)["faixas"]
            if turno not in faixa_anterior or turno_seguinte not in faixa_atual:
                continue
            _, fim = faixa_anterior[turno].split(" às ")
            inicio_turno, _ = faixa_atual[turno_seguinte].split(" às ")
            if (24 * 60 - _minutos(fim)) + _minutos(inicio_turno) < DESCANSO_MINIMO:
                erros.append(
                    f"{nome}: {turno} em {_data_curta(vespera)} e {turno_seguinte} em "
                    f"{_data_curta(primeiro)} não deixam 11 horas de descanso."
                )

    if regras["max_duas_folgas"]:
        for nome, linha in grade_ok:
            for indice in range(len(datas) - 2):
                janela = datas[indice:indice + 3]
                if all(_marcada_folga(linha[dia]) for dia in janela):
                    datas_txt = ", ".join(_data_curta(dia) for dia in janela)
                    erros.append(f"{nome}: três folgas seguidas em {datas_txt}.")
            passado = antes.get(_nome_chave(nome))
            if not passado:
                continue
            for deslocamento in (2, 1):
                inicio = primeiro - timedelta(days=deslocamento)
                janela = [inicio + timedelta(days=i) for i in range(3)]
                if any(dia < primeiro and dia not in passado for dia in janela):
                    continue
                folgas = 0
                for dia in janela:
                    if dia < primeiro:
                        folgas += int(_celula_folga(passado[dia]))
                    else:
                        folgas += int(_marcada_folga(linha[dia]))
                if folgas >= 3:
                    datas_txt = ", ".join(_data_curta(dia) for dia in janela)
                    erros.append(
                        f"{nome}: três folgas seguidas em {datas_txt}, contando o mês anterior."
                    )

    if turnos_pessoas is not None:
        indice_pessoa = 0
        for (nome, linha), jornada_linha in zip(grade_ok, jornadas_linhas):
            validos = set()
            for dia in datas:
                validos.update(detalhe_jornada(dia, jornada_linha)["turnos"])
            if _eh_lacuna(nome):
                if travar == "mensal" and regras["turno_mensal"]:
                    usados = sorted({valor for valor in linha.values() if valor not in ("", "F", DSR, FERIAS, FOLGA_BANCO)})
                    if len(usados) > 1:
                        erros.append(
                            f"{nome} usa {', '.join(usados)} no mês. O travamento mensal pede um turno só."
                        )
                continue
            bruto = turnos_pessoas[indice_pessoa] if indice_pessoa < len(turnos_pessoas) else TURNO_VARIAVEL
            indice_pessoa += 1
            codigo = codigo_turno_pessoa(bruto, validos)
            if codigo == TURNO_VARIAVEL:
                continue
            if codigo in (TURNO_VARIAVEL_ABERTURA, TURNO_VARIAVEL_FECHAMENTO):
                fora = []
                for dia in datas:
                    valor = linha[dia]
                    if not _celula_trabalho(valor):
                        continue
                    if valor not in turnos_da_faixa(detalhe_jornada(dia, jornada_linha)["turnos"], codigo):
                        fora.append(f"{valor} em {_data_curta(dia)}")
                if fora:
                    faixa = (
                        "nos três primeiros turnos do dia"
                        if codigo == TURNO_VARIAVEL_ABERTURA
                        else "nos dois últimos turnos do dia"
                    )
                    erros.append(f"{nome} usa {', '.join(fora)}. {codigo} só entra {faixa}.")
                continue
            usados = sorted({valor for valor in linha.values() if valor not in ("", "F", DSR, FERIAS, FOLGA_BANCO)})
            if any(valor != codigo for valor in usados):
                erros.append(
                    f"{nome} usa {', '.join(usados)} no mês. O turno escolhido é {codigo}."
                )
    elif travar == "mensal" and regras["turno_mensal"]:
        for nome, linha in grade_ok:
            usados = sorted({valor for valor in linha.values() if valor not in ("", "F", DSR, FERIAS, FOLGA_BANCO)})
            if len(usados) > 1:
                erros.append(
                    f"{nome} usa {', '.join(usados)} no mês. O travamento mensal pede um turno só."
                )

    if travar == "semanal" and regras["pref_turno_semanal"]:
        for semana in semanas:
            dias_uteis = [dia for dia in semana[:5] if dia in no_mes]
            if not dias_uteis:
                continue
            inicio = _data_curta(dias_uteis[0])
            dias_uteis_antes = [dia for dia in semana[:5] if dia < primeiro]
            for nome, linha in grade_ok:
                usados = {linha[dia] for dia in dias_uteis if linha[dia] not in ("", "F", DSR, FERIAS, FOLGA_BANCO)}
                passado = antes.get(_nome_chave(nome))
                if passado and all(dia in passado for dia in dias_uteis_antes):
                    usados.update(
                        passado[dia]
                        for dia in dias_uteis_antes
                        if _celula_trabalho(passado[dia])
                    )
                if len(usados) > 1:
                    avisos.append(
                        f"Preferência: {nome} muda de turno na semana de {inicio}: "
                        f"{', '.join(sorted(usados))}."
                    )

    if regras["pref_fim_de_semana"]:
        marcadores = []
        for semana in semanas:
            sabado, domingo = semana[5], semana[6]
            if not domingo_aberto:
                if sabado not in no_mes:
                    continue
                marcadores.append((sabado.strftime("%d/%m"), lambda linha, sabado=sabado: _marcada_folga(linha[sabado])))
            elif sabado in no_mes and domingo in no_mes:
                rotulo = f"{sabado.strftime('%d/%m')}–{domingo.strftime('%d/%m')}"
                marcadores.append(
                    (rotulo, lambda linha, sabado=sabado, domingo=domingo: _marcada_folga(linha[sabado]) and _marcada_folga(linha[domingo]))
                )
        for nome, linha in grade_ok:
            folgas = [teste(linha) for _, teste in marcadores]
            for indice in range(len(folgas) - 1):
                if folgas[indice] and folgas[indice + 1]:
                    anterior = marcadores[indice][0]
                    atual = marcadores[indice + 1][0]
                    avisos.append(
                        f"Preferência: {nome} folga em dois fins de semana seguidos ({anterior} e {atual})."
                    )
        if marcadores and antes:
            primeiro_rotulo = marcadores[0][0]
            # O fim de semana anterior ao primeiro que cai inteiro neste mês.
            for semana in semanas:
                sabado, domingo = semana[5], semana[6]
                if not domingo_aberto and sabado in no_mes:
                    ancora = (sabado, domingo)
                    break
                if domingo_aberto and sabado in no_mes and domingo in no_mes:
                    ancora = (sabado, domingo)
                    break
            else:
                ancora = None
            if ancora is not None:
                sabado_prev = ancora[0] - timedelta(days=7)
                domingo_prev = ancora[1] - timedelta(days=7)
                for nome, linha in grade_ok:
                    passado = antes.get(_nome_chave(nome))
                    if not passado:
                        continue
                    if domingo_prev < primeiro:
                        folga_antes = _fds_no_passado(
                            passado, sabado_prev, domingo_prev, domingo_aberto
                        )
                    elif sabado_prev in passado and _celula_folga(passado[sabado_prev]):
                        folga_antes = _marcada_folga(linha[domingo_prev])
                    else:
                        folga_antes = False
                    if folga_antes and marcadores[0][1](linha):
                        avisos.append(
                            "Preferência: "
                            f"{nome} folga em dois fins de semana seguidos "
                            f"(mês anterior e {primeiro_rotulo})."
                        )

    quinto = quinto_dia_util(ano, mes)
    if (
        regras["pref_quinto_dia"]
        and quinto in no_mes
        and horarios_loja[DIAS_SEMANA[quinto.weekday()]] is not None
    ):
        folgaram = [nome for nome, linha in grade_ok if _marcada_folga(linha[quinto])]
        if folgaram:
            avisos.append(
                "Preferência: folga no 5º dia útil "
                f"{_data_curta(quinto)}: {', '.join(folgaram)}."
            )

    if regras["pref_pico"] and dia_pico in DIAS_SEMANA:
        indice_pico = DIAS_SEMANA.index(dia_pico)
        for semana in semanas:
            dias_semana = [dia for dia in semana if dia in no_mes]
            dia_do_pico = next((dia for dia in dias_semana if dia.weekday() == indice_pico), None)
            if dia_do_pico is None or dia_do_pico in feriados_mes:
                continue
            if turno_pico not in detalhes[dia_do_pico]["turnos"]:
                continue
            no_turno = sum(1 for _, linha in grade_ok if linha[dia_do_pico] == turno_pico)
            no_pico = sum(1 for _, linha in grade_ok if linha[dia_do_pico] not in ("", "F", DSR, FERIAS, FOLGA_BANCO))
            if no_pico and no_turno == 0:
                avisos.append(
                    f"Preferência: {_data_curta(dia_do_pico)} é dia de pico e ninguém ficou em {turno_pico}."
                )

    if regras["pref_inicio"] and auditar_fechamento:
        for dia in datas:
            detalhe = detalhes[dia]
            if detalhe["horario"] is None or len(detalhe["turnos"]) < 2:
                continue
            turno_fechamento = detalhe["turnos"][-1]
            _, minimo = pisos(dia)
            presentes = sum(1 for _, linha in grade_ok if linha[dia] == turno_fechamento)
            if presentes > minimo:
                avisos.append(
                    f"Preferência: {_data_curta(dia)} fecha com {presentes} em {turno_fechamento}. "
                    f"O mínimo do fechamento é {minimo}."
                )

    if regras["pref_duas_folgas"]:
        pares = 0
        for _, linha in grade_ok:
            for dia, seguinte in zip(datas, datas[1:]):
                if _marcada_folga(linha[dia]) and _marcada_folga(linha[seguinte]):
                    pares += 1
        if pares and so_dias_uteis:
            notas.append(
                f"{pares} par(es) de sábado com domingo. Esta equipe folga os dois dias."
            )
        elif pares:
            notas.append(
                f"{pares} par(es) de duas folgas seguidas, inclusive sábado com domingo. "
                "A geração tenta reduzir isso."
            )

    return {"erros": erros, "avisos": avisos, "notas": notas}
