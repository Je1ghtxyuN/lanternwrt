FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client traceroute ca-certificates \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 lantern \
    && install -d -o lantern -g lantern -m 0700 /data
WORKDIR /app
COPY lanternwrt ./lanternwrt
COPY LICENSE THIRD_PARTY_NOTICES.txt ./
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER lantern
EXPOSE 8787
ENTRYPOINT ["python", "-m", "lanternwrt.server", "--bind", "0.0.0.0"]
CMD ["--setup", "/data"]
