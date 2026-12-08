from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
import streamlit as st
import pandas as pd
import bcrypt


class ReadEditDB:
    def __init__(self, engine):
        self.engine = engine

    @st.dialog("Alterar senha")
    def mudar_senha(self):
        email = st.text_input("Email: ", type="email")
        nova_senha = st.text_input("Nova Senha: ", type="password")

        if email and nova_senha:
            nova_senha_bytes = nova_senha.encode("utf-8")
            salt = bcrypt.gensalt()
            senha_hash = bcrypt.hashpw(nova_senha_bytes, salt)

            if st.button("Alterar senha", icon=":material/key:", type="primary"):
                query = text("""
                UPDATE contagem_loja.USERS
                SET PASSWORD = :nova_senha
                WHERE EMAIL = :email
                """)
                try:
                    with self.engine.begin() as conn:
                        conn.execute(query, {
                            "nova_senha": senha_hash,
                            "email": email})
                    st.toast("Senha ajustada com Sucesso!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao trocar a senha: {e}")

    def last_codlist(self, database, table, key_id_column):
        query = f"""
        SELECT DISTINCT MAX({key_id_column}) AS "KEY_ID"
        FROM {database}.{table}
        """
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            lastcodlist = df['KEY_ID'].item()
            return lastcodlist
        except Exception as e:
            st.error(f"Erro na hora de gerar o código único da lista: {e}")
            return None

    def listas_read(self, database, table):
        query = f"""
        SELECT *
        FROM {database}.{table}
        """
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            df['NOME_LISTA_COMPLETO'] = df['CODIGO_LISTA'].astype(str) + "-" + df['NOME_LISTA'].astype(str)
            return df
        except Exception as e:
            st.error(f"Erro na hora de ler as listas: {e}")
            return None

    def listas_read_geral(self, database: str, table: str, filter: dict):
        coluna = list(filter.keys())[0]
        filtro = filter[coluna]
        query = f"""
        SELECT *
        FROM {database}.{table}
        WHERE {coluna} in ({filtro})
        """
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            return df
        except Exception as e:
            st.error(f"Erro na hora de ler os dados: {e}")
            return None

    def listas_read_geral_dash(self, database: str, table: str):
        query = f"""
        SELECT *
        FROM {database}.{table}
        """
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            return df
        except Exception as e:
            st.error(f"Erro na hora de ler os dados: {e}")
            return None
        
    @st.dialog("⚠️ Existem divergencias: ")
    def ok_to_upload_loja ():
        st.write("Existem divergencias na contagem ou valores não preenchidos, deseja realmente enviar a contagem ?")
        st.write("Valores não preenchidos serão considerados 0")
        if st.button("Sim", type="primary"):
            st.session_state.ok_to_upload_loja = "sim"
            st.rerun()
        elif st.button("Não"):
            st.session_state.ok_to_upload_loja = "nao"
            st.rerun()
    
    @st.dialog("⚠️ Existem divergencias: ")
    def ok_to_upload_farma ():
        st.write("Existem divergencias na contagem ou valores não preenchidos, deseja realmente enviar a contagem ?")
        st.write("Valores não preenchidos serão considerados 0")
        if st.button("Sim", type="primary"):
            st.session_state.ok_to_upload_farma = "sim"
            st.rerun()
        elif st.button("Não"):
            st.session_state.ok_to_upload_farma = "nao"
            st.rerun()
            
    def upload_msql_df(self, 
                       df, 
                       table, 
                       database):
        try:
            if not df.empty:
                st.toast(f"Iniciando importação de {table}")
                with self.engine.begin() as conn:
                    df.to_sql(
                        name=f'{table}',
                        schema=f'{database}',
                        con=conn,
                        if_exists='append',
                        index=False
                    )
                st.toast(f"✅ Importado com sucesso")
        except IntegrityError as e:
            st.error(f"Erro na importação da lista: {e.orig}")
        except Exception as e:
            st.error(f"Erro inesperado na importação para o banco de dados: {e}")

    def update_msql_df_status(self, df, table, database):
        try:
            if not df.empty:
                st.toast(f"Iniciando atualização de {table}")
                update_query = text(f"""
                    UPDATE {database}.{table}
                    SET STATUS = :STATUS
                    WHERE SKU = :SKU AND COD_UNIQ_CONT = :COD_UNIQ_CONT
                """)
                
                data_to_update = df[['STATUS', 'SKU', 'COD_UNIQ_CONT']].to_dict(orient='records')
                
                with self.engine.begin() as conn:
                    conn.execute(update_query, data_to_update)
                    
                st.toast(f"✅ Atualizado com sucesso")
                
        except IntegrityError as e:
            st.error(f"Erro de integridade na atualização: {e.orig}")
        except KeyError as e:
            st.error(f"Erro: As colunas necessárias não foram encontradas no DataFrame. {e}")
        except Exception as e:
            st.error(f"Erro inesperado na atualização do banco de dados: {e}")
            
    def codigo_padrao_read(self, database, table):
        query = f"""
            SELECT
                CONT_INDEX,
                CODIGO_LISTA
            FROM {database}.{table}
            ORDER BY CONT_INDEX DESC
            LIMIT 1;
        """
        try:
            with self.engine.connect() as conn:
                df = pd.read_sql(query, conn)
            if df.empty:
                return None
            return df['CODIGO_LISTA'].iloc[0]
        except Exception as e:
            st.error(f"Erro na hora de ler o código padrão: {e}")
            return None

    def padrao_contagem(self, cod_list, origem):
        try:
            if origem == "farma":
                query_insert = text("INSERT INTO contagem_loja.PADRAO_FARMA_CONT (CODIGO_LISTA) VALUES (:codigo)")
                with self.engine.begin() as conn:
                    conn.execute(query_insert, {"codigo": cod_list})
                st.toast("✅ Padrão salvo com sucesso!")

            if origem == "loja":
                query_insert = text("INSERT INTO contagem_loja.PADRAO_LOJA_CONT (CODIGO_LISTA) VALUES (:codigo)")
                with self.engine.begin() as conn:
                    conn.execute(query_insert, {"codigo": cod_list})
                st.toast("✅ Padrão salvo com sucesso!")

        except Exception as e:
            st.error(f"Erro no lançamento da tabela padrão: {e}")
