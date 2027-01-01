# Stages: "dev" runs the Vite dev server (docker-compose.yml); the last one is the production
# web server: Caddy with the compiled UI, HTTPS and the proxy to the API (docker-compose.prod.yml).
FROM node:22-alpine AS dev

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM dev AS build
ARG VITE_DEMO_MODE=false
RUN VITE_DEMO_MODE=$VITE_DEMO_MODE npm run build

FROM caddy:2-alpine AS production
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
