FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN useradd --system app && mkdir -p /data && chown app /data
USER app
ENV HOST=0.0.0.0 PORT=8000 DB_PATH=/data/estoque.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')"
CMD ["python3", "servidor.py"]
