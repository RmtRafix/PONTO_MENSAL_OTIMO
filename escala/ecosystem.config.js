// Copiar a pasta escala/ (esta pasta) para a VPS.
// Ela é a raiz do Poetry: pyproject.toml, poetry.lock, .env e este arquivo.
//
// Na VPS, dentro desta pasta, uma vez:
//   poetry env use python3.13
//   poetry config virtualenvs.in-project true --local
//   poetry install
//   pm2 start ecosystem.config.js
//   pm2 save
//
// O --local grava poetry.toml só nessa cópia e o Poetry cria .venv aqui.
// Não rode esse config na máquina de teste.
// O .env fica nesta pasta. Na VPS, SERVIDOR_VPS=127.0.0.1 para o MySQL local.
// Se o poetry install parar no pyodbc, instale unixodbc-dev e rode de novo.
// O pyodbc só serve ao BASE_HORA.py; o app não importa esse módulo.

const pasta = __dirname;

module.exports = {
  apps: [
    {
      name: "escala-8510",
      cwd: pasta,
      script: pasta + "/.venv/bin/python",
      args: "-m streamlit run escala/teste.streamlit.py --server.enableCORS false --server.enableXsrfProtection false --server.fileWatcherType none --browser.gatherUsageStats false",
      interpreter: "none",
      watch: false,
      env: {
        STREAMLIT_SERVER_PORT: "8510",
        STREAMLIT_SERVER_ADDRESS: "127.0.0.1",
        STREAMLIT_SERVER_HEADLESS: "true",
      },
    },
    {
      name: "escala-8511",
      cwd: pasta,
      script: pasta + "/.venv/bin/python",
      args: "-m streamlit run escala/teste.streamlit.py --server.enableCORS false --server.enableXsrfProtection false --server.fileWatcherType none --browser.gatherUsageStats false",
      interpreter: "none",
      watch: false,
      env: {
        STREAMLIT_SERVER_PORT: "8511",
        STREAMLIT_SERVER_ADDRESS: "127.0.0.1",
        STREAMLIT_SERVER_HEADLESS: "true",
      },
    },
  ],
};
