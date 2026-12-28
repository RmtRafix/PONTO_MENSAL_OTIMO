from pathlib import Path

import streamlit as st

from acesso import eh_admin, usuario_logado
from banco import autenticar, trocar_propria_senha


LOGO_DROGA_CLARA = Path(__file__).resolve().parent / "assets" / "logo_completo.png"

st.set_page_config(page_title="Escala 5x2 · DrogaClara", layout="wide")

st.markdown(
    """
    <style>
    header[data-testid="stHeader"] {
        background: #173989;
        border-bottom: 1px solid #112b67;
    }
    header[data-testid="stHeader"] a,
    header[data-testid="stHeader"] button,
    header[data-testid="stHeader"] span,
    header[data-testid="stHeader"] p {
        color: #ffffff;
    }
    header[data-testid="stHeader"] a[aria-current="page"] {
        background: #112b67;
        border-radius: 8px;
    }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-gerar_mensal"]) {
        background: #173989;
        border-radius: 10px;
        padding: 8px;
        align-items: center;
    }
    [class*="st-key-gerar_mensal"] button,
    [class*="st-key-salvar_mensal"] button,
    [class*="st-key-exportar_mensal"] button,
    [class*="st-key-validar_mensal"] button {
        background: #ffffff;
        color: #173989;
        border: 1px solid transparent;
        font-weight: 600;
    }
    [class*="st-key-salvar_mensal"] button:disabled,
    [class*="st-key-exportar_mensal"] button:disabled,
    [class*="st-key-validar_mensal"] button:disabled {
        background: rgba(255, 255, 255, 0.35);
        color: rgba(255, 255, 255, 0.9);
    }
    body:has([class*="st-key-cartao_login"]) [data-testid="stMain"] .block-container {
        max-width: 440px;
        padding-top: 8vh;
    }
    [class*="st-key-cartao_login"] {
        background: #ffffff;
        border: 1px solid #E4E4E7;
        border-radius: 16px;
        padding: 1.75rem 1.75rem 0.35rem;
        box-shadow: 0 18px 44px rgba(23, 57, 137, 0.12);
    }
    [class*="st-key-cartao_login"] [data-testid="stImage"] {
        display: flex;
        justify-content: center;
    }
    [class*="st-key-cartao_login"] [data-testid="stImage"] img {
        width: 200px;
    }
    [class*="st-key-cartao_login"] h3 {
        text-align: center;
        margin-bottom: 0.15rem;
    }
    [class*="st-key-cartao_login"] [data-testid="stCaptionContainer"] {
        text-align: center;
    }
    [class*="st-key-cartao_login"] [class*="stForm"] {
        border: none;
        background: transparent;
        padding: 0;
    }
    [class*="st-key-cartao_login"] [class*="st-key-FormSubmitter"],
    [class*="st-key-cartao_login"] [data-testid="stFormSubmitButton"] {
        width: 100%;
    }
    [class*="st-key-cartao_login"] [data-testid="stFormSubmitButton"] button {
        width: 100%;
        background: #173989;
        color: #ffffff;
        border: 1px solid #173989;
        font-weight: 600;
    }
    [class*="st-key-cartao_login"] [data-testid="stFormSubmitButton"] button:hover {
        background: #112b67;
        color: #ffffff;
        border-color: #112b67;
    }
    [class*="st-key-abrir_trocar_senha"] button,
    [class*="st-key-sair_sessao"] button {
        background: #ffffff;
        color: #173989;
        border: 1px solid #173989;
        min-height: 2.2rem;
        padding: 0.15rem 1.1rem;
        font-weight: 600;
    }
    [class*="st-key-abrir_trocar_senha"] button:hover,
    [class*="st-key-sair_sessao"] button:hover {
        background: #173989;
        color: #ffffff;
        border-color: #173989;
    }
    [data-testid="stDialog"] [data-testid="stForm"] {
        border: none;
        background: transparent;
        padding: 0;
        box-shadow: none;
    }
    [data-testid="stDialog"] [data-testid="stFormSubmitButton"] {
        width: 100%;
    }
    [data-testid="stDialog"] [data-testid="stFormSubmitButton"] button {
        width: 100%;
        background: #173989;
        color: #ffffff;
        border: 1px solid #173989;
        font-weight: 600;
    }
    [data-testid="stDialog"] [data-testid="stFormSubmitButton"] button:hover {
        background: #112b67;
        color: #ffffff;
        border-color: #112b67;
    }
    [class*="st-key-faixa_sessao"] {
        margin-bottom: 0.15rem;
    }
    .quem-entrou {
        margin: 0;
        display: flex;
        flex-direction: column;
        line-height: 1.25;
        color: #0F1C3F;
    }
    .quem-entrou span {
        color: #5B6782;
        font-size: 0.85rem;
        letter-spacing: 0.04em;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

def _limpar_escala_da_sessao():
    for chave in list(st.session_state):
        if (
            chave.startswith("escala_")
            or chave.startswith("diagnostico_")
            or chave.startswith("hist_")
        ):
            del st.session_state[chave]


def _tela_login():
    with st.container(key="cartao_login"):
        st.image(LOGO_DROGA_CLARA, width=200)
        st.markdown("### Entrar")
        st.caption("Email em minúsculas e a senha do cadastro.")
        with st.form("login"):
            email = st.text_input("Email", placeholder="nome@drogaclara.com")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button("Entrar", type="primary")
        if entrar:
            try:
                st.session_state["usuario_logado"] = autenticar(email, senha)
                _limpar_escala_da_sessao()
                st.rerun()
            except ValueError as erro:
                st.error(str(erro))


@st.dialog("Trocar senha", icon=":material/key:")
def _dialogo_trocar_senha():
    pessoa = usuario_logado()
    if not pessoa or not pessoa.get("id"):
        st.error("Entre de novo para trocar a senha.")
        return
    st.caption(f"{pessoa['email']}. A nova senha vale no próximo acesso.")
    with st.form("form_trocar_senha"):
        atual = st.text_input("Senha atual", type="password")
        nova = st.text_input(
            "Nova senha",
            type="password",
            help="Pelo menos 6 caracteres.",
        )
        confirma = st.text_input("Confirmar nova senha", type="password")
        enviar = st.form_submit_button("Salvar nova senha", type="primary", width="stretch")
    if not enviar:
        return
    if nova != confirma:
        st.error("A confirmação da senha não confere.")
        return
    try:
        trocar_propria_senha(pessoa["id"], atual, nova)
    except ValueError as erro:
        st.error(str(erro))
        return
    st.session_state["senha_aviso"] = "Senha alterada."
    st.rerun()


if usuario_logado() is None:
    _tela_login()
    st.stop()

paginas = [
    st.Page(
        "app_pages/mensal.py",
        title="Escala mensal",
        icon=":material/calendar_month:",
        default=True,
        help=(
            "Gera o mês por cargo: balconista, fiscal, líder, farmacêutico, operador, faxineira e repositor."
        ),
    ),
    st.Page(
        "app_pages/referencia.py",
        title="Referência de vendas",
        icon=":material/monitoring:",
        help=(
            "Curva de vendas, funcionários e carga. "
            "Um gráfico para dias úteis e outro para o fim de semana."
        ),
    ),
    st.Page(
        "app_pages/historico.py",
        title="Histórico",
        icon=":material/inventory_2:",
        help=(
            "Escalas já gravadas, com código, filial e competência. "
            "Filtre, abra a grade e edite a escala salva."
        ),
    ),
]
if eh_admin():
    paginas.append(
        st.Page(
            "app_pages/usuarios.py",
            title="Usuários",
            icon=":material/group:",
            help="Cria e edita quem acessa o sistema, com tipo e filiais.",
        )
    )

pagina = st.navigation(paginas, position="top")

aviso_senha = st.session_state.pop("senha_aviso", None)
if aviso_senha:
    st.toast(aviso_senha)

logado = usuario_logado()
with st.container(key="faixa_sessao"):
    marca, texto, acoes = st.columns([1.15, 4.2, 2.5], vertical_alignment="center")
    marca.image(LOGO_DROGA_CLARA, width=156)
    texto.markdown(
        f"<p class='quem-entrou'><strong>{logado['nome_usuario']}</strong>"
        f"<span>{logado['tipo']}</span></p>",
        unsafe_allow_html=True,
    )
    with acoes:
        with st.container(
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            gap="small",
        ):
            if st.button(
                "Trocar senha",
                key="abrir_trocar_senha",
                icon=":material/key:",
                help="Altera a senha deste acesso.",
            ):
                _dialogo_trocar_senha()
            if st.button("Sair", key="sair_sessao"):
                st.session_state.pop("usuario_logado", None)
                _limpar_escala_da_sessao()
                st.rerun()
st.title(pagina.title, icon=pagina.icon)
pagina.run()
