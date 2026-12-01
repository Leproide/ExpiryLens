# ExpiryLens server image - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
#
# Read-only image: Python packages, the bundled server code
# (/opt/expirylens/bundle), the launcher and the trusted update key. Runtime
# data goes to /data and web-installed code versions to /app (bind mounts).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    TMPDIR=/data/.tmp \
    EXPIRYLENS_APP_ROOT=/app \
    EXPIRYLENS_BUNDLE=/opt/expirylens/bundle

COPY requirements.lock /opt/expirylens/requirements.lock
# Every wheel pinned by SHA-256 (the same lock is signed into update packages).
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /opt/expirylens/requirements.lock \
 && useradd --uid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app \
 && mkdir -p /data /app /etc/expirylens \
 && chown app:app /data /app

COPY update.pub /etc/expirylens/update.pub
COPY app.py catalog_update.py off_feed.py i18n.py version.py package.py launcher.py selfupdate.py totp.py adminctl.py \
     index.html console.js requirements.lock /opt/expirylens/bundle/
ARG VERSION=dev
RUN printf '%s\n' "$VERSION" > /etc/expirylens/image-version && chmod -R a=rX /opt/expirylens /etc/expirylens
LABEL org.opencontainers.image.version=$VERSION \
      org.opencontainers.image.title="ExpiryLens server" \
      org.opencontainers.image.licenses="GPL-3.0-or-later"

USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=6 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
CMD ["python", "/opt/expirylens/bundle/launcher.py"]
