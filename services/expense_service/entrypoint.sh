#!/bin/sh
set -e

echo "Running Expense Service migrations..."
alembic upgrade head

echo "Starting Expense Service HTTP..."
exec gunicorn --bind 0.0.0.0:8080 wsgi:app
