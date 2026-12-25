FROM python:3.12-slim

WORKDIR /app

COPY status_service.py ./services/status/status_service.py

ENV PORT=8092
ENV GTFS_DIR=/data/gtfs
EXPOSE 8092

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8092') + '/healthz', timeout=3)"

CMD ["python", "services/status/status_service.py"]
