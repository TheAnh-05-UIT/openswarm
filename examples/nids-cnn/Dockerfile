# NIDS Flow CNN user image, arm64 + amd64: TensorFlow 2.15.1 / Keras 2.15 / numpy 1.26.4 (the
# versions nids-ml-pipeline validates and checks at start) + the OpenSwarm client + the CNN code.
#
# It is not built on han-base: that image ships numpy 2.x, and a numpy 1.26 installed over a shared
# layer cannot remove the 2.x files. This image is standalone.
#
# Build from the root of this repository, next to clones of openswarm and nids-ml-pipeline:
#   docker buildx build -f examples/nids-cnn/Dockerfile \
#     --build-context packages=../openswarm/packages --build-context nids=../nids-ml-pipeline \
#     -t han-user-nids:tf215 .
ARG PY=python:3.11.18-slim-trixie

FROM ${PY} AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
RUN python -m venv /opt/venv
# Google ships TF 2.15.1 for aarch64 as "tensorflow" (a stub that pulls tensorflow-cpu-aws) and the
# CPU-only wheel as "tensorflow-cpu" on x86_64.
ARG TARGETARCH
RUN if [ "$TARGETARCH" = "arm64" ]; then TF="tensorflow==2.15.1"; else TF="tensorflow-cpu==2.15.1"; fi \
 && /opt/venv/bin/pip install "$TF" "keras==2.15.0" "numpy==1.26.4" "h5py==3.16.0" \
 && find /opt/venv -depth \( -name tests -o -name __pycache__ -o -name '*.pyi' \) -exec rm -rf {} + 2>/dev/null; true
COPY --from=packages openswarm-merge /tmp/p/openswarm-merge
COPY --from=packages openswarm-sl /tmp/p/openswarm-sl
COPY --from=packages openswarm-client /tmp/p/openswarm-client
RUN rm -rf /tmp/p/*/build /tmp/p/*/*.egg-info \
 && /opt/venv/bin/pip install --no-deps /tmp/p/openswarm-merge "/tmp/p/openswarm-sl" /tmp/p/openswarm-client \
 && /opt/venv/bin/pip install "httpx>=0.27" "safetensors>=0.4"

FROM ${PY}
COPY --from=build /opt/venv /opt/venv
COPY --from=nids src/nids_ml /opt/nids/nids_ml
COPY examples/nids-cnn/train_cnn_swarm.py /app/train.py
ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/opt/nids PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    TF_CPP_MIN_LOG_LEVEL=2 TF_ENABLE_ONEDNN_OPTS=0 OMP_NUM_THREADS=1
WORKDIR /app
CMD ["python", "/app/train.py"]
LABEL org.opencontainers.image.title="openswarm-user-nids"
