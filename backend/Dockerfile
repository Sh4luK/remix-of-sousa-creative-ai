# Imagem de produção por padrão (gunicorn, usuário sem privilégios).
# Dev: docker-compose.yml sobrescreve settings e comando (runserver + bind mount).
# Imagens oficiais via espelho ECR Public (sem rate limit/auth do Docker Hub).
FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

# Pillow e psycopg[binary] vêm como wheels com as libs nativas embutidas.
COPY requirements.txt .
RUN pip install -r requirements.txt

RUN useradd --system --uid 10001 --home-dir /app app

COPY --chown=app:app . .

# collectstatic no build: settings base com env dummy (prod.py exige segredos reais).
RUN DJANGO_SETTINGS_MODULE=config.settings.base SECRET_KEY=build-only DATABASE_URL=sqlite://:memory: \
    python manage.py collectstatic --noinput \
 && mkdir -p /app/media && chown app:app /app/media

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=4).status == 200 else 1)"

# gthread: a espera de I/O da Stability ocupa uma thread, não o worker inteiro.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "3", "--worker-class", "gthread", "--threads", "4", \
     "--timeout", "150", "--access-logfile", "-"]
