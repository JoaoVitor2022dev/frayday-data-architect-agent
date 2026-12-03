# ⚡ Frayday | Arquiteto de Dados & Documentador de Regras de Negócio

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google_GenAI_SDK-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Polars](https://img.shields.io/badge/Polars_Lazy_API-CD792C?style=for-the-badge&logo=polars&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

O **Frayday** é um agente local de Engenharia de Dados construído com **Python**, **Streamlit** e **Google GenAI SDK**. Ele atua em duas frentes distintas no ciclo de vida de pipelines ETL/ELT:

1. **Copiloto Técnico & Guardião de Arquitetura (Dia a Dia):** Acompanha o desenvolvimento desde o primeiro script (`extract.py`), auditando Programação Orientada a Objetos (POO), Princípio da Responsabilidade Única (SRP), otimização de planos de execução com **Polars Lazy API**, segurança de credenciais (`.env`) e geração automática de testes unitários em memória com **`pytest`**.
2. **Gerador de Documentação Funcional em PDF (Pós-Validação):** Após o pipeline ser validado, lê o fluxo completo na ordem natural de execução (`Extract -> Transform -> Load`), traduz o processo para linguagem clara de negócio (sem sintaxe de código) e exporta um PDF oficial organizado automaticamente em subpastas por projeto.

---

## 🏗️ Arquitetura e Funcionalidades

### 🛠️ Aba 1: Copiloto & Revisor de Código
* **Leitura Contextual de Diretório:** Varre recursivamente o projeto em foco (`.py`, `.sql`, `.gitignore`, `.env.example`), ignorando ambientes virtuais, caches e diretórios de saída.
* **Memória Cross-Project (Workspace Global):** Indexa opcionalmente a pasta raiz de projetos (com proteção de limite de tokens) para identificar métodos já criados em outros ETLs e sugerir reaproveitamento.
* **Ações Rápidas de Auditoria:**
  * 🔍 **Auditar POO & SRP:** Identifica classes inchadas e métodos com múltiplas responsabilidades, propondo a quebra em métodos privados coesos.
  * ⚡ **Desempenho & Lazy API:** Detecta uso indevido de Pandas, loops linha a linha ou chamadas `.collect()` precoces que quebram a otimização do Polars `LazyFrame`.
  * 🧪 **Gerar Testes (`pytest`):** Cria suítes de testes unitários com dados sintéticos em memória (`pl.LazyFrame`), cobrindo casos normais e de borda (nulos, duplicidades e filtros de data) sem depender de arquivos físicos ou bancos reais.
  * 🔐 **Segurança & `.env`:** Audita senhas, tokens, IPs e strings de conexão hardcoded, verifica o uso de `load_dotenv(override=True)` e confere a proteção do `.gitignore`.

### 📄 Aba 2: Gerador de Regras de Negócio em PDF
* **Ordenação Automática de Fluxo:** Identifica e ordena os scripts na sequência lógica de execução (`Extract -> Transform -> Consolidate -> Load → Main`).
* **Tradução Funcional:** Gera documentação estruturada em *Visão Geral*, *Etapa 1 (Origem e Extração)*, *Etapa 2 (Regras de Negócio e Tratativas)* e *Etapa 3 (Destino e Carga no Data Warehouse)*.
* **Organização Dinâmica de Saída:** Cria automaticamente uma subpasta com o nome do ETL dentro do diretório configurado em `DIR_SAIDA_PDF`, salvando versões versionadas por data e hora (`Regras_Negocio_<projeto>_<AAAAMMDD_HHMM>.pdf`).

### 🔄 Resiliência de Modelos
* Implementa fallback automático entre `gemini-2.5-flash`, `gemini-flash-lite-latest` e `gemini-2.0-flash` com retentativa rápida para contornar indisponibilidades momentâneas (`503 UNAVAILABLE` ou `404`).

---

## 📂 Estrutura do Projeto

```text
Sexta_feira_agent/
└── agent/
    ├── app_agente.py        # Aplicação principal Streamlit + lógica do agente Frayday
    ├── requirements.txt     # Dependências do ambiente virtual
    ├── .env                 # Variáveis de ambiente locais (ignorado pelo Git)
    ├── .gitignore           # Proteção de segredos, venv e caches
    └── pdf/                 # Diretório base de saída dos PDFs (configurável via .env)
        └── <nome_do_etl>/
            └── Regras_Negocio_<nome_do_etl>_<timestamp>.pdf
```

---

## ⚙️ Instalação e Configuração

### 1. Clone o repositório e crie o ambiente virtual
```bash
git clone <url-do-seu-repositorio>
cd Sexta_feira_agent/agent

python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux/macOS:
source venv/bin/activate
```

### 2. Instale as dependências
```bash
pip install -r requirements.txt
```
*(Principais pacotes: `streamlit`, `google-genai`, `python-dotenv`, `fpdf2`).*

### 3. Configure o arquivo `.env`
Crie um arquivo `.env` na mesma pasta do `app_agente.py` com as chaves abaixo (utilize aspas simples nos caminhos do Windows para evitar caracteres de escape):

```env
GEMINI_API_KEY='sua_chave_api_do_google_ai_studio'
DIR_SAIDA_PDF='C:\caminho\completo\para\Sexta_feira_agent\agent\pdf'
```

### 4. Execute a aplicação
```bash
streamlit run app_agente.py
```

---

## 🚀 Fluxo Recomendado de Uso

1. **Durante o desenvolvimento do ETL:** Abra a **Aba 1**, informe o caminho da pasta do pipeline que está criando e clique em **📂 Ler Diretório**. Use os botões de auditoria ou peça testes unitários para funções específicas no chat.
2. **A cada novo arquivo ou refatoração:** Clique novamente em **📂 Ler Diretório** para atualizar o contexto do agente.
3. **Após validar a carga no Data Warehouse:** Acesse a **Aba 2**, confira a ordem dos arquivos detectados e clique em **✅ ETL Validado: Gerar Regras de Negócio & PDF**.

---

## 🛡️ Segurança

* O arquivo `.env` real **nunca** é lido nem enviado para a API do Gemini durante a indexação de diretórios.
* Certifique-se de manter `.env`, `venv/` e `pdf/` listados no seu `.gitignore` antes de realizar commits no GitHub.