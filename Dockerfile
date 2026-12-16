# --- Estágio Base (Desenvolvimento & Construção) ---
# Imagens oficiais via espelho ECR Public (sem rate limit/auth do Docker Hub).
FROM public.ecr.aws/docker/library/node:20-alpine AS base

WORKDIR /app

# Copia arquivos de dependência primeiro para aproveitar cache do Docker
COPY package*.json ./

# Instala dependências de forma limpa
RUN npm ci

# Copia o restante dos arquivos do repositório
COPY . .

# Expõe a porta 8080 configurada no vite.config.ts
EXPOSE 8080

# Comando padrão para rodar o servidor de desenvolvimento do Vite com suporte a conexões externas
CMD ["npm", "run", "dev", "--", "--host"]


# --- Estágio de Compilação de Produção ---
FROM base AS builder
# Vite lê estas vars em build time. Vazio = URL relativa (mesma origem via nginx).
ARG VITE_API_URL=""
ARG VITE_TURNSTILE_SITE_KEY=""
ARG VITE_GOOGLE_CLIENT_ID=""
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_TURNSTILE_SITE_KEY=$VITE_TURNSTILE_SITE_KEY
ENV VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID
RUN npm run build


# --- Estágio de Produção: Caddy (TLS automático + SPA + proxy da API). Ver Caddyfile. ---
FROM public.ecr.aws/docker/library/caddy:2-alpine AS production

COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=builder /app/dist /srv

EXPOSE 80 443 443/udp
