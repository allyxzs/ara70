FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pytest
WORKDIR /workspace
USER 65532:65532
ENTRYPOINT []
