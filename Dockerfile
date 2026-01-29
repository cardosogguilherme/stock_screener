# Use official Python runtime as base image
FROM python:3.11-slim

# Set working directory in container
WORKDIR /app

# Copy requirements file
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the Python script into the container
COPY stock_screener.py .

# Set entrypoint to python with the script
ENTRYPOINT ["python", "stock_screener.py"]

# Default command (can be overridden)
CMD ["/app/tickers.txt"]
