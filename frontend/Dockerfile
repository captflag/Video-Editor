# Optional Dockerfile for the frontend (for local development with Expo)
FROM node:18
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
EXPOSE 19000
CMD ["npm", "start"]