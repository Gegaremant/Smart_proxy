#!/bin/bash

# ==============================================================================
# Enterprise Gateway Migration Script
# ==============================================================================
# This script migrates the gateway configuration and internal proxy databases
# from an old gateway node to a new gateway node.
# 
# Usage: ./migrate.sh <OLD_SERVER_IP> <OLD_SERVER_USER>
# Example: ./migrate.sh 192.168.1.10 root
# ==============================================================================

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <OLD_SERVER_IP> <OLD_SERVER_USER>"
    exit 1
fi

OLD_IP=$1
OLD_USER=$2
TARGET_DIR="/opt/awg-gate"

echo "============================================================"
echo "Starting migration from $OLD_USER@$OLD_IP"
echo "Target directory: $TARGET_DIR"
echo "============================================================"

# Check if rsync is installed
if ! command -v rsync &> /dev/null; then
    echo "rsync could not be found, installing..."
    apt-get update && apt-get install -y rsync
fi

# Stop local services if they exist to prevent data corruption during sync
if [ -d "$TARGET_DIR" ]; then
    echo "Stopping existing services..."
    cd $TARGET_DIR && docker compose down
fi

# Run rsync to sync the configuration and database
echo "Synchronizing data... (You may be prompted for the old server's password)"
rsync -avzP --exclude='.git' --exclude='venv' ${OLD_USER}@${OLD_IP}:${TARGET_DIR}/ ${TARGET_DIR}/

if [ $? -eq 0 ]; then
    echo "Migration completed successfully!"
    echo "To start the gateway on the new node, run:"
    echo "cd ${TARGET_DIR} && docker compose up -d --build"
else
    echo "Error: Migration failed during rsync."
    exit 1
fi
