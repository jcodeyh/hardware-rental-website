FROM nginx:1.27-alpine

ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    CLIENT_UPSTREAM=http://client:3000 \
    SERVER_UPSTREAM=http://bff:8002 \
    DATA_UPSTREAM=http://dataservice:8000

RUN rm -f /etc/nginx/conf.d/default.conf
COPY templates/ /etc/nginx/templates/

EXPOSE 8080
