# frontend-php — the product UI (Apache + PHP, mod_rewrite front controller).
FROM php:8.3-apache

# App lives under /var/www/html/frontend-php; docroot is its public/ dir.
ENV APACHE_DOCUMENT_ROOT=/var/www/html/frontend-php/public
RUN sed -ri 's!/var/www/html!${APACHE_DOCUMENT_ROOT}!g' /etc/apache2/sites-available/*.conf \
 && sed -ri 's!<Directory /var/www/>!<Directory ${APACHE_DOCUMENT_ROOT}>!' /etc/apache2/apache2.conf \
 && sed -ri 's!AllowOverride None!AllowOverride All!' /etc/apache2/apache2.conf \
 && a2enmod rewrite

COPY frontend-php /var/www/html/frontend-php

EXPOSE 80
