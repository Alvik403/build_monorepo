FROM nginx:alpine

COPY . /usr/share/nginx/html/

# Копируем все HTML файлы
COPY index.html /usr/share/nginx/html/
COPY profile.html /usr/share/nginx/html/
COPY ollama.html /usr/share/nginx/html/
COPY style.css /usr/share/nginx/html/

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]