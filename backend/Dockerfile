# Docker follows these steps to build a container image for the FastAPI server. It installs the
# dependencies, copies the source code and starts the web process under an unprivileged user. The database
# runs separately.
# Start from a small Linux image that already includes Python 3.12.
FROM python:3.12-slim

# Skip writing Python bytecode files and send log output immediately.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Use /app as the working folder for the commands that follow.
WORKDIR /app

# Copy the dependency list so Docker can reuse the install when only source files change.
COPY backend/requirements.txt ./requirements.txt
# Install the Python packages the server needs.
RUN pip install --no-cache-dir -r requirements.txt

# Copy the backend code into the container.
COPY backend/app ./app
# Copy the settings for the tool that updates the database structure.
COPY backend/alembic.ini ./alembic.ini
# Copy the individual database upgrades and downgrades.
COPY backend/migrations ./migrations
# Create a folder for the files the browser downloads.
RUN mkdir -p /app/static
# Copy the HTML, CSS and JavaScript into the browser assets folder.
COPY index.html style.css app.js ./static/

# Run the server with an unprivileged user and group.
USER 10001:10001

# Document that the server listens on port 8000 inside the container.
EXPOSE 8000

# Start Uvicorn, load the FastAPI app from app.main and listen on port 8000.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
