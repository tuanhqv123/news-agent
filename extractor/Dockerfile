FROM node:22-slim

WORKDIR /app

# Install dependencies first to leverage Docker layer caching.
COPY package.json ./
RUN npm install --omit=dev

# Copy application source.
COPY src ./src

ENV PORT=8080
EXPOSE 8080

CMD ["node", "src/server.js"]
