import os
import re
import time
from pathlib import Path
from datetime import datetime
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from fpdf import FPDF

# 1. Carrega o .env da mesma pasta do script forçando sobrescrita
load_dotenv(Path(__file__).parent / ".env", override=True)

st.set_page_config(
    page_title="Frayday | Arquiteto & Regras de Negócio",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    st.error("Chave GEMINI_API_KEY não encontrada no arquivo .env da pasta do Frayday.")
    st.stop()

client = genai.Client(api_key=api_key)

MODELOS_DISPONIVEIS = [
    "gemini-2.5-flash",
    "gemini-flash-lite-latest",
    "gemini-2.0-flash",
]

PASTAS_IGNORADAS = {
    ".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache",
    ".ipynb_checkpoints", "node_modules", "logs", "docs_negocio_pdf", "pdf"
}
LIMITE_CARACTERES_MEMORIA_GERAL = 150_000


def _ler_env_caminho(chave: str) -> str:
    """Lê uma variável de caminho do .env limpando aspas e evitando escapes acidentais."""
    return (
        os.getenv(chave, "")
        .strip()
        .strip('"')
        .strip("'")
        .replace("\x07", "\\a")
    )


def gerar_com_fallback(contents, system_instruction: str, modelo_preferido: str, temperature: float = 0.2) -> str:
    """Tenta o modelo escolhido com retentativa rápida em 503 e alterna automaticamente para os demais."""
    ordem_tentativa = [modelo_preferido] + [m for m in MODELOS_DISPONIVEIS if m != modelo_preferido]
    ultimo_erro = None

    for modelo in ordem_tentativa:
        for _ in range(2):
            try:
                resposta = client.models.generate_content(
                    model=modelo,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                    ),
                )
                return resposta.text
            except Exception as e:
                erro_str = str(e)
                if "503" in erro_str or "UNAVAILABLE" in erro_str:
                    ultimo_erro = e
                    time.sleep(2)
                    continue
                if "404" in erro_str:
                    ultimo_erro = e
                    break
                raise e

    raise RuntimeError(f"Todos os modelos estão congestionados no momento. Último erro: {ultimo_erro}")


def ler_arquivos_diretorio(diretorio: str) -> list[Path]:
    """Varre o diretório informado e retorna scripts .py, .sql e arquivos de configuração relevantes."""
    raiz = Path(diretorio.strip())
    if not raiz.exists() or not raiz.is_dir():
        return []

    arquivos = []
    for caminho in raiz.rglob("*"):
        if any(parte in PASTAS_IGNORADAS for parte in caminho.parts):
            continue
        if caminho.is_file() and (caminho.suffix in {".py", ".sql"} or caminho.name in {".gitignore", ".env.example"}):
            arquivos.append(caminho)
    return sorted(arquivos)


def ordenar_etapas_etl(arquivos: list[Path]) -> list[Path]:
    """Ordena os arquivos na sequência natural de ETL (Extract -> Transform -> Load -> Main)."""
    def peso_arquivo(arq: Path) -> int:
        nome = arq.name.lower()
        if "extract" in nome or "extracao" in nome:
            return 1
        if "transform" in nome or "tratativa" in nome:
            return 2
        if "consolid" in nome:
            return 3
        if "load" in nome or "carga" in nome:
            return 4
        if "main" in nome:
            return 5
        return 6

    return sorted(arquivos, key=lambda x: (peso_arquivo(x), str(x)))


def montar_contexto_codigo(diretorio: str, arquivos: list[Path], limite_chars: int | None = None) -> str:
    """Lê e estrutura o código de um diretório para o Frayday analisar."""
    raiz = Path(diretorio.strip())
    blocos = []
    total_chars = 0

    for arq in arquivos:
        try:
            conteudo = arq.read_text(encoding="utf-8", errors="ignore")
            relativo = arq.relative_to(raiz) if arq != raiz else arq.name
            bloco = f"=== ARQUIVO: {relativo} ===\n{conteudo}\n"

            if limite_chars and (total_chars + len(bloco) > limite_chars):
                blocos.append("... [Memória global truncada para respeitar limite de tokens] ...")
                break

            blocos.append(bloco)
            total_chars += len(bloco)
        except Exception:
            continue

    return "\n".join(blocos)


def gerar_documentacao_etl(diretorio_etl: str, arquivos: list[Path], modelo_preferido: str) -> str:
    """Modo 2: Lê todo o ETL e documenta as regras de negócio de ponta a ponta (Extract -> Transform -> Load)."""
    raiz = Path(diretorio_etl.strip())
    arquivos_etapas = [a for a in arquivos if a.suffix in {".py", ".sql"}]
    arquivos_ordenados = ordenar_etapas_etl(arquivos_etapas)

    trechos = []
    for arq in arquivos_ordenados:
        conteudo = arq.read_text(encoding="utf-8", errors="ignore")
        relativo = arq.relative_to(raiz) if arq != raiz else arq.name
        trechos.append(f"=== ARQUIVO DO FLUXO: {relativo} ===\n{conteudo}\n")

    codigo_completo = "\n".join(trechos)

    system_prompt = """
    Você é o Frayday, documentador funcional de processos de dados do João.
    O João já validou este ETL em produção/homologação e agora solicitou a documentação oficial de Regras de Negócio.

    SUA MISSÃO:
    Ler todos os arquivos do fluxo na ordem lógica (Extração -> Transformação -> Carga) e gerar um documento claro explicando o que o processo faz no negócio, arquivo por arquivo / etapa por etapa.

    REGRAS ESTRITAS:
1. FOCO EM REGRA DE NEGÓCIO, NÃO EM CÓDIGO: Não cole trechos de código, não cite sintaxe de Polars, LazyFrame, Pandas, casts, regex ou tipos de variáveis.
2. ESTRUTURA POR ETAPA DO FLUXO:
  - **Visão Geral do Processo:** O que esse ETL entrega para a operação.
  - **Etapa 1 - Origem e Extração (Extract):** Quais bases/fontes de dados são consumidas, de onde vêm (ex: arquivos de discador, CRM, Odoo) e qual o critério inicial de leitura.
  - **Etapa 2 - Regras de Negócio e Tratativas (Transform):** Detalhe todas as regras aplicadas nos dados em linguagem clara:
    - Quais campanhas, equipes, status ou produtos são filtrados (o que entra e o que fica de fora).
    - Regras de período/datas (ex: filtro do mês vigente, ajustes de data de referência).
    - Regras de desduplicação (ex: quando um operador tem dois registros no dia, qual critério define o registro vencedor).
    - Cálculos de indicadores e cruzamentos entre bases.
  - **Etapa 3 - Destino e Carga no Data Warehouse (Load):** Qual banco de dados e qual tabela exata do Data Warehouse recebem os dados finais, e qual a regra de atualização (ex: substitui o mês atual, insere histórico diário).
    """

    return gerar_com_fallback(
        contents=f"Gere a documentação completa de regras de negócio para este ETL validado:\n\n{codigo_completo}",
        system_instruction=system_prompt,
        modelo_preferido=modelo_preferido,
        temperature=0.2,
    )


def _limpar_nome_pasta(nome: str) -> str:
    """Remove caracteres inválidos no Windows e padroniza o nome da subpasta."""
    limpo = re.sub(r'[<>:"/\\|?*]', "_", nome.strip())
    return limpo or "etl_sem_nome"


def salvar_pdf(texto: str, nome_etl: str) -> Path:
    """Exporta a documentação de regras de negócio para PDF dentro da pasta configurada no .env."""
    dir_base_env = _ler_env_caminho("DIR_SAIDA_PDF")
    pasta_base = Path(dir_base_env) if dir_base_env else (Path(__file__).parent / "docs_negocio_pdf")

    nome_seguro = _limpar_nome_pasta(nome_etl)
    pasta_projeto = pasta_base / nome_seguro
    pasta_projeto.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    caminho_pdf = pasta_projeto / f"Regras_Negocio_{nome_seguro}_{timestamp}.pdf"

    pdf = FPDF()
    pdf.set_margins(left=15, top=15, right=15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    largura_util = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font("Helvetica", "B", 14)
    titulo = f"Documentação de Regras de Negócio - {nome_etl}".encode("latin-1", "replace").decode("latin-1")
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(largura_util, 8, titulo, wrapmode="CHAR")
    pdf.ln(3)

    pdf.set_font("Helvetica", "I", 9)
    data_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    pdf.set_x(pdf.l_margin)
    pdf.cell(largura_util, 6, f"Validado e gerado via Frayday em: {data_str}")
    pdf.ln(10)

    for linha in texto.split("\n"):
        linha_limpa = (
            linha.replace("**", "")
            .replace("###", "")
            .replace("##", "")
            .replace("#", "")
            .replace("•", "-")
            .replace("—", "-")
            .replace("–", "-")
            .strip()
        )
        linha_segura = linha_limpa.encode("latin-1", "replace").decode("latin-1")

        if not linha_segura:
            pdf.ln(3)
            continue

        pdf.set_x(pdf.l_margin)
        if linha_segura.startswith("Etapa ") or linha_segura.startswith("Visão Geral"):
            pdf.ln(3)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11)
            pdf.multi_cell(largura_util, 7, linha_segura, wrapmode="CHAR")
            pdf.set_font("Helvetica", "", 10)
        else:
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(largura_util, 6, linha_segura, wrapmode="CHAR")

    pdf.output(str(caminho_pdf))
    return caminho_pdf


# ================= SIDEBAR: CONFIGURAÇÕES & MEMÓRIA GLOBAL =================
with st.sidebar:
    st.header("⚡ Frayday")
    st.caption("Copiloto de Engenharia & Regras de Negócio")
    st.divider()

    st.subheader("⚙️ Modelo Gemini")
    modelo_escolhido = st.selectbox(
        "Modelo Preferido (com fallback automático):",
        MODELOS_DISPONIVEIS,
        index=0,
    )

    if st.button("🔄 Nova Conversa no Copiloto", use_container_width=True):
        st.session_state.pop("msgs_frayday", None)
        st.rerun()

    st.divider()
    st.subheader("📁 Memória Geral (Opcional)")
    dir_workspace_padrao = _ler_env_caminho("DIR_WORKSPACE_GERAL") or str(Path.home() / "Desktop")
    dir_geral = st.text_input(
        "Pasta raiz de todos os seus projetos:",
        value=dir_workspace_padrao,
        help="Permite que o Frayday lembre métodos que você já criou em outros ETLs."
    )

    if st.button("🔄 Indexar Workspace Geral", use_container_width=True):
        arqs_gerais = ler_arquivos_diretorio(dir_geral)
        st.session_state["contexto_geral"] = montar_contexto_codigo(
            dir_geral, arqs_gerais, limite_chars=LIMITE_CARACTERES_MEMORIA_GERAL
        )
        st.session_state["qtd_geral"] = len(arqs_gerais)

    if st.session_state.get("qtd_geral"):
        st.success(f"{st.session_state['qtd_geral']} arquivos na memória global.")


# ================= ÁREA PRINCIPAL =================
aba_copiloto, aba_doc = st.tabs([
    "🛠️ 1. Copiloto & Revisor de Código (Dia a Dia)",
    "📄 2. Gerar Regras de Negócio em PDF (Pós-Validação)"
])

# ----------------- ABA 1: COPILOTO DE ENGENHARIA -----------------
with aba_copiloto:
    st.subheader("Copiloto Técnico & Guardião de Arquitetura")

    col_dir, col_btn = st.columns([4, 1])
    with col_dir:
        dir_foco = st.text_input(
            "Diretório do projeto/ETL que você está codando agora:",
            placeholder=r"Ex: C:\projetos\meu_etl",
            key="input_dir_copiloto"
        )
    with col_btn:
        st.write("")
        st.write("")
        carregar_foco = st.button("📂 Ler Diretório", type="primary", use_container_width=True)

    if carregar_foco and dir_foco:
        arqs_foco = ler_arquivos_diretorio(dir_foco)
        if arqs_foco:
            st.session_state["contexto_foco"] = montar_contexto_codigo(dir_foco, arqs_foco)
            st.session_state["dir_foco_atual"] = dir_foco
            st.session_state["arqs_foco_nomes"] = [a.name for a in arqs_foco]
            st.session_state["msgs_frayday"] = []
        else:
            st.error("Nenhum arquivo .py ou .sql encontrado nesse diretório. Verifique o caminho.")

    if st.session_state.get("dir_foco_atual"):
        st.info(
            f"Frayday lendo agora: `{st.session_state['dir_foco_atual']}` "
            f"({len(st.session_state['arqs_foco_nomes'])} arquivos: {', '.join(st.session_state['arqs_foco_nomes'])})"
        )

    contexto_foco = st.session_state.get("contexto_foco", "")
    contexto_geral = st.session_state.get("contexto_geral", "")

    if contexto_foco or contexto_geral:
        if "msgs_frayday" not in st.session_state:
            st.session_state["msgs_frayday"] = []

        system_copiloto = f"""
        Você é o Frayday, Engenheiro de Dados Sênior e Copiloto do João no dia a dia.
        Você está revisando e ajudando a construir o projeto que está no diretório em foco abaixo.

        SUAS REGRAS RÍGIDAS DE ENGENHARIA DE SOFTWARE (APLIQUE EM TODA ANÁLISE E SUGESTÃO):
1. **POO (Programação Orientada a Objetos):** Todo fluxo deve ser estruturado em classes claras e coesas (ex: classes separadas para Extração, Transformação, Consolidação e Carga).
2. **Responsabilidade Única (SRP) e Divisão em Métodos:** NENHUMA função ou método pode fazer duas coisas diferentes. Se um método lê dados e também limpa colunas ou filtra datas, aponte o erro e divida em métodos privados/auxiliares pequenos e bem nomeados (ex: `_filtrar_campanhas`, `_padronizar_datas`, `_remover_duplicidades`).
3. **Desempenho com Polars Lazy API:** Priorize sempre `pl.scan_csv` / `.lazy()` e operações vetorizadas em `LazyFrame`, deixando o `.collect()` apenas para o momento final da carga ou escrita. Alerte imediatamente se houver uso de Pandas desnecessário, loops `for` linha a linha ou `.collect()` precoce quebrando o plano de execução.
4. **Testes Unitários com `pytest` (Sob Demanda ou Validação):** Sempre que o João pedir para testar uma função/classe ("cria teste dessa função", "verifica se vai dar certo"), gere um arquivo `tests/test_<nome_modulo>.py` pronto para rodar com `python -m pytest -v`. Crie dados sintéticos em memória (`pl.LazyFrame(...)`), cubra casos de borda (nulos, duplicados, datas fora do mês, zeros) e nunca dependa de arquivos físicos ou bancos reais no teste.
5. **Segurança, `.env` e Resiliência:**
  - Alerte imediatamente se encontrar credenciais, senhas, tokens, IPs de servidores ou strings de conexão hardcoded no código `.py` ou `.sql`.
  - Verifique se variáveis de ambiente são carregadas com `load_dotenv(override=True)` (para evitar cache de sessão antiga) e validadas antes do uso.
  - Confira se há `.gitignore` ignorando `.env`, logs e arquivos de dados locais (`.csv`, `.parquet`), além de `try/except` com mensagens claras nas etapas críticas de I/O e banco.
6. **Caçador de Refatoração e Reaproveitamento:**
  - Aponte trechos duplicados, métodos longos ou falta de tipagem.
  - Se houver memória global carregada e o João já tiver escrito um método parecido em outro projeto, avise na hora: "João, você já resolveu isso no arquivo X, método Y..."
7. **Objetividade:** Vá direto ao ponto, cite o nome exato do arquivo, classe e método onde está o problema e mostre o código corrigido seguindo essas regras.

        === PROJETO EM FOCO ATUAL ({st.session_state.get('dir_foco_atual', 'Não definido')}) ===
        {contexto_foco}

        === OUTROS PROJETOS DO WORKSPACE (PARA REAPROVEITAMENTO) ===
        {contexto_geral}
        """

        st.write("**Ações rápidas de revisão no diretório atual:**")
        c1, c2, c3, c4 = st.columns(4)
        acao_rapida = None
        if c1.button("🔍 Auditar POO & SRP", use_container_width=True):
            acao_rapida = "Analise todos os arquivos deste diretório em foco. Verifique se alguma classe ou método está fazendo mais de uma coisa (quebrando SRP), onde devo quebrar em métodos menores e o que precisa ser refatorado."
        if c2.button("⚡ Desempenho & Lazy API", use_container_width=True):
            acao_rapida = "Revise o desempenho do código neste diretório. O uso do Polars Lazy API está otimizado? Existe algum .collect() precoce, leitura ineficiente ou gargalo de memória?"
        if c3.button("🧪 Gerar Testes (Pytest)", use_container_width=True):
            acao_rapida = "Crie testes unitários em pytest usando pl.LazyFrame em memória para validar as funções e métodos principais deste diretório, cobrindo casos normais e casos de borda (nulos, duplicados e datas)."
        if c4.button("🔐 Segurança & .env", use_container_width=True):
            acao_rapida = "Audite a segurança deste projeto: há senhas, tokens, IPs ou caminhos sensíveis hardcoded? O carregamento do .env está seguro com override=True e validação? O .gitignore protege os segredos e há tratamento de erros adequado?"

        for msg in st.session_state["msgs_frayday"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        pergunta_usuario = st.chat_input("Pergunte ao Frayday ou cole uma função: 'cria teste dessa função para verificar se vai dar certo'...")
        prompt_final = acao_rapida or pergunta_usuario

        if prompt_final:
            st.session_state["msgs_frayday"].append({"role": "user", "content": prompt_final})
            with st.chat_message("user"):
                st.markdown(prompt_final)

            with st.chat_message("assistant"):
                with st.spinner("Frayday analisando código e arquitetura..."):
                    try:
                        historico_formatado = "\n\n".join(
                            f"{'João' if m['role'] == 'user' else 'Frayday'}: {m['content']}"
                            for m in st.session_state["msgs_frayday"]
                        )
                        texto_resposta = gerar_com_fallback(
                            contents=historico_formatado,
                            system_instruction=system_copiloto,
                            modelo_preferido=modelo_escolhido,
                            temperature=0.2,
                        )
                        st.markdown(texto_resposta)
                        st.session_state["msgs_frayday"].append({"role": "assistant", "content": texto_resposta})
                    except Exception as e:
                        st.error(f"Erro na API do Gemini: {e}")
    else:
        st.warning("Informe o caminho do diretório do seu projeto acima e clique em **Ler Diretório** para começar.")


# ----------------- ABA 2: DOCUMENTAÇÃO PÓS-VALIDAÇÃO -----------------
with aba_doc:
    st.subheader("Gerador de Regras de Negócio (Sob Demanda)")
    st.caption("Use apenas quando o ETL estiver 100% finalizado e validado. O Frayday lê todo o diretório (Extract -> Transform -> Load) e gera o PDF funcional.")

    dir_doc = st.text_input(
        "Caminho completo do diretório do ETL validado:",
        value=st.session_state.get("dir_foco_atual", ""),
        placeholder=r"Ex: C:\projetos\meu_etl"
    )

    if dir_doc:
        arqs_etl = ler_arquivos_diretorio(dir_doc)
        if arqs_etl:
            arqs_etapas = [a for a in arqs_etl if a.suffix in {".py", ".sql"}]
            arqs_ordenados = ordenar_etapas_etl(arqs_etapas)
            st.write(f"**Fluxo identificado ({len(arqs_ordenados)} arquivos na ordem de execução):**")
            for arq in arqs_ordenados:
                st.text(f" • {arq.relative_to(Path(dir_doc.strip()))}")

            nome_etl_sugerido = Path(dir_doc.strip()).name
            nome_etl_final = st.text_input("Nome do ETL para o título e PDF:", value=nome_etl_sugerido)

            if st.button("✅ ETL Validado: Gerar Regras de Negócio & PDF", type="primary"):
                with st.spinner("Frayday lendo Extract, Transform e Load e traduzindo regras de negócio..."):
                    try:
                        texto_regras = gerar_documentacao_etl(dir_doc, arqs_ordenados, modelo_escolhido)
                        caminho_pdf = salvar_pdf(texto_regras, nome_etl_final)

                        st.success(f"Documentação oficial gerada e salva em: `{caminho_pdf}`")

                        with open(caminho_pdf, "rb") as f:
                            st.download_button(
                                label="⬇️ Baixar PDF das Regras de Negócio",
                                data=f.read(),
                                file_name=caminho_pdf.name,
                                mime="application/pdf"
                            )

                        st.divider()
                        st.markdown(texto_regras)
                    except Exception as e:
                        st.error(f"Erro ao gerar documentação: {e}")
        else:
            st.error("Nenhum arquivo .py ou .sql encontrado neste diretório.")