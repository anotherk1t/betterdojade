FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8091

CMD ["python", "delay_service.py", "--host", "0.0.0.0", "--models", "model", "--estimations", "/data/estimations", "--port", "8091", "--poll", "60"]
