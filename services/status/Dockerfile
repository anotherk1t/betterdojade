FROM python:3.12-slim

WORKDIR /app

COPY status_service.py ./

ENV PORT=8092
EXPOSE 8092

CMD ["python", "status_service.py"]
