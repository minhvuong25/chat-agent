FROM node:22-alpine AS build
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
# NEXT_PUBLIC_* values are baked in at build time
ARG NEXT_PUBLIC_API_BASE_URL
ARG NEXT_PUBLIC_SHOP_NAME
ARG EMBED_ALLOWED_ORIGINS
# how this container reaches the backend (middleware asks it which websites may embed a shop's chat); the public URL may not work from inside Docker
ARG BACKEND_INTERNAL_URL=http://backend:8010
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL NEXT_PUBLIC_SHOP_NAME=$NEXT_PUBLIC_SHOP_NAME EMBED_ALLOWED_ORIGINS=$EMBED_ALLOWED_ORIGINS BACKEND_INTERNAL_URL=$BACKEND_INTERNAL_URL
RUN pnpm build
ENV NODE_ENV=production
EXPOSE 3000
CMD ["pnpm", "start"]
