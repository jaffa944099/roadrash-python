#!/bin/bash
# Launcher script - runs Road Rash 3D directly or opens the Game Launcher
cd "$(dirname "$0")"

if [ -x "venv/bin/python" ]; then
    PYTHON="venv/bin/python"
elif [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

if [ "$1" = "--launcher" ]; then
    PYTHONPATH=src "$PYTHON" src/main.py
else
    PYTHONPATH=src "$PYTHON" src/roadrash.py
fi
