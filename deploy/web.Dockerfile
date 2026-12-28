FROM node:22-slim AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web .
ENV NEXT_PUBLIC_SETU_API=/setu-api NEXT_PUBLIC_BASE_PATH=/setu NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

FROM node:22-slim
WORKDIR /web
# next start reads basePath again at runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_BASE_PATH=/setu
COPY --from=build /web ./
EXPOSE 3000
CMD ["node_modules/.bin/next", "start", "-p", "3000"]
