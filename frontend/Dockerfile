FROM nginx:alpine

# Copy the source HTML to a template location
COPY index.html /etc/nginx/templates/index.html.template

# Default backend URL (can be overridden at runtime)
ENV BACKEND_URL=http://localhost:8080

# Use a custom entrypoint script to substitute variables
CMD ["/bin/sh", "-c", "envsubst '${BACKEND_URL}' < /etc/nginx/templates/index.html.template > /usr/share/nginx/html/index.html && exec nginx -g 'daemon off;'"]

EXPOSE 80
