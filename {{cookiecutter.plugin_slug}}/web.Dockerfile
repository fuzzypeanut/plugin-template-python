# Frontend module: one signed ES module, dist/main.js. The image only carries the build output;
# tools/package.py reads dist/main.js and binds its digest into the manifest.
FROM node@sha256:49f7adaf9f1574bc45c20ea317139b39a59d7e758d0e93745e112fd85cb42623 AS build
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web ./
RUN npm run check && npm run build

FROM scratch
COPY --from=build /src/web/dist /dist
