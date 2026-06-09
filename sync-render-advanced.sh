#!/bin/bash

# Incremental rsync of local advanced folder to Render disk
# Only transfers new/changed files; mirrors deletes to remote.
#
# Usage:
#   ./sync-render-advanced.sh              # live sync
#   ./sync-render-advanced.sh --dry-run    # preview changes without transferring
#
# Prerequisites (WSL Ubuntu):
#   sudo apt install rsync openssh-client

set -euo pipefail

# ── Configuration ─────────────────────────────────────────────────────────────
SOURCE_DIR="${SOURCE_DIR:-/mnt/c/OneDrive--MEInc/OneDrive/0000 - Montessori Online}"
SOURCE_FOLDER="advanced"

REMOTE_HOST="srv-d7nefdok1i2s739k466g@ssh.oregon.render.com"
REMOTE_PATH="/data"
SSH_KEY="$HOME/.ssh/render_key"

# ── Colors ────────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

# ── Dry-run flag ──────────────────────────────────────────────────────────────
DRY_RUN=""
if [[ "${1:-}" == "--dry-run" ]]; then
    DRY_RUN="--dry-run"
    echo -e "${YELLOW}⚠️  DRY RUN — no files will be transferred${NC}"
fi

echo -e "${CYAN}🔄 Render rsync (advanced)${NC}"
echo "   Local : $SOURCE_DIR/$SOURCE_FOLDER"
echo "   Remote: $REMOTE_HOST:$REMOTE_PATH/$SOURCE_FOLDER"
echo ""

# ── Preflight checks ──────────────────────────────────────────────────────────
if [ ! -d "$SOURCE_DIR/$SOURCE_FOLDER" ]; then
    echo -e "${RED}❌ Source not found: $SOURCE_DIR/$SOURCE_FOLDER${NC}"
    exit 1
fi

if [ ! -f "$SSH_KEY" ]; then
    echo -e "${RED}❌ SSH key not found: $SSH_KEY${NC}"
    echo "   Copy your Render SSH key to $SSH_KEY and run: chmod 600 $SSH_KEY"
    exit 1
fi

# ── Sync ──────────────────────────────────────────────────────────────────────
rsync \
    --archive \
    --verbose \
    --compress \
    --progress \
    --delete \
    --checksum \
    $DRY_RUN \
    -e "ssh -i $SSH_KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null" \
    "$SOURCE_DIR/$SOURCE_FOLDER/" \
    "$REMOTE_HOST:$REMOTE_PATH/$SOURCE_FOLDER/"

echo ""
if [[ -n "$DRY_RUN" ]]; then
    echo -e "${YELLOW}✅ Dry run complete — re-run without --dry-run to apply${NC}"
else
    echo -e "${GREEN}✅ Sync complete!${NC}"
fi
