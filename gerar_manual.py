import os
import re
import glob

# Remove a maioria dos emojis usando regex simplificado para ranges Unicode
def remove_emojis(text):
    # Match various emoji ranges and symbols
    emoji_pattern = re.compile(
        r'[\U00010000-\U0010ffff]'
        r'|[\u2600-\u27FF]'
        r'|[\u2300-\u23FF]'
        r'|[\u25A0-\u25FF]'
        r'|[\u2190-\u21FF]'
        r'|[\u2000-\u206F]'
        r'|[\u2900-\u297F]'
        r'|[\u2B00-\u2BFF]',
        flags=re.UNICODE
    )
    # Alguns emojis residuais podem sobrar, vamos limpar também símbolos comuns e pontuações visuais
    text = emoji_pattern.sub(r'', text)
    # Remove blocos de código markdown (```language ... ```) para focar na arquitetura
    text = re.sub(r'```[a-zA-Z]*\n[\s\S]*?```', r'\n*[Bloco de código omitido para fluidez da leitura arquitetural]*\n', text)
    
    # Remove marcas de Github Alerts caso existam
    text = re.sub(r'> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]', r'', text)
    # Substitui JOTA por Consultor conforme pedido
    text = text.replace('Agente JOTA', 'Agente Consultor')
    text = text.replace('Arquitetura Jota', 'Arquitetura do Sistema: Agente Consultor')
    
    return text

# Arquivos a serem incluídos na ordem lógica
arquivos_ordem = [
    "arquitetura_jota.md",
    "Análise_de_sistema.md",
    "Master_Plan_Railway_AgenticRAG.md",
    "migracao_nuvem.md",
    "Plano_Multi_Instancias.md",
    "reaprender arquivos locais.md",
    "remocao_redis_windows.md",
    "Estratégia_avançada_rag_larga _escala.md",
    "automacao_reindexacao.md",
    "documentacao_memoria_whatsapp.md",
    "implantação.md",
    "Etapa 1 Railway.md",
    "Trabalho 2 fase 2.md",
    "Trabalho 3 fase 3.md",
    "passo4e5.md",
    "tarefa 2 concluida.md",
    "tarefa 3 concluida.md",
]

# Procura outros arquivos .md que não estão na lista
todos_mds = glob.glob("*.md")
outros_mds = [f for f in todos_mds if f not in arquivos_ordem and f != "Manual_Oficial_Agente_Consultor.md" and "README" not in f.upper()]

arquivos_finais = arquivos_ordem + outros_mds

# Estrutura do documento consolidado
conteudo_final = """
<div style="text-align: center; margin-top: 150px;">
    <h1 style="font-size: 32px; color: #2c3e50;">Manual Técnico e Documentação de Arquitetura</h1>
    <h2 style="font-size: 24px; color: #34495e;">Sistema Agente Consultor - JOTA</h2>
    <br><br><br><br>
    <h3 style="font-size: 18px; color: #7f8c8d;">Autor e Responsável Técnico</h3>
    <p style="font-size: 22px; font-weight: bold; color: #2c3e50;">Willian Batista Oliveira</p>
    <p style="font-size: 14px; color: #555;">Desenvolvedor Sênior | Engenheiro de Sistemas | Auditor Q&A<br>Designer de Arquitetura | Engenheiro de Prompt</p>
    <br><br><br><br><br><br><br><br>
    <p style="font-size: 14px; color: #95a5a6;">Data de Compilação: Abril de 2026</p>
</div>

<div style="page-break-after: always;"></div>
"""

# Vamos preencher o conteúdo
corpo_texto = ""

for arquivo in arquivos_finais:
    if os.path.exists(arquivo):
        try:
            with open(arquivo, 'r', encoding='utf-8') as f:
                texto = f.read()
        except UnicodeDecodeError:
            with open(arquivo, 'r', encoding='latin-1') as f:
                texto = f.read()
            
        texto_limpo = remove_emojis(texto)
        titulo = arquivo.replace('.md', '').replace('_', ' ').title()
        # Adiciona no corpo
        if not texto_limpo.strip().startswith('# '):
            corpo_texto += f"\n# {titulo}\n\n"
        
        corpo_texto += texto_limpo
        corpo_texto += "\n\n---\n"

conteudo_final += "\n" + corpo_texto

with open("Manual_Oficial_Agente_Consultor.md", "w", encoding="utf-8") as f:
    f.write(conteudo_final)

print("Markdown consolidado gerado com sucesso! Iniciando conversão para PDF...")

# --- ETAPA 2: GERAR O PDF ---
from markdown_pdf import MarkdownPdf
from markdown_pdf import Section

# Instancia o PDF com metadados sem gerar Índice automático (quebra com hierarquias HTML)
pdf = MarkdownPdf(toc_level=0)

pdf.meta["title"] = "Manual Técnico Oficial - Sistema Agente Consultor"
pdf.meta["author"] = "Willian Batista Oliveira"

# Divide o conteúdo nas quebras de página para criar seções diferentes
partes = conteudo_final.split('<div style="page-break-after: always;"></div>')

for parte in partes:
    if parte.strip():
        # Limpa page breaks internos se houver
        parte = parte.replace("<div style='page-break-before: always;'></div>", "")
        section = Section(parte.strip())
        pdf.add_section(section)

# Salva
pdf.save("Manual_Tecnico_Oficial_Willian.pdf")
print("PDF Oficial gerado com sucesso!")
