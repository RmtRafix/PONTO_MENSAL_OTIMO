import pandas as pd
import streamlit as st

from acesso import eh_admin
from banco import (
    STATUS_USUARIO,
    TIPOS_USUARIO,
    atualizar_usuario,
    criar_usuario,
    listar_usuarios,
    obter_usuario,
)
from painel import ID_LOJA_CLASS


def _rotulo_filial(filial):
    classe = ID_LOJA_CLASS.get(filial)
    if classe:
        return f"{filial} · {classe}"
    return str(filial)


def _filiais_texto(filiais):
    return ", ".join(_rotulo_filial(filial) for filial in filiais)


if not eh_admin():
    st.error("Só ADMIN acessa o cadastro de usuários.")
    st.stop()

# st.caption(
#     "Quem entra no sistema. O tipo é GERENTE, SUPERVISOR ou ADMIN. "
#     "A filial de acesso aceita uma loja ou várias. A senha é gravada só como hash."
# )

aviso = st.session_state.pop("usuarios_aviso", None)

usuarios = listar_usuarios()
if usuarios:
    visao = pd.DataFrame(
        [
            {
                "Nome": usuario["nome_usuario"],
                "Email": usuario["email"],
                "Tipo": usuario["tipo"],
                "Status": usuario["status"],
                "Tentativas": usuario.get("tentativas_falhas", 0),
                "Filiais": _filiais_texto(usuario["filial_acesso"]),
            }
            for usuario in usuarios
        ]
    )
    st.dataframe(visao, width="stretch", hide_index=True, alt="Usuários cadastrados")
else:
    st.info("Nenhum usuário cadastrado.")

rotulos = {
    usuario["id"]: f"{usuario['nome_usuario']} · {usuario['email']}"
    for usuario in usuarios
}
escolha = st.selectbox(
    "Usuário",
    ["novo", *rotulos],
    format_func=lambda valor: "Novo usuário" if valor == "novo" else rotulos[valor],
    key="usuario_aberto",
)
atual = None if escolha == "novo" else obter_usuario(escolha)
if escolha != "novo" and atual is None:
    st.error("Esse usuário não está mais cadastrado.")
    st.stop()

if aviso:
    st.success(aviso)
    st.toast(aviso)

ciclo = st.session_state.get("usuarios_ciclo", 0)
chave = f"novo_{ciclo}" if atual is None else atual["id"]
opcoes_filial = sorted(set(ID_LOJA_CLASS) | set(atual["filial_acesso"] if atual else ()))
with st.form(f"form_usuario_{chave}"):
    coluna_email, coluna_nome = st.columns(2)
    email = coluna_email.text_input(
        "Email",
        value="" if atual is None else atual["email"],
        key=f"usr_email_{chave}",
    )
    nome = coluna_nome.text_input(
        "Nome",
        value="" if atual is None else atual["nome_usuario"],
        key=f"usr_nome_{chave}",
    )
    filiais = st.multiselect(
        "Filiais de acesso",
        opcoes_filial,
        default=[] if atual is None else [filial for filial in atual["filial_acesso"] if filial in opcoes_filial],
        format_func=_rotulo_filial,
        key=f"usr_filiais_{chave}",
        help="Uma filial ou várias.",
    )
    coluna_tipo, coluna_status = st.columns(2)
    tipo = coluna_tipo.selectbox(
        "Tipo",
        TIPOS_USUARIO,
        index=0 if atual is None else TIPOS_USUARIO.index(atual["tipo"]),
        key=f"usr_tipo_{chave}",
    )
    status = coluna_status.selectbox(
        "Status",
        STATUS_USUARIO,
        index=0 if atual is None else STATUS_USUARIO.index(atual["status"]),
        key=f"usr_status_{chave}",
    )
    coluna_senha, coluna_confirma = st.columns(2)
    senha = coluna_senha.text_input(
        "Senha",
        type="password",
        key=f"usr_senha_{chave}",
        help="Na edição, deixe em branco para manter a senha atual.",
    )
    confirma = coluna_confirma.text_input(
        "Confirmar senha",
        type="password",
        key=f"usr_confirma_{chave}",
    )
    salvar = st.form_submit_button("Salvar usuário", type="primary")

if salvar:
    if senha != confirma:
        st.error("A confirmação da senha não confere.")
    else:
        try:
            if atual is None:
                criar_usuario(email, nome, filiais, senha, tipo, status)
                st.session_state["usuarios_aviso"] = f"{nome.strip()} cadastrado."
                st.session_state["usuarios_ciclo"] = ciclo + 1
            else:
                atualizar_usuario(atual["id"], email, nome, filiais, tipo, status, senha or None)
                st.session_state["usuarios_aviso"] = f"{nome.strip()} atualizado."
            st.rerun()
        except ValueError as erro:
            st.error(str(erro))
