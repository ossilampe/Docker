FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tini \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY starter.py update_schluessel.txt ./
COPY app ./app
RUN printf '#!/bin/sh\ncd /srv && exec python -m app.verwaltung "$@"\n' > /usr/local/bin/verwaltung \
    && chmod 755 /usr/local/bin/verwaltung \
    && chmod -R a+rX,go-w /srv && python -m compileall -q app starter.py && mkdir -p /data && chmod 1777 /data
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
USER 1000:1000
EXPOSE 8080
VOLUME /data
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s CMD ["python", "-m", "app.health"]
ENTRYPOINT ["tini", "--"]
CMD ["python", "starter.py"]
