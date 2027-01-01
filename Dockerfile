FROM python:3.12-slim-bookworm AS speech_build
WORKDIR /build
COPY deploy/build_speech.py .
RUN python build_speech.py

FROM python:3.12-slim-bookworm AS py_build
WORKDIR /build
COPY deploy/requirements.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev default-libmysqlclient-dev pkg-config && \
    pip install --no-cache-dir --no-compile --prefix=/runtime -r requirements.txt

FROM node:22.23.3-alpine AS mud_assets
WORKDIR /assets
COPY deploy/webproxy/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY deploy/webproxy/vendor.mjs ./
RUN node vendor.mjs

FROM python:3.12-slim-bookworm AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends nginx libmariadb3 ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd -g 10001 evennia && useradd -m -g 10001 -u 10001 evennia
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DJANGO_SETTINGS_MODULE=server.conf.settings \
    EVENNIA_PRODUCTION=1 PYTHONPATH=/opt/evennia/mygame
WORKDIR /opt/evennia/mygame
COPY --from=py_build /runtime/ /usr/local/
COPY --from=mud_assets /assets/vendor/ /opt/evennia/deploy/webproxy/vendor/
COPY deploy/webproxy/*.conf deploy/webproxy/connection.js /opt/evennia/deploy/webproxy/
COPY deploy/runtime/*.py /opt/evennia/deploy/runtime/
COPY --from=speech_build /build/vendor/ /opt/evennia/deploy/vendor/
COPY deploy/speech/*.py /opt/evennia/deploy/speech/
COPY mygame/server/conf/rollout_gate.py /opt/evennia/deploy/rollout_gate.py
COPY deploy/check_speech_sdk.py /opt/evennia/deploy/
RUN --network=none PYTHONPATH=/opt/evennia/deploy/vendor python /opt/evennia/deploy/check_speech_sdk.py
COPY mygame/ ./
ARG GIT_COMMIT=local
ARG ROLLOUT_BASE=none
RUN printf '%s\n' "$ROLLOUT_BASE" > /opt/evennia/deploy/runtime/previous
LABEL org.opencontainers.image.revision=$GIT_COMMIT net.4mr.rollout-base=$ROLLOUT_BASE
RUN python -c 'import os,json; print(json.dumps(dict(gitCommit=os.environ["GIT_COMMIT"])))' > /opt/evennia/deploy/webproxy/version.json
RUN test ! -e server/conf/secret_settings.py && test ! -e server/evennia.db3 && \
    touch server/conf/secret_settings.py && \
    mkdir -p server/.static server/logs && chown 10001:10001 server server/.static server/logs
USER 10001:10001
RUN --network=none python /opt/evennia/deploy/runtime/build_web.py
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=8s --start-period=180s --retries=3 CMD ["python", "/opt/evennia/deploy/runtime/healthcheck.py"]
ENTRYPOINT ["python", "/opt/evennia/deploy/runtime/entrypoint.py"]
