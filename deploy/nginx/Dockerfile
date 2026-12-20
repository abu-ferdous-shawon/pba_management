# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
USER root
RUN apk add --no-cache openssl
USER 101
COPY deploy/nginx/nginx.conf /etc/nginx/nginx.conf
COPY deploy/nginx/proxy_api.conf deploy/nginx/security_headers.conf /etc/nginx/
COPY --chmod=755 deploy/nginx/40-tls.sh /docker-entrypoint.d/40-tls.sh
COPY --from=web /web/dist /usr/share/nginx/html
EXPOSE 8080 8443
