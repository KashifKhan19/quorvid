# Multi-stage: build the static frontend, then serve it (and reverse-proxy the
# backend) from one nginx container -- this is what makes the frontend and
# backend genuinely same-origin in production, which the Google-login session
# cookie depends on (see backend/app/config.py's GOOGLE_OAUTH_REDIRECT_URI
# comment and TODO.md's "session cookie was being silently dropped" writeup for
# the full story of why this matters, not just convenience).
FROM node:20-slim AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
