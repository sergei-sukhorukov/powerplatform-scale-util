FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
# Single threaded-process dev server: background run threads share this process.
CMD ["sh", "-c", "mkdir -p /data && python manage.py makemigrations runner --noinput && python manage.py migrate --noinput && python manage.py runserver 0.0.0.0:8000 --noreload"]
