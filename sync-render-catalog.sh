#!/bin/bash

# Incremental sync of the local mx-work catalog to the mx_app_mm Render disk.
#
# Preview:
#   ./sync-render-catalog.sh --dry-run
# Live:
#   ./sync-render-catalog.sh --apply
# Live without English thumbnails:
#   ./sync-render-catalog.sh --apply --without-english-thumbnails
# Reviewed deletion:
#   ./sync-render-catalog.sh --apply --delete

set -euo pipefail

SOURCE_DIR="${SOURCE_DIR:-/mnt/c/OneDrive--MEInc/OneDrive/0000 - Montessori Online/work}"
SOURCE_FOLDER="catalog"
LOCAL_MX_WORK="${LOCAL_MX_WORK:-C:\\Projects\\mx\\mx-work}"
REMOTE_HOST="srv-d7nefdok1i2s739k466g@ssh.oregon.render.com"
REMOTE_PATH="/data"
SSH_KEY="$HOME/.ssh/render_key"

MODE="dry-run"
DELETE=""
EXCLUDE_ENGLISH_THUMBNAILS=()
for argument in "$@"; do
    case "$argument" in
        --apply)
            MODE="apply"
            ;;
        --dry-run)
            MODE="dry-run"
            ;;
        --delete)
            DELETE="--delete --delete-delay"
            ;;
        --without-english-thumbnails)
            EXCLUDE_ENGLISH_THUMBNAILS=(--exclude "thumbnails/")
            ;;
        *)
            echo "Unknown argument: $argument"
            echo "Usage: $0 [--dry-run|--apply] [--delete] [--without-english-thumbnails]"
            exit 2
            ;;
    esac
done

source_root="$SOURCE_DIR/$SOURCE_FOLDER"
if [ ! -d "$source_root/english" ] || [ ! -d "$source_root/math" ]; then
    echo "Catalog source is incomplete: $source_root"
    exit 1
fi
if [ ! -f "$SSH_KEY" ]; then
    echo "SSH key not found: $SSH_KEY"
    exit 1
fi

echo "Catalog sync mode: $MODE"
echo "Local:  $source_root/{english,math}"
echo "Remote: $REMOTE_HOST:$REMOTE_PATH/catalog/{english,math}"
if [ -n "$DELETE" ]; then
    echo "Remote deletion is enabled; review the file list carefully."
fi
echo

echo "Checking explicit Render-to-local deletion tombstones..."
if [ "$MODE" = "apply" ]; then
    powershell.exe -NoProfile -Command \
        "Set-Location '$LOCAL_MX_WORK'; python .\\sync_catalog_deletions.py --apply"
else
    powershell.exe -NoProfile -Command \
        "Set-Location '$LOCAL_MX_WORK'; python .\\sync_catalog_deletions.py"
fi
echo

RSYNC_OPTIONS=(
    --archive
    --compress
    --checksum
    --itemize-changes
    --stats
    --relative
)
if [ "$MODE" = "dry-run" ]; then
    RSYNC_OPTIONS+=(--dry-run)
fi
if [ -n "$DELETE" ]; then
    RSYNC_OPTIONS+=(--delete --delete-delay)
fi

for subject in english math; do
    echo "Syncing $subject..."
    SUBJECT_OPTIONS=()
    if [ "$subject" = "english" ]; then
        SUBJECT_OPTIONS=("${EXCLUDE_ENGLISH_THUMBNAILS[@]}")
    fi
    rsync \
        "${RSYNC_OPTIONS[@]}" \
        "${SUBJECT_OPTIONS[@]}" \
        -e "ssh -i $SSH_KEY -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$HOME/.ssh/known_hosts" \
        "$source_root/./$subject/" \
        "$REMOTE_HOST:$REMOTE_PATH/catalog/"
done

if [ "$MODE" = "dry-run" ]; then
    echo
    echo "Dry run complete. Re-run with --apply after reviewing the output."
else
    echo
    echo "Catalog sync complete."
fi
