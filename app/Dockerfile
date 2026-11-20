# One image, two uses:
#   * the dashboard (default command: Streamlit on port 8501)
#   * the pipeline job (command overridden by Terraform: python -m flights.pipeline)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # The airport map uses free Carto tiles; this placeholder only stops
    # Streamlit from asking its own servers for a Mapbox token.
    STREAMLIT_MAPBOX_TOKEN=not-used

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY flights/ flights/
COPY dashboard/ dashboard/

# Run as a non-root user
RUN useradd --create-home appuser
USER appuser

EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
