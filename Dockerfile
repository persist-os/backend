# Use slim Python base image for smaller size
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install only minimal required build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Pre-copy and install dependencies to enable caching
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --prefer-binary -r requirements.txt

# Copy the rest of the application
COPY . .

# Set environment variables
ENV PYTHONPATH=/app
ENV PORT=8080
ENV GMAIL_BATCH_MAX_THREADS=200

# Create required directories
RUN mkdir -p /app/credentials

# Expose the container port
EXPOSE 8080

# Run the FastAPI server with UVicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2", "--limit-concurrency", "100"]
