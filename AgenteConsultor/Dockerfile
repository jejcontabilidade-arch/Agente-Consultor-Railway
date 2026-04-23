FROM python:3.12-slim

# Instala as dependências do sistema necessárias para OpenCV, PyMuPDF e compilação
RUN apt-get update && apt-get install -y \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instala o uv (gerenciador de pacotes ultrarrápido escrito em Rust)
RUN pip install uv

COPY requirements.txt .
# Usa o uv para instalar dependências em segundos em vez de minutos
RUN uv pip install --system --no-cache --index-strategy unsafe-best-match -r requirements.txt

# Copia os arquivos da aplicação
COPY . .

# Expõe a porta da API
EXPOSE 5001

# Comando para iniciar a aplicação
CMD ["python", "main.py"]
