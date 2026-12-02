import json
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd


PASTA = Path(__file__).resolve().parent / "dados"
ARQUIVO = PASTA / "escalas.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS escalas (
    codigo TEXT PRIMARY KEY,
    criado_em TEXT NOT NULL,
    id_loja INTEGER NOT NULL,
    classificacao TEXT NOT NULL,
    ano INTEGER NOT NULL,
    mes INTEGER NOT NULL,
    qtd_balconistas INTEGER NOT NULL,
    min_simultaneos INTEGER NOT NULL,
    min_simultaneos_domingo INTEGER,
    dia_pico TEXT NOT NULL,
    turno_pico TEXT NOT NULL,
    cargo TEXT NOT NULL DEFAULT 'balconista',
    qtd_domingo INTEGER,
    grade_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_escalas_loja ON escalas (id_loja, ano, mes);
CREATE INDEX IF NOT EXISTS idx_escalas_criado ON escalas (criado_em);
"""


def caminho_banco():
    return ARQUIVO


def conectar():
    PASTA.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(ARQUIVO)
    conexao.row_factory = sqlite3.Row
    conexao.executescript(_SCHEMA)
    colunas = {linha[1] for linha in conexao.execute("PRAGMA table_info(escalas)")}
    if "min_fechamento" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN min_fechamento INTEGER")
    if "min_fechamento_domingo" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN min_fechamento_domingo INTEGER")
    if "simultaneos" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN simultaneos INTEGER")
    if "simultaneos_domingo" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN simultaneos_domingo INTEGER")
    if "cargo" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN cargo TEXT DEFAULT 'balconista'")
    if "qtd_domingo" not in colunas:
        conexao.execute("ALTER TABLE escalas ADD COLUMN qtd_domingo INTEGER")
    conexao.execute(
        "CREATE INDEX IF NOT EXISTS idx_escalas_vigente ON escalas (id_loja, ano, mes, cargo)"
    )
    return conexao


def _codigo(agora):
    return f"{agora.strftime('%d%m%Y')}-{secrets.randbelow(100_000_000):08d}"


def _registros(df_mes):
    dias = sorted(
        (coluna for coluna in df_mes.columns if coluna != "Balconista"),
        key=lambda coluna: int(coluna),
    )
    ordem = ["Balconista", *dias]
    return df_mes[ordem].to_dict(orient="records")


def grade_de_json(texto):
    df_mes = pd.DataFrame(json.loads(texto))
    dias = sorted(
        (coluna for coluna in df_mes.columns if coluna != "Balconista"),
        key=lambda coluna: int(coluna),
    )
    return df_mes[["Balconista", *dias]]


def _filtro_cargo(cargo):
    cargo = cargo or "balconista"
    if cargo == "balconista":
        return "(cargo = ? OR cargo IS NULL)", [cargo]
    return "cargo = ?", [cargo]


def salvar_escala(parametros, df_mes, agora=None):
    agora = agora or datetime.now().replace(microsecond=0)
    grade = json.dumps(_registros(df_mes), ensure_ascii=False)
    cargo = parametros.get("cargo") or "balconista"
    filtro_cargo, valores_cargo = _filtro_cargo(cargo)
    id_loja = int(parametros["id_loja"])
    ano = int(parametros["ano"])
    mes = int(parametros["mes"])
    valores = (
        agora.isoformat(sep=" "),
        id_loja,
        parametros["classificacao"],
        ano,
        mes,
        int(parametros["qtd_balconistas"]),
        int(parametros["min_simultaneos"]),
        parametros["min_simultaneos_domingo"],
        parametros.get("min_fechamento", parametros["min_simultaneos"]),
        parametros.get("min_fechamento_domingo"),
        parametros.get("simultaneos", 0),
        parametros.get("simultaneos_domingo"),
        parametros["dia_pico"],
        parametros["turno_pico"],
        cargo,
        parametros.get("qtd_domingo"),
        grade,
    )
    with conectar() as conexao:
        ja_havia = conexao.execute(
            f"""
            SELECT codigo FROM escalas
            WHERE id_loja = ? AND ano = ? AND mes = ? AND {filtro_cargo}
            """,
            (id_loja, ano, mes, *valores_cargo),
        ).fetchone()
        conexao.execute(
            f"""
            DELETE FROM escalas
            WHERE id_loja = ? AND ano = ? AND mes = ? AND {filtro_cargo}
            """,
            (id_loja, ano, mes, *valores_cargo),
        )
        for _ in range(8):
            codigo = _codigo(agora)
            try:
                conexao.execute("SAVEPOINT codigo_escala")
                conexao.execute(
                    """
                    INSERT INTO escalas (
                        codigo, criado_em, id_loja, classificacao, ano, mes,
                        qtd_balconistas, min_simultaneos, min_simultaneos_domingo,
                        min_fechamento, min_fechamento_domingo,
                        simultaneos, simultaneos_domingo,
                        dia_pico, turno_pico, cargo, qtd_domingo, grade_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (codigo, *valores),
                )
                conexao.execute("RELEASE SAVEPOINT codigo_escala")
                return codigo, ja_havia is not None
            except sqlite3.IntegrityError:
                conexao.execute("ROLLBACK TO SAVEPOINT codigo_escala")
                continue
    raise RuntimeError("Não foi possível gerar um código único para a escala.")


def _clausulas(id_loja, ano, mes, codigo, criado_de, criado_ate, cargo):
    filtros = []
    valores = []
    if id_loja is not None:
        filtros.append("id_loja = ?")
        valores.append(int(id_loja))
    if ano is not None:
        filtros.append("ano = ?")
        valores.append(int(ano))
    if mes is not None:
        filtros.append("mes = ?")
        valores.append(int(mes))
    if codigo:
        filtros.append("codigo LIKE ?")
        valores.append(f"%{codigo.strip()}%")
    if criado_de is not None:
        filtros.append("date(criado_em) >= ?")
        valores.append(criado_de.isoformat())
    if criado_ate is not None:
        filtros.append("date(criado_em) <= ?")
        valores.append(criado_ate.isoformat())
    if cargo:
        if cargo == "balconista":
            filtros.append("(cargo = ? OR cargo IS NULL)")
            valores.append(cargo)
        else:
            filtros.append("cargo = ?")
            valores.append(cargo)
    onde = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    return onde, valores


def listar_escalas(id_loja=None, ano=None, mes=None, codigo=None, criado_de=None, criado_ate=None, cargo=None):
    onde, valores = _clausulas(id_loja, ano, mes, codigo, criado_de, criado_ate, cargo)
    with conectar() as conexao:
        linhas = conexao.execute(
            f"""
            SELECT codigo, criado_em, id_loja, classificacao, ano, mes,
                   qtd_balconistas, min_simultaneos, min_simultaneos_domingo,
                   dia_pico, turno_pico, cargo
            FROM escalas
            {onde}
            ORDER BY criado_em DESC, codigo DESC
            """,
            valores,
        ).fetchall()
    return pd.DataFrame([dict(linha) for linha in linhas])


def obter_escala_vigente(id_loja, ano, mes, cargo):
    filtro_cargo, valores_cargo = _filtro_cargo(cargo)
    with conectar() as conexao:
        linha = conexao.execute(
            f"""
            SELECT * FROM escalas
            WHERE id_loja = ? AND ano = ? AND mes = ? AND {filtro_cargo}
            ORDER BY criado_em DESC, codigo DESC
            LIMIT 1
            """,
            (int(id_loja), int(ano), int(mes), *valores_cargo),
        ).fetchone()
    if linha is None:
        return None
    registro = dict(linha)
    registro["grade"] = grade_de_json(registro.pop("grade_json"))
    return registro


def obter_escala(codigo):
    with conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM escalas WHERE codigo = ?",
            (codigo,),
        ).fetchone()
    if linha is None:
        return None
    registro = dict(linha)
    registro["grade"] = grade_de_json(registro.pop("grade_json"))
    return registro
