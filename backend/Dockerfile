# Build the same Python 3.12 runtime used by local development.
FROM python:3.12-slim

# Avoid bytecode files and flush logs so container output is immediately useful.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Keep application files in one predictable container directory.
WORKDIR /app

# Install only the pinned application dependency set before copying source code.
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the backend, migration environment, and static browser assets.
COPY backend/app ./app
COPY backend/alembic.ini ./alembic.ini
COPY backend/migrations ./migrations
RUN mkdir -p /app/static
COPY index.html style.css app.js ./static/

# Run without root privileges so a web request cannot modify the image as root.
USER 10001:10001

# Publish the FastAPI port used by the local demo.
EXPOSE 8000

# Start the application entry point through Uvicorn.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
