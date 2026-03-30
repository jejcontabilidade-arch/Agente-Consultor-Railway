import base64
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage
from src.config import OPENAI_API_KEY

def analyze_image(image_path: str, prompt: str = "Descreva o que você vê nesta imagem, focando em detalhes relevantes para um condomínio.") -> str:
    """Analyse an image using GPT-4o Vision."""
    llm = ChatOpenAI(model="gpt-4o", openai_api_key=OPENAI_API_KEY)
    
    with open(image_path, "rb") as image_file:
        base64_image = base64.b64encode(image_file.read()).decode('utf-8')
    
    message = HumanMessage(
        content=[
            {"type": "text", "text": prompt},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
            },
        ]
    )
    
    response = llm.invoke([message])
    return response.content
