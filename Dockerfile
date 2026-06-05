FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agent/ ./agent/

ENV PYTHONPATH=/app/agent

EXPOSE 8088

CMD ["python", "agent/app.py"]
