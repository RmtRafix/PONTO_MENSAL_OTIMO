import json
import logging
import os
import re
import secrets
import socket
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


ENV = Path(__file__).resolve().parent.parent / ".env"
ARQUIVO_SQLITE = Path(__file__).resolve().parent / "dados" / "escalas.sqlite"
PORTA_MYSQL = 3306

_CAMPOS = (
    "codigo",
    "criado_em",
    "id_loja",
    "classificacao",
    "ano",
    "mes",
    "qtd_balconistas",
    "min_simultaneos",
    "min_simultaneos_domingo",
    "min_fechamento",
    "min_fechamento_domingo",
    "simultaneos",
    "simultaneos_domingo",
    "dia_pico",
    "turno_pico",
    "cargo",
    "qtd_domingo",
    "grade_json",
)
_INTEIROS = (
    "id_loja",
    "ano",
    "mes",
    "qtd_balconistas",
    "min_simultaneos",
    "min_simultaneos_domingo",
    "min_fechamento",
    "min_fechamento_domingo",
    "simultaneos",
    "simultaneos_domingo",
    "qtd_domingo",
)
_INSERT = text(
    "INSERT INTO escalas ("
    + ", ".join(_CAMPOS)
    + ") VALUES ("
    + ", ".join(f":{campo}" for campo in _CAMPOS)
    + ")"
)

_engine = None
_tunel = None
_trava = threading.Lock()


def _valor_env(nome):
    valor = os.getenv(nome)
    if valor is None:
        return None
    valor = valor.strip()
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in {"'", '"'}:
        valor = valor[1:-1]
    return valor.strip()


def _credenciais():
    load_dotenv(ENV, override=True)
    banco = _valor_env("BASE_DADOS_VPS") or "escala"
    if not re.fullmatch(r"[A-Za-z0-9_]+", banco):
        raise RuntimeError("BASE_DADOS_VPS precisa ser um nome simples de banco.")
    usuario = _valor_env("DB_USER")
    senha = _valor_env("DB_PASSWORD")
    if not usuario or not senha:
        raise RuntimeError("O .env precisa de DB_USER e DB_PASSWORD.")
    return {
        "host": _valor_env("SERVIDOR_VPS") or "127.0.0.1",
        "porta": PORTA_MYSQL,
        "user": usuario,
        "password": senha,
        "database": banco,
        "ssh_host": _valor_env("SSH_HOST"),
        "ssh_user": _valor_env("SSH_USER"),
        "ssh_password": _valor_env("SSH_PASSWORD"),
    }


def _ocultar(texto, credenciais):
    for senha in (credenciais["password"], credenciais["ssh_password"]):
        if not senha:
            continue
        texto = texto.replace(senha, "***").replace(quote_plus(senha), "***")
    return texto


def _porta_aberta(host, porta):
    try:
        with socket.create_connection((host, porta), timeout=1.5):
            return True
    except OSError:
        return False


def _abrir_tunel(credenciais):
    import paramiko
    from sshtunnel import SSHTunnelForwarder

    if not hasattr(paramiko, "DSSKey"):
        paramiko.DSSKey = paramiko.RSAKey
    logging.getLogger("sshtunnel").setLevel(logging.WARNING)
    logging.getLogger("paramiko").setLevel(logging.WARNING)
    tunel = SSHTunnelForwarder(
        (credenciais["ssh_host"], 22),
        ssh_username=credenciais["ssh_user"],
        ssh_password=credenciais["ssh_password"],
        remote_bind_address=(credenciais["host"], credenciais["porta"]),
        host_pkey_directories=[],
        allow_agent=False,
        set_keepalive=30,
    )
    tunel.start()
    return tunel


def _url(credenciais, host, porta, banco):
    destino = f"/{banco}" if banco else "/"
    return (
        f"mysql+pymysql://{quote_plus(credenciais['user'])}:{quote_plus(credenciais['password'])}"
        f"@{host}:{porta}{destino}?charset=utf8mb4"
    )


def _criar_banco(credenciais, host, porta):
    raiz = create_engine(
        _url(credenciais, host, porta, ""),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 15},
    )
    try:
        with raiz.begin() as conexao:
            conexao.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{credenciais['database']}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
    finally:
        raiz.dispose()


def _nomes(conexao, banco, tabela, coluna):
    linhas = conexao.execute(
        text(
            f"""
            SELECT {coluna} AS nome
            FROM information_schema.{tabela}
            WHERE TABLE_SCHEMA = :banco AND TABLE_NAME = 'escalas'
            """
        ),
        {"banco": banco},
    ).all()
    return {linha.nome.lower() for linha in linhas}


def _importar_sqlite(conexao):
    if not ARQUIVO_SQLITE.is_file():
        return 0
    if conexao.execute(text("SELECT COUNT(*) FROM escalas")).scalar():
        return 0
    origem = sqlite3.connect(ARQUIVO_SQLITE)
    origem.row_factory = sqlite3.Row
    try:
        if origem.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'escalas'"
        ).fetchone() is None:
            return 0
        colunas = {linha[1] for linha in origem.execute("PRAGMA table_info(escalas)")}
        linhas = origem.execute("SELECT * FROM escalas").fetchall()
    finally:
        origem.close()
    if not linhas:
        return 0
    for linha in linhas:
        dados = {}
        for campo in _CAMPOS:
            dados[campo] = linha[campo] if campo in colunas else None
        dados["criado_em"] = str(dados["criado_em"]).replace("T", " ").split(".")[0]
        dados["cargo"] = dados["cargo"] or "balconista"
        dados["dia_pico"] = dados["dia_pico"] or ""
        dados["turno_pico"] = dados["turno_pico"] or ""
        conexao.execute(_INSERT, dados)
    return len(linhas)


def _garantir_schema(motor, banco):
    with motor.begin() as conexao:
        conexao.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS escalas (
                    codigo VARCHAR(32) NOT NULL,
                    criado_em DATETIME NOT NULL,
                    id_loja INT NOT NULL,
                    classificacao VARCHAR(16) NOT NULL,
                    ano INT NOT NULL,
                    mes INT NOT NULL,
                    qtd_balconistas INT NOT NULL,
                    min_simultaneos INT NOT NULL,
                    min_simultaneos_domingo INT NULL,
                    min_fechamento INT NULL,
                    min_fechamento_domingo INT NULL,
                    simultaneos INT NULL,
                    simultaneos_domingo INT NULL,
                    dia_pico VARCHAR(64) NOT NULL,
                    turno_pico VARCHAR(64) NOT NULL,
                    cargo VARCHAR(32) NOT NULL DEFAULT 'balconista',
                    qtd_domingo INT NULL,
                    grade_json JSON NOT NULL,
                    PRIMARY KEY (codigo)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        colunas = _nomes(conexao, banco, "COLUMNS", "COLUMN_NAME")
        extras = {
            "min_fechamento": "INT NULL",
            "min_fechamento_domingo": "INT NULL",
            "simultaneos": "INT NULL",
            "simultaneos_domingo": "INT NULL",
            "cargo": "VARCHAR(32) NULL DEFAULT 'balconista'",
            "qtd_domingo": "INT NULL",
        }
        for nome, tipo in extras.items():
            if nome not in colunas:
                conexao.execute(text(f"ALTER TABLE escalas ADD COLUMN {nome} {tipo}"))
        indices = _nomes(conexao, banco, "STATISTICS", "INDEX_NAME")
        for nome, corpo in {
            "idx_escalas_loja": "(id_loja, ano, mes)",
            "idx_escalas_criado": "(criado_em)",
            "idx_escalas_vigente": "(id_loja, ano, mes, cargo)",
        }.items():
            if nome not in indices:
                conexao.execute(text(f"CREATE INDEX {nome} ON escalas {corpo}"))
        conexao.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INT NOT NULL AUTO_INCREMENT,
                    email VARCHAR(255) NOT NULL,
                    nome_usuario VARCHAR(120) NOT NULL,
                    filial_acesso JSON NOT NULL,
                    senha_hash VARCHAR(255) NOT NULL,
                    tipo VARCHAR(32) NOT NULL,
                    status VARCHAR(32) NOT NULL,
                    PRIMARY KEY (id),
                    UNIQUE KEY uq_usuarios_email (email),
                    CONSTRAINT chk_usuarios_filial_acesso CHECK (
                        JSON_TYPE(filial_acesso) = 'ARRAY'
                        AND JSON_LENGTH(filial_acesso) >= 1
                    )
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        return _importar_sqlite(conexao)


def _parar_tunel(tunel):
    if tunel is None:
        return
    try:
        tunel.stop()
    except Exception:
        pass


def engine():
    global _engine, _tunel
    if _engine is not None:
        return _engine
    with _trava:
        if _engine is not None:
            return _engine
        credenciais = _credenciais()
        tunel = None
        host = credenciais["host"]
        porta = credenciais["porta"]
        try:
            if not _porta_aberta(host, porta):
                if not credenciais["ssh_host"] or not credenciais["ssh_user"] or not credenciais["ssh_password"]:
                    raise RuntimeError(
                        f"O MySQL não respondeu em {host}:{porta} "
                        "e o túnel SSH não está configurado no .env."
                    )
                tunel = _abrir_tunel(credenciais)
                host = "127.0.0.1"
                porta = tunel.local_bind_port
            _criar_banco(credenciais, host, porta)
            motor = create_engine(
                _url(credenciais, host, porta, credenciais["database"]),
                pool_pre_ping=True,
                pool_recycle=3600,
                connect_args={"connect_timeout": 15},
            )
            with motor.connect() as conexao:
                conexao.execute(text("SELECT 1"))
        except Exception as erro:
            _parar_tunel(tunel)
            if isinstance(erro, RuntimeError) and credenciais["password"] not in str(erro):
                raise
            raise RuntimeError(
                "Não foi possível conectar ao MySQL da escala. "
                + _ocultar(f"{type(erro).__name__}: {erro}", credenciais)
            ) from None
        try:
            _garantir_schema(motor, credenciais["database"])
        except Exception:
            motor.dispose()
            _parar_tunel(tunel)
            raise
        _tunel = tunel
        _engine = motor
        return _engine


def _codigo(agora):
    return f"{agora.strftime('%d%m%Y')}-{secrets.randbelow(100_000_000):08d}"


def _opcional(valor):
    if valor is None or valor == "":
        return None
    return int(valor)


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


def _texto_data(valor):
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    return str(valor).replace("T", " ").split(".")[0]


def _texto_grade(valor):
    if isinstance(valor, (bytes, bytearray)):
        valor = valor.decode("utf-8")
    if not isinstance(valor, str):
        valor = json.dumps(valor, ensure_ascii=False)
    return valor


def _registro(linha):
    registro = dict(linha)
    for coluna in _INTEIROS:
        if registro.get(coluna) is not None:
            registro[coluna] = int(registro[coluna])
    registro["criado_em"] = _texto_data(registro["criado_em"])
    registro["grade"] = grade_de_json(_texto_grade(registro.pop("grade_json")))
    registro["cargo"] = registro.get("cargo") or "balconista"
    return registro


def _filtro_cargo(cargo):
    cargo = cargo or "balconista"
    if cargo == "balconista":
        return "(cargo = :cargo OR cargo IS NULL)", {"cargo": cargo}
    return "cargo = :cargo", {"cargo": cargo}


def salvar_escala(parametros, df_mes, agora=None):
    agora = agora or datetime.now().replace(microsecond=0)
    grade = json.dumps(_registros(df_mes), ensure_ascii=False)
    cargo = parametros.get("cargo") or "balconista"
    filtro_cargo, valores_cargo = _filtro_cargo(cargo)
    id_loja = int(parametros["id_loja"])
    ano = int(parametros["ano"])
    mes = int(parametros["mes"])
    chaves = {"id_loja": id_loja, "ano": ano, "mes": mes, **valores_cargo}
    valores = {
        "criado_em": agora.strftime("%Y-%m-%d %H:%M:%S"),
        "id_loja": id_loja,
        "classificacao": parametros["classificacao"],
        "ano": ano,
        "mes": mes,
        "qtd_balconistas": int(parametros["qtd_balconistas"]),
        "min_simultaneos": int(parametros["min_simultaneos"]),
        "min_simultaneos_domingo": _opcional(parametros["min_simultaneos_domingo"]),
        "min_fechamento": _opcional(parametros.get("min_fechamento", parametros["min_simultaneos"])),
        "min_fechamento_domingo": _opcional(parametros.get("min_fechamento_domingo")),
        "simultaneos": _opcional(parametros.get("simultaneos", 0)),
        "simultaneos_domingo": _opcional(parametros.get("simultaneos_domingo")),
        "dia_pico": parametros["dia_pico"] or "",
        "turno_pico": parametros["turno_pico"] or "",
        "cargo": cargo,
        "qtd_domingo": _opcional(parametros.get("qtd_domingo")),
        "grade_json": grade,
    }
    with engine().begin() as conexao:
        ja_havia = conexao.execute(
            text(
                f"""
                SELECT codigo FROM escalas
                WHERE id_loja = :id_loja AND ano = :ano AND mes = :mes AND {filtro_cargo}
                """
            ),
            chaves,
        ).first()
        conexao.execute(
            text(
                f"""
                DELETE FROM escalas
                WHERE id_loja = :id_loja AND ano = :ano AND mes = :mes AND {filtro_cargo}
                """
            ),
            chaves,
        )
        for _ in range(8):
            codigo = _codigo(agora)
            try:
                conexao.execute(text("SAVEPOINT codigo_escala"))
                conexao.execute(_INSERT, {"codigo": codigo, **valores})
                conexao.execute(text("RELEASE SAVEPOINT codigo_escala"))
                return codigo, ja_havia is not None
            except IntegrityError:
                conexao.execute(text("ROLLBACK TO SAVEPOINT codigo_escala"))
                continue
    raise RuntimeError("Não foi possível gerar um código único para a escala.")


def _clausulas(id_loja, ano, mes, codigo, criado_de, criado_ate, cargo):
    filtros = []
    valores = {}
    if id_loja is not None:
        filtros.append("id_loja = :id_loja")
        valores["id_loja"] = int(id_loja)
    if ano is not None:
        filtros.append("ano = :ano")
        valores["ano"] = int(ano)
    if mes is not None:
        filtros.append("mes = :mes")
        valores["mes"] = int(mes)
    if codigo:
        filtros.append("codigo LIKE :codigo")
        valores["codigo"] = f"%{codigo.strip()}%"
    if criado_de is not None:
        filtros.append("DATE(criado_em) >= :criado_de")
        valores["criado_de"] = criado_de.isoformat()
    if criado_ate is not None:
        filtros.append("DATE(criado_em) <= :criado_ate")
        valores["criado_ate"] = criado_ate.isoformat()
    if cargo:
        filtro_cargo, valores_cargo = _filtro_cargo(cargo)
        filtros.append(filtro_cargo)
        valores.update(valores_cargo)
    onde = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    return onde, valores


def listar_escalas(id_loja=None, ano=None, mes=None, codigo=None, criado_de=None, criado_ate=None, cargo=None):
    onde, valores = _clausulas(id_loja, ano, mes, codigo, criado_de, criado_ate, cargo)
    with engine().connect() as conexao:
        linhas = conexao.execute(
            text(
                f"""
                SELECT codigo, criado_em, id_loja, classificacao, ano, mes,
                       qtd_balconistas, min_simultaneos, min_simultaneos_domingo,
                       dia_pico, turno_pico, cargo
                FROM escalas
                {onde}
                ORDER BY criado_em DESC, codigo DESC
                """
            ),
            valores,
        ).mappings().all()
    registros = []
    for linha in linhas:
        registro = dict(linha)
        registro["criado_em"] = _texto_data(registro["criado_em"])
        registros.append(registro)
    return pd.DataFrame(registros)


def obter_escala_vigente(id_loja, ano, mes, cargo):
    filtro_cargo, valores = _filtro_cargo(cargo)
    valores.update({"id_loja": int(id_loja), "ano": int(ano), "mes": int(mes)})
    with engine().connect() as conexao:
        linha = conexao.execute(
            text(
                f"""
                SELECT * FROM escalas
                WHERE id_loja = :id_loja AND ano = :ano AND mes = :mes AND {filtro_cargo}
                ORDER BY criado_em DESC, codigo DESC
                LIMIT 1
                """
            ),
            valores,
        ).mappings().first()
    if linha is None:
        return None
    return _registro(linha)


def obter_escala(codigo):
    with engine().connect() as conexao:
        linha = conexao.execute(
            text("SELECT * FROM escalas WHERE codigo = :codigo"),
            {"codigo": codigo},
        ).mappings().first()
    if linha is None:
        return None
    return _registro(linha)
