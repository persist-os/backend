# Use Python 3.11 slim image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
COPY . .

# Set environment variables
ENV PYTHONPATH=/app
ENV PORT=8080
ENV GMAIL_BATCH_MAX_THREADS=200

# Create a directory for credentials
RUN mkdir -p /app/credentials

# Expose the port the app runs on
EXPOSE 8080

# Command to run the application
# --limit-max-requests 0: Disable max requests limit (let Cloud Run handle instance lifecycle)
# --timeout-keep-alive 65: Keep connections alive for 65s (longer than load balancer timeout)
# Note: Uvicorn doesn't have a direct body size limit; FastAPI handles file size validation
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "4", "--limit-concurrency", "100", "--timeout-keep-alive", "65"]