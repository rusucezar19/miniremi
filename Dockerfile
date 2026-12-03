# Certificate Tracker: small Python image, runs as a non-root user.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATA_DIR=/data \
    PORT=8080

WORKDIR /srv
COPY requirements.txt .
RUN pip install --root-user-action=ignore -r requirements.txt \
 && useradd --uid 1000 --user-group --no-create-home --shell /usr/sbin/nologin app \
 && mkdir -p /data && chown app:app /data

# Set by the release workflow from the git tag (e.g. 1.2.3); "dev" for local builds.
# Declared after the pip install so a new version does not invalidate that layer.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
LABEL org.opencontainers.image.title="Certificate Tracker" \
      org.opencontainers.image.version=$APP_VERSION

COPY app ./app
# Files copied to a NAS share often lose "read for everyone"; the app runs as a non-root user.
RUN chmod -R a+rX /srv/app

USER 1000:1000
EXPOSE 8080
VOLUME ["/data"]

HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT','8080'), timeout=4)" || exit 1

CMD ["python", "-m", "app"]
