FROM node:18-slim

# Install system dependencies that Baileys might need (e.g. for canvas/qrcode if used natively)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy package info and install dependencies
COPY package*.json ./
RUN npm install

# Copy application code
COPY . .

# Expose port used by Gateway (adjust if server.js uses a different one, usually 3000)
EXPOSE 3000

# Start command
CMD ["npm", "start"]
