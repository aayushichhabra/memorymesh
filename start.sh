#!/bin/bash
# MemoryMesh - Quick Start Script
# Run this after cloning the repo

set -e

echo "🚀 MemoryMesh Quick Start"
echo "========================="

# Check prerequisites
echo "📋 Checking prerequisites..."

if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3.11+ not found. Please install Python first."
    exit 1
fi

if ! command -v node &> /dev/null; then
    echo "❌ Node.js 18+ not found. Please install Node.js first."
    exit 1
fi

echo "✅ Prerequisites OK"

# Backend setup
echo ""
echo "🔧 Setting up backend..."
cd memorymesh

if [ ! -d "venv" ]; then
    echo "  Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install -q -r requirements.txt

if [ ! -f ".env" ]; then
    echo "  Creating .env (add your OPENAI_API_KEY for LLM extraction)..."
    echo "OPENAI_API_KEY=your_openai_api_key_here" > .env
fi

# Frontend setup
echo ""
echo "🔧 Setting up frontend..."
cd ../frontend

if [ ! -d "node_modules" ]; then
    echo "  Installing npm dependencies..."
    npm install --silent
fi

echo ""
echo "✅ Setup complete!"
echo ""
echo "To run MemoryMesh:"
echo ""
echo "  Terminal 1 (Backend):"
echo "    cd memorymesh && source venv/bin/activate && python3 -m uvicorn main:app --host 0.0.0.0 --port 8000"
echo ""
echo "  Terminal 2 (Frontend):"
echo "    cd frontend && npm run dev"
echo ""
echo "  Then open: http://localhost:5173"
echo ""
echo "  Or run the demo script:"
echo "    cd memorymesh && source venv/bin/activate && python3 demo.py"
echo ""