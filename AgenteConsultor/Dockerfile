FROM python:3.12-slim

# Instala as dependências do sistema necessárias para OpenCV, PyMuPDF e compilação
RUN apt-get update && apt-get install -y \
    build-essential \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia os arquivos da aplicação
COPY . .

# Expõe a porta da API
EXPOSE 5001

# Comando para iniciar a aplicação
CMD ["python", "main.py"]
