#!/bin/bash

clear

echo "=================================================="
echo "🏠 SMART HOME AUTOMATION SYSTEM (MAC i7)"
echo "=================================================="
echo ""

if ! command -v psql &> /dev/null; then
    echo "⚠️ PostgreSQL not found! Install with: brew install postgresql@14"
    exit 1
fi

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "Installing required Mac dependencies..."
pip install --upgrade pip
pip install Flask==3.1.2 opencv-python==4.10.0.84 numpy==2.1.3 psycopg2-binary==2.9.10 Flask-SQLAlchemy==3.1.1

echo "Setting up PostgreSQL database..."
psql -U $USER -d postgres -c "CREATE DATABASE smarthome_db;" 2>/dev/null
psql -U $USER -d postgres -c "CREATE USER apple WITH PASSWORD 'Password@633';" 2>/dev/null
psql -U $USER -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE smarthome_db TO apple;" 2>/dev/null

echo "Starting System..."
sleep 2
open http://localhost:5051 &

python3 app.py