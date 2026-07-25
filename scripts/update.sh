#!/bin/bash

# ==============================================================================
# Enterprise Gateway Update Script
# ==============================================================================
# This script securely updates all dockerized components of the smart gateway.
# It pulls the latest images and restarts the containers with minimal downtime.
# 
# Usage: ./update.sh
# ==============================================================================

TARGET_DIR="/opt/awg-gate"

echo "============================================================"
echo "Starting gateway infrastructure update"
echo "Target directory: $TARGET_DIR"
echo "============================================================"

if [ ! -d "$TARGET_DIR" ]; then
    echo "Error: Directory $TARGET_DIR does not exist. Is the gateway installed?"
    exit 1
fi

cd "$TARGET_DIR" || exit 1

echo "[1/3] Pulling latest infrastructure images..."
docker compose pull

echo "[2/3] Rebuilding custom gateway nodes..."
docker compose build

echo "[3/3] Restarting services with new images..."
docker compose up -d

echo "============================================================"
echo "Update completed successfully!"
echo "Check gateway status with: cd $TARGET_DIR && docker compose ps"
echo "============================================================"
