ARG BUILD_FROM
FROM ${BUILD_FROM}
# Python standard library only: no pip installs.
COPY server.py wasteland.py /app/
COPY www /app/www
COPY data /app/data
CMD ["/usr/bin/with-contenv", "python3", "/app/server.py"]
