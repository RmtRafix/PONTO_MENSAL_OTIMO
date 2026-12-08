import streamlit as st


def usuario_logado():
    return st.session_state.get("usuario_logado")


def filiais_permitidas():
    usuario = usuario_logado()
    if not usuario:
        return []
    return [int(filial) for filial in usuario["filial_acesso"]]


def pode_filial(id_loja):
    return int(id_loja) in set(filiais_permitidas())


def eh_admin():
    usuario = usuario_logado()
    return bool(usuario) and usuario.get("tipo") == "ADMIN"
