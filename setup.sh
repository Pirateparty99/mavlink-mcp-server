#!/bin/bash

UV_PROJ_DIR=mavlink-mcp

# Create a new directory for our project
uv init $UV_PROJ_DIR
cd $UV_PROJ_DIR

# Create virtual environment and activate it
uv venv
source .venv/bin/activate

# Install dependencies
uv add "mcp[cli]"

# Create our server file
cd ..
cp mcp-server.py $UV_PROJ_DIR
