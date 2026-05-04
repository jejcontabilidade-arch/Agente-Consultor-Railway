import json
import logging
import os
from typing import Optional
from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate
from src.config import OPENAI_API_KEY

logger = logging.getLogger(__name__)

ETL_PROMPT = """Você é um Agente Analista Especialista em Estruturação de Dados (Auto-Learner ETL).
Sua missão é ler o documento bruto fornecido e convertê-lo COMPLETAMENTE em um banco de dados estruturado de Perguntas e Respostas.

DIRETRIZES IMPORTANTES:
1. Extraia TODAS as informações relevantes, incluindo regras de condomínio, decisões de atas, nomes de responsáveis, datas, além de números, totais e despesas.
2. Formule perguntas como se um humano estivesse consultando o arquivo (ex: "Qual é a regra sobre animais no condomínio?", "Quem foi eleito síndico na ata X?", "Qual foi o valor total arrecadado?").
3. As respostas devem ser diretas, claras e conter as regras, nomes ou números exatos encontrados no texto.
4. Se o documento for um demonstrativo, crie perguntas para cada linha de despesa. Se for uma ata ou regulamento, crie perguntas para cada nova regra, decisão ou tópico discutido.
5. RETORNE EXCLUSIVAMENTE um objeto JSON válido, sem markdown, sem crases (` ```json `), com a seguinte estrutura estrita:

{
  "descricao": "Resumo do que se trata o documento",
  "qa_pairs": [
    {
      "question": "Pergunta 1?",
      "answer": "Resposta exata 1."
    },
    {
      "question": "Pergunta 2?",
      "answer": "Resposta exata 2."
    }
  ]
}

DOCUMENTO ORIGINAL (Nome: {file_name}):
---
{content}
---
"""

def auto_structure_content(content: str, file_name: str) -> Optional[str]:
    """
    Recebe um conteúdo bruto e usa LLM para estruturar em JSON qa_pairs.
    Retorna o JSON em formato string estruturada, ou None se falhar.
    """
    if not OPENAI_API_KEY:
        logger.warning("[ETL] OPENAI_API_KEY não configurada.")
        return None

    # Limite de segurança: não enviar mais do que 120.000 caracteres (~30k tokens)
    # para evitar timeout ou custo excessivo. Se for muito grande, trunca.
    safe_content = content[:120000] 

    try:
        logger.info(f"[ETL] Iniciando estruturação autônoma para: {file_name} ({len(safe_content)} chars)")
        
        llm = ChatOpenAI(
            openai_api_key=OPENAI_API_KEY,
            model_name="gpt-4o-mini",
            temperature=0.0,
            max_tokens=4000
        )
        
        prompt = PromptTemplate(
            input_variables=["file_name", "content"],
            template=ETL_PROMPT
        )
        
        chain = prompt | llm
        
        response = chain.invoke({"file_name": file_name, "content": safe_content})
        result_text = response.content.strip()
        
        # Limpar crases de markdown caso o LLM teime em colocar
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        if result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
            
        result_text = result_text.strip()
        
        # Valida se é um JSON válido
        parsed = json.loads(result_text)
        
        if "qa_pairs" not in parsed:
            raise ValueError("JSON não contem a chave 'qa_pairs'.")
            
        logger.info(f"[ETL] Sucesso! Gerados {len(parsed['qa_pairs'])} pares de Q&A para {file_name}.")
        
        # Formata o output igual ao parser nativo para injeção perfeita
        linhas = [f"# ETL: {parsed.get('descricao', file_name)}\n"]
        linhas.append("## Perguntas e Respostas (Gerado por IA)")
        for qa in parsed["qa_pairs"]:
            linhas.append(f"P: {qa.get('question', '')}")
            linhas.append(f"R: {qa.get('answer', '')}\n")
            
        return "\n".join(linhas)
        
    except json.JSONDecodeError as e:
        logger.error(f"[ETL] Falha ao decodificar JSON do LLM para {file_name}: {e}")
        return None
    except Exception as e:
        logger.error(f"[ETL] Erro crítico no pipeline de estruturação para {file_name}: {e}")
        return None
