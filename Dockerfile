FROM python:3.10-slim

# Install ffmpeg, curl, unzip, etc.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    unzip \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Vosk model path
ENV VOSK_MODEL_PATH=/app/model

# Download and unzip Vosk TL model (.zip, not .tar.gz)
RUN mkdir -p /app/model \
 && curl -L "https://alphacephei.com/vosk/models/vosk-model-tl-ph-generic-0.6.zip" -o /tmp/vosk-model.zip \
 && unzip /tmp/vosk-model.zip -d /app/model \
 && mv /app/model/vosk-model-tl-ph-generic-0.6/* /app/model \
 && rm -rf /app/model/vosk-model-tl-ph-generic-0.6 /tmp/vosk-model.zip

# App code
COPY app.py .

ENV PORT=8000
EXPOSE 8000

CMD ["python", "app.py"]
