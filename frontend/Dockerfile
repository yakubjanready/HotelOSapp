# HotelOS frontend (Next.js 14, App Router). Talks only to the API gateway
# (HTTP) and the realtime gateway (WebSocket).
FROM node:20-alpine

WORKDIR /app

# Install dependencies first for layer caching.
COPY package.json package-lock.json* ./
RUN npm install

# Copy source and build the production bundle.
COPY . .
RUN npm run build

EXPOSE 3000
CMD ["npm", "run", "start"]
