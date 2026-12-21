FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Bangkok

# Install Node.js 22 LTS, FFmpeg, Noto Sans Thai fonts, and Chromium deps for Remotion
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gnupg \
    ca-certificates \
    tzdata \
    ffmpeg \
    fonts-noto-core \
    fonts-thai-tlwg \
    fontconfig \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && fc-cache -fv \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Remotion dependencies & pre-download headless browser
COPY remotion/package.json ./remotion/
RUN cd /app/remotion && npm install --no-audit --no-fund && npx remotion browser ensure

COPY remotion/ ./remotion/
COPY src/ ./src/

RUN mkdir -p /app/data /app/output

CMD ["python", "-m", "src.main"]
