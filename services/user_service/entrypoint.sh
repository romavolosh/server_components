#!/bin/sh
set -e

echo "Running User Service migrations..."
alembic upgrade head

echo "Starting User Service gRPC..."
python grpc_server.py &

echo "Starting User Service HTTP..."
exec gunicorn --bind 0.0.0.0:8081 wsgi:app
