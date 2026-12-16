# Sousa Creative AI

## Como Rodar com o Docker

### 1. Desenvolvimento (hot-reload)
API em http://localhost:8000, front em **[http://localhost:5173](http://localhost:5173)**.
```bash
docker compose up --build
```

### 2. Produção (Caddy + gunicorn, HTTPS automático)
Preencha `backend/.env` (ver `backend/.env.example`) com `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` e `FRONTEND_URL` apontando para o domínio.
```bash
DOMAIN=app.exemplo.com.br VITE_TURNSTILE_SITE_KEY=0x... docker compose -f docker-compose.prod.yml up -d --build
```
Com `DOMAIN=localhost`, o Caddy usa a própria CA interna (o navegador avisa sobre o certificado).
