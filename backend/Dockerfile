FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install pinned dependencies from verified requirements.txt
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy backend source, scripts, and tests
COPY app ./app
COPY scripts ./scripts
COPY tests ./tests
COPY pytest.ini ./

# Generate reproducible ML model, ML eval JSON, and recovery benchmark JSON
# during image build so fresh checkouts work offline without untracked joblib files.
RUN mkdir -p /app/artifacts /app/data \
    && python scripts/run_phase3_ml.py \
    && python scripts/run_phase5_benchmark.py

# Run as non-root user with writable data & artifact directories
RUN useradd --create-home --shell /bin/bash netpulse \
    && chown -R netpulse:netpulse /app/data /app/artifacts
USER netpulse

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

# Single Uvicorn worker required because SimulationRuntime holds single-process state
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
