FROM python:3.12-slim

# Install system dependencies required for OpenCV, PyMuPDF, and compilation
RUN apt-get update && apt-get install -y \
    build-essential \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY . .

# Expose the API port
EXPOSE 5001

# Command to run the application
CMD ["python", "main.py"]
