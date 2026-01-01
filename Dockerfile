FROM python:3.9-slim

LABEL maintainer="catalyst-detector"
LABEL description="AI-powered stock market catalyst detection system"

# Set working directory
WORKDIR /app

# Install system dependencies including TA-Lib
RUN apt-get update && apt-get install -y \
    wget \
    gcc \
    g++ \
    make \
    && rm -rf /var/lib/apt/lists/*

# Install TA-Lib
RUN wget http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz && \
    tar -xzf ta-lib-0.4.0-src.tar.gz && \
    cd ta-lib/ && \
    ./configure --prefix=/usr && \
    make && \
    make install && \
    cd .. && \
    rm -rf ta-lib ta-lib-0.4.0-src.tar.gz

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ ./src/
COPY migrations/ ./migrations/

# Create data directories
RUN mkdir -p data/logs data/cache

# Environment variables (override these at runtime)
ENV PYTHONUNBUFFERED=1
ENV SCAN_INTERVAL=300

# Health check
HEALTHCHECK --interval=5m --timeout=3s --start-period=30s \
  CMD python -c "import sqlite3; conn = sqlite3.connect('data/catalysts.db'); conn.close()" || exit 1

# Run daemon by default
CMD ["python", "-u", "src/daemon.py"]
