ARG BUILD_FROM
FROM $BUILD_FROM

# Passed by the Supervisor when it builds the add-on
ARG BUILD_VERSION=dev

LABEL maintainer="João Loureiro <joaofl@gmail.com>"

ENV LANG=C.UTF-8 \
    ADDON_VERSION=${BUILD_VERSION}

# Install requirements for add-on (bash and bashio come with the base image)
RUN apk add --no-cache python3 py3-paho-mqtt

COPY source/ /opt/telegraf2hassio/
COPY run.sh /
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
