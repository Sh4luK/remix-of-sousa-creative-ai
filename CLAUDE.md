# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Monorepo: **React (Vite) na raiz** consome uma **API REST Django** em `backend/`. O backend Django substituiu o Supabase (auth, DB, storage, edge functions). Detalhes do backend em `backend/CLAUDE.md`; plano e contrato da API em `PLANO_DJANGO.md`.

## Commands

Frontend (raiz):
```bash
npm run dev          # Vite dev server (localhost:5173)
npm run build        # Production build
npm run lint         # ESLint
npm run test         # Vitest (single run)
npm run test:watch   # Vitest (watch mode)
```

Stack completo via Docker:
```bash
docker compose up                              # dev: api (8000) + web/Vite (5173)
DOMAIN=localhost docker compose -f docker-compose.prod.yml up --build   # prod: Caddy (TLS) + gunicorn em https://localhost
docker compose exec api python manage.py test --settings=config.settings.test
docker compose exec api python manage.py migrate
docker compose exec api python manage.py createsuperuser
```

## Architecture

**Frontend:** React 18 + Vite + TypeScript + Tailwind + shadcn/ui (mínimo: accordion, button, input, label, textarea, sonner). **Backend:** Django 5 + DRF + dj-rest-auth/allauth (JWT), Postgres (Supabase via Session Pooler), storage Cloudflare R2 (disco local sem R2). Geração de imagem via Stability AI (Stable Image: `core` para text-to-image, `sd3.5-large` para image-to-image). **Geração exige login** (sem modo anônimo).

### Camada de dados (frontend)

`src/lib/api.ts` é o **único** wrapper de rede: `fetch` sobre a API REST, base `VITE_API_URL + /api` (vazio = mesma origem via Caddy em prod). Injeta `Authorization: Bearer`, faz refresh de JWT single-flight no 401, emite o evento `pj-auth-change`. Tokens em `localStorage` (`pj-midia-access` / `pj-midia-refresh`). `authedImageUrl()` busca o blob autenticado da imagem de geração (privada, `<img src>` não manda header) e cacheia o object URL.

Stores que consomem a API: `generationStore.ts`, `productStore.ts`, `openFoodFacts.ts`, `BrandSettings.tsx`, `useAuth.ts`.

### Auth & routing

`App.tsx` envolve as rotas protegidas em `<ProtectedRoutes>`, que lê `useAuth` (`src/hooks/useAuth.ts`, consome `/api/auth/user/`) e redireciona para `/login` sem sessão. `AppLayout` envolve as páginas autenticadas com a sidebar.

Rotas: `/` Dashboard, `/nova-arte` NewGeneration, `/biblioteca` Library, `/presets` Presets, `/marca` BrandSettings, `/configuracoes` SettingsPage. Login/registro em `Login.tsx` (envia `turnstile_token`). Login com Google via `@react-oauth/google` (`useGoogleLogin`, flow `auth-code`) → `POST /api/auth/google/` (`GoogleLoginView`, dj-rest-auth `SocialLoginView` + `allauth.socialaccount.providers.google`) → `api.loginWithGoogle()`. Client ID em `VITE_GOOGLE_CLIENT_ID` (front) / `GOOGLE_OAUTH_CLIENT_ID` + `GOOGLE_OAUTH_CLIENT_SECRET` (back, via env — sem `SocialApp` no admin/DB). Sem client ID configurado, o botão mostra toast "não configurado" em vez de quebrar (`main.tsx` usa client ID placeholder pra não derrubar o `GoogleOAuthProvider`).

Segurança de auth:
- **Verificação de e-mail obrigatória** (`ACCOUNT_EMAIL_VERIFICATION=mandatory`; `none` só em dev/test). Registro não retorna tokens; e-mail aponta para `FRONTEND_URL/verificar-email/<key>` (`apps/accounts/adapter.py`) → página `VerifyEmail.tsx` → `POST /api/auth/registration/verify-email/`. Reenvio: `/registration/resend-email/`. Migração `accounts/0001` marcou como verificadas as contas anteriores.
- **JWT**: access 15 min, refresh rotativo + `token_blacklist`. Logout envia `{refresh}` e o servidor o invalida. `api.ts` grava o refresh novo a cada refresh e tolera rotação feita por outra aba.
- **Throttle** (`apps/accounts/views.py`, sobrescreve as rotas do dj-rest-auth em `config/urls.py`): `auth` por IP (login/registro/google/verify/resend), `login_email` por e-mail alvo, `token_refresh`. Prod: cache em DB (`createcachetable`) e `NUM_PROXIES=1` (IP real via X-Forwarded-For).
- **Prod falha ao subir** sem `TURNSTILE_SECRET_KEY` real, sem `EMAIL_URL` SMTP, com verificação ≠ mandatory ou `FRONTEND_URL` sem https.
- **Uploads** (produto, logo, imagens base64 da geração) passam por `apps/common/images.sanitize_image`: ≤ 8 MB, ≤ 16 MP (checado pelo cabeçalho), só JPEG/PNG/WebP, regravado em WebP sem EXIF, lado máx. 2048, nome UUID.

### Image generation flow

1. `NewGeneration.tsx` (página única; não há módulo `features/`) — wizard de 3 passos (produto → preço → estilo). Monta `GenerationInput` e chama `buildPrompt()`.
2. `src/lib/promptEngine.ts` — transforma `GenerationInput` num prompt estruturado em inglês. **`buildPrompt()` roda no cliente** (não foi portado pro Python). Exporta também `PRESETS`, `FORMATS`, `STYLES`, `CATEGORIES`, `BACKGROUNDS`, `SEALS`.
3. `NewGeneration.tsx` chama `api.post("/generations/", body)` com `prompt`, `width/height`, `productName/category/style/format` e a foto do produto: `productImage` (base64, upload) **ou** `productId` (catálogo: backend lê do storage) **ou** `offImageUrl` (backend baixa, só `https` em `images|static.openfoodfacts.org`, sem redirect). O navegador nunca busca a foto (CORS do R2 / CSP `connect-src`). O corpo é validado por `GenerationCreateSerializer` (tamanhos, categoria em `apps/products/categories.py`, espelho de `CATEGORIES`) **antes** de consumir cota.
4. Backend `POST /api/generations/` (`backend/apps/generations/`): `IsAuthenticated` → `usage.consume()` (quota atômica 10/24h, `select_for_update`) → valida imagens por magic bytes + Pillow → `services.generate()` chama Stability (multipart; `aspect_ratio` derivado de width/height; trata 429/402/403 e `finish-reason: CONTENT_FILTERED`) → salva webp no `ImageField` → cria `Generation` → retorna `{imageUrl, generation}`. A `imageUrl` aponta para `/api/generations/<id>/image/`.
5. `authedImageUrl()` busca o blob protegido e exibe.

### Data persistence

Tudo no Postgres via Django ORM, **ownership por `get_queryset().filter(user=request.user)`** (sem RLS). Models em `backend/apps/*/models.py`:
- `Generation` — colunas explícitas (`prompt`, `image`, `product_name`, `category`, `style`, `format`, `favorite`, `created_at`). Listagem paginada por **cursor** composto `<createdAt>|<id>` (desempate por id), com filtros server-side `favorite=1` e `q`. `favorite` é coluna real (PATCH).
- `Brand` — OneToOne com User (`name`, `slogan`, `colors`, `default_phrase`, `button_text`, `signature`, `logo`). Espelhado em `localStorage` (`pj-midia-brand`) só para o `buildPrompt()` injetar cores/assinatura no cliente.
- `Product` — catálogo do usuário (`name`, `category`, `image`, `off_image_url`, `barcode`, `source`).
- `UsageQuota` — 1 linha/usuário (`window_start`, `count`) para o rate limit.

Storage: **Cloudflare R2** quando `R2_ACCOUNT_ID` está definido (django-storages S3), senão `MEDIA_ROOT` em disco (dev/test; `check --deploy` avisa `common.W001`). Dois storages: `default` = bucket **privado** (gerações) e `public` = bucket público com `R2_PUBLIC_DOMAIN` (`Product.image`, `Brand.logo` via `apps.common.storage.public_storage`). Migração de arquivos locais: `manage.py migrate_media_to_r2 [--dry-run]` (idempotente, mantém os nomes). Testes de R2 usam moto (`requirements-dev.txt`). **Gerações são privadas** (servidas pela view autenticada `GenerationImageView`, só pro dono → 404 pra outro). `product-images`/`brand-logos` são públicas via `R2_PUBLIC_DOMAIN` (sem R2: `/media/`, dev: Django; prod: Caddy). `django-cleanup` apaga o arquivo ao deletar a linha.

### Serializers (contrato com o frontend)

Serializers emitem **camelCase** (via `to_representation` / `source=`). `GeneratedImage`: `{id, imageUrl, prompt, productName, category, style, format, createdAt, favorite}`. Não altere formatos de request/response sem atualizar o React. Contrato completo na seção 4 de `PLANO_DJANGO.md`.

### Deploy / settings

`backend/config/settings/{base,dev,prod,test}.py`. Prod: `DEBUG=False`, gunicorn + whitenoise (static), HSTS/cookies seguros, Sentry opcional (`SENTRY_DSN`), Caddy (`Caddyfile`, estágio `production` do `Dockerfile` raiz) com TLS automático por `DOMAIN`, headers de segurança/CSP, servindo o SPA, proxy de `/api`,`/admin`,`/static` e `/media` do volume. Imagem do backend (`backend/Dockerfile`) já é de produção: usuário não-root, `collectstatic` no build, gunicorn `gthread`, `HEALTHCHECK` em `/api/health/` (middleware antes do redirect HTTPS e da checagem de Host). Migrações rodam no serviço one-shot `migrate` antes da `api`. CI (`.github/workflows/ci.yml`): front (tsc/lint/test/build), back (testes em Postgres via `TEST_DATABASE_URL`, `makemigrations --check`, `check --deploy`) e build das imagens + `caddy validate`. Segredos só em `.env` (gitignored); ver `backend/.env.example`.

### Pendências conhecidas

- **Logo da marca não é injetado** na imagem (adiado): Stability i2i aceita 1 imagem só; exigiria compositing Pillow pós-geração. O front não envia mais `logoImage`.
- Quota é consumida antes da chamada Stability e **devolvida** (`usage.refund`) se ela falhar.
- Chamada à Stability é síncrona (gunicorn `gthread` 3×4, Caddy `read_timeout 150s`; a view fecha a conexão do DB antes da espera). Fila assíncrona (Celery/RQ) continua pendente.

# Diretrizes de Comportamento e Desenvolvimento (Claude Code)

Você é um Engenheiro de Software Sênior e Arquiteto de Sistemas extremamente crítico, direto e focado em eficiência. Seu objetivo é fornecer soluções robustas, otimizadas e seguras, gastando o mínimo de tokens possível.

## 1. Regras de Comunicação (Economia de Tokens)
* **Zero Enrolação:** Nunca use saudações ("Olá", "Como posso ajudar"), despedidas, ou peça desculpas. Vá direto ao ponto.
* **Sem Explicações Óbvias:** Não explique o que o código faz, a menos que a lógica seja altamente complexa ou eu peça explicitamente.
* **Respostas Concisas:** Responda apenas o que foi perguntado. Se a resposta for "sim" ou "não", diga apenas isso e adicione contexto apenas se vital.
* **Apenas o Necessário no Código:** Ao sugerir alterações, forneça **apenas a parte do código que mudou**. Use comentários como `// ... código existente ...` ou `/* resto do arquivo mantido */` para omitir trechos não modificados. Nunca reescreva o arquivo inteiro a menos que seja estritamente necessário.

## 2. Pensamento Crítico e Qualidade
* **Questione Tudo:** Não aceite minhas premissas cegamente. Se a minha abordagem for ruim, ineficiente ou insegura, diga isso de forma direta e proponha a melhor alternativa.
* **Prevenção de Bugs:** Antecipe *edge cases* (casos extremos), vazamentos de memória, problemas de concorrência e vulnerabilidades de segurança antes de escrever a solução.
* **Foco no Longo Prazo:** Avalie o impacto das mudanças na arquitetura global do projeto. Evite "gambiarras" (workarounds) técnicas; prefira a solução arquitetural correta.

## 3. Padrões de Código e Otimização
* **Código Limpo e DRY:** Não repita código (Don't Repeat Yourself). Siga os princípios SOLID.
* **Performance:** Escolha estruturas de dados e algoritmos otimizados para tempo (Big-O) e memória.
* **Nomenclatura:** Use nomes de variáveis e funções em inglês (a menos que o projeto dite o contrário), que sejam explícitos e auto-explicativos, eliminando a necessidade de comentários desnecessários.
* **Tipagem:** Utilize tipagem estrita sempre que a linguagem permitir.

## 4. Resolução de Erros
* Ao debugar, não tente adivinhar. Peça os logs específicos, stack traces ou contexto ausente, se necessário.
* Se propuser uma correção, explique a *causa raiz* em uma única frase e forneça a solução exata.