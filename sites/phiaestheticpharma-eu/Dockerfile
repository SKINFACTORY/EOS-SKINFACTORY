# Web estática PHI Aesthetic Pharma (migrada de Base44). Build en 2 etapas.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Imágenes que estaban alojadas en Base44: se descargan UNA vez al construir la imagen
RUN mkdir -p public/img && cd public/img && \
    for f in b08a72b05_240x100logo.png 47c111ca9_Neuskin.jpeg 3384f2051_javierlimavillamil.jpg 85ca0a879_carlapitarchgarcia-1.png; do \
      wget -q "https://media.base44.com/images/public/69f47093716034047de25f8d/$f" -O "$f" || exit 1; done && \
    cp b08a72b05_240x100logo.png ../favicon.png
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
