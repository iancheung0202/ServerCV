FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

RUN useradd --create-home --uid 10001 app
USER app

WORKDIR /srv/ServerCV
CMD ["sh", "-c", "exec gunicorn main:app --workers 2 --bind 0.0.0.0:$PORT --access-logfile - --access-logformat '%(h)s %(m)s %(U)s %(s)s %(b)s'"]
