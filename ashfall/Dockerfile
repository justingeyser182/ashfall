ARG BUILD_FROM
FROM ${BUILD_FROM}
# Python standard library only: no pip installs.
COPY server.py /app/server.py
COPY www /app/www
CMD ["python3", "/app/server.py"]
