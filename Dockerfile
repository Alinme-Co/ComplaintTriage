FROM python:3.12.13-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
USER 10001:10001

FROM base AS verified
COPY classify.py complaints.json index.html server.py test_server.py ./
COPY images/*.jpg ./images/
RUN python classify.py --selftest && python -m unittest -v test_server

FROM base AS runtime
ENV HOST=0.0.0.0 PORT=8080
COPY --from=verified /app/classify.py /app/index.html /app/server.py ./
COPY --from=verified /app/images/ ./images/
EXPOSE 8080
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/healthz', timeout=2).close()"]
CMD ["python", "server.py"]
