FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

# Azure Container Apps injects PORT; default kept for local docker run.
ENV PORT=8000
EXPOSE 8000

CMD ["python3", "server.py"]
