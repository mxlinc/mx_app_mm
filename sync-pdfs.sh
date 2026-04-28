#!/bin/bash

# Sync local PDFs to Render server
# Usage: ./sync-pdfs.sh [source_dir] [remote_path]

set -e

# Configuration
SOURCE_DIR="${1:-/c/OneDrive--MEInc/OneDrive/0000 - Montessori Online}"
REMOTE_HOST="srv-d7nefdok1i2s739k466g@ssh.oregon.render.com"
REMOTE_PATH="${2:-/data}"
SSH_KEY="$HOME/.ssh/render_key"
SOURCE_FOLDER="pdfs"

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${YELLOW}📦 Syncing PDFs to Render...${NC}"
echo "Source: $SOURCE_DIR/$SOURCE_FOLDER"
echo "Remote: $REMOTE_HOST:$REMOTE_PATH/$SOURCE_FOLDER"
echo ""

# Validate source exists
if [ ! -d "$SOURCE_DIR/$SOURCE_FOLDER" ]; then
    echo -e "${RED}❌ Error: Source directory not found: $SOURCE_DIR/$SOURCE_FOLDER${NC}"
    exit 1
fi

# Validate SSH key exists
if [ ! -f "$SSH_KEY" ]; then
    echo -e "${RED}❌ Error: SSH key not found: $SSH_KEY${NC}"
    exit 1
fi

# Run the tar+SSH sync
echo -e "${YELLOW}Starting transfer...${NC}"
tar -czf - -C "$SOURCE_DIR" "$SOURCE_FOLDER" | \
    ssh -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -i "$SSH_KEY" \
        "$REMOTE_HOST" \
        "cd $REMOTE_PATH && tar -xzf -"

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Sync completed successfully!${NC}"
else
    echo -e "${RED}❌ Sync failed!${NC}"
    exit 1
fi
