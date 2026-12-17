#!/bin/bash
# Exit on any error
set -e

# Activate virtual environment
if [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
elif [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo "Virtual environment not found. Please run environment setup first."
    exit 1
fi

echo "Cleaning previous builds..."
rm -rf build/ dist/

echo "Building RoadRash3D with PyInstaller..."
pyinstaller --name "RoadRash3D" \
            --onefile \
            --windowed \
            --clean \
            --paths src \
            --add-data "src/assets:assets" \
            src/roadrash.py

echo "Build complete! Executable is located at dist/RoadRash3D"
