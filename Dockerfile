FROM python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
WORKDIR /app

RUN --mount=type=bind,source=deployment,target=/mnt/ddi-deployment \
    if [ -d /mnt/ddi-deployment/wheels ]; then \
      export PIP_NO_INDEX=1 PIP_FIND_LINKS=/mnt/ddi-deployment/wheels; \
    fi && python -m pip install --no-cache-dir --only-binary=:all: --require-hashes \
      -r /mnt/ddi-deployment/requirements.txt && python -m pip check

COPY deployment/manifest.json deployment/public.sqlite deployment/
COPY deployment/gunicorn.py deployment/wsgi.py deployment/public_store.py deployment/
COPY ddi/ ddi/
COPY ui/ ui/
COPY webapp/ webapp/
COPY config/ config/
COPY rules/ rules/
COPY data/ data/
COPY models/ models/
COPY reports/ reports/
USER 10001:10001
EXPOSE 10000
CMD ["gunicorn", "-c", "deployment/gunicorn.py", "deployment.wsgi:app"]
