# Container untuk menjalankan aplikasi Dash di layanan hosting mana pun (SnapDeploy, Render, dll.)
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000

COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt

COPY . .

EXPOSE 8000
# Satu worker cukup untuk demo dan hemat memori (aplikasi memakai ~230 MB)
CMD gunicorn app:server --bind 0.0.0.0:${PORT} --workers 1 --timeout 120
