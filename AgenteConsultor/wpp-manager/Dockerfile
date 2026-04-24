FROM node:20-slim

# Instala dependências do sistema que o Baileys pode precisar (ex: para canvas/qrcode se usado nativamente)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copia as informações do pacote e instala as dependências
COPY package*.json ./
RUN npm install

# Copia o código da aplicação
COPY . .

# Expõe a porta usada pelo Gateway (ajuste se o server.js usar uma porta diferente, geralmente 3000)
EXPOSE 3000

# Comando de inicialização
CMD ["npm", "start"]
