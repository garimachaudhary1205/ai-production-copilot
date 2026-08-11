# ---------- Build stage ----------
FROM node:20-alpine AS build
WORKDIR /app

# Install dependencies (leverage layer caching)
COPY package.json package-lock.json* ./
RUN npm install

# Build the production bundle
COPY . .
RUN npm run build

# ---------- Serve stage ----------
FROM nginx:1.27-alpine AS serve

# SPA + API proxy config
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Static build output
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 3000
CMD ["nginx", "-g", "daemon off;"]
