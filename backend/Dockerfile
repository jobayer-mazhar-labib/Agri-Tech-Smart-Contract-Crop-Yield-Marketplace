FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend

COPY backend/requirements.txt backend/requirements-ai.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# Build with --build-arg INSTALL_AI=1 to include PyTorch (CPU) for AI grading.
ARG INSTALL_AI=0
RUN if [ "$INSTALL_AI" = "1" ]; then \
      pip install --no-cache-dir -r requirements-ai.txt --index-url https://download.pytorch.org/whl/cpu; \
    fi

COPY backend/ /app/backend/
COPY ai/ /app/ai/

RUN useradd --create-home appuser && mkdir -p /app/backend/media /app/backend/staticfiles \
    && chown -R appuser /app
USER appuser

EXPOSE 8000
# Apply migrations, collect static files, then start the production server.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --timeout 120"]
