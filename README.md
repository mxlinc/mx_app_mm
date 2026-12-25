# MM Package Server

A simple Flask webservice that serves static HTML5 Montessori Material packages to students.

## Integrated catalog manager

The `mx-work` catalog manager is mounted at `/work/` in the same Flask service.
It uses the `work` PostgreSQL schema while the existing Montessori Manager uses
the `mm` schema.

Access starts from the admin dashboard with the same `ADMIN_TOKEN`. On Render,
the catalog reads and writes the same persistent disk:

```text
CATALOG_DIR=/data/catalog
```

Required disk folders:

```text
/data/catalog/english/thumbnails
/data/catalog/math/thumbnails
```

## Sync the catalog to Render

The catalog is registered locally and then mirrored to the same Render disk
used by `mx_app_mm`. Preview the exact transfer first:

```bash
wsl bash /mnt/c/Projects/mx_app_mm/sync-render-catalog.sh --dry-run
```

The command first reads `work.pdf_deletions` and previews explicit PDF/thumbnail
deletions made on Render. With `--apply`, those exact local OneDrive files are
removed before missing/changed catalog files are uploaded. Arbitrary missing
database rows are never treated as deletions.

After review, apply it:

```bash
wsl bash /mnt/c/Projects/mx_app_mm/sync-render-catalog.sh --apply
```

To transfer all PDFs and Math thumbnails first, while skipping roughly 1475
English thumbnail files, use:

```bash
wsl bash /mnt/c/Projects/mx_app_mm/sync-render-catalog.sh --dry-run --without-english-thumbnails
wsl bash /mnt/c/Projects/mx_app_mm/sync-render-catalog.sh --apply --without-english-thumbnails
```

Deletion is intentionally disabled by default. To reconcile reviewed local
deletions, preview and then explicitly apply with `--delete`.

The existing `/`, `/users`, `/assign`, `/folder/<token>`, `/packages/...`, and
`/health` routes are unchanged.

## Features
- Serves static HTML5 packages from `/packages` directory
- Shares database with main mx_app
- Minimal footprint, fast deployment

## Local Setup

```bash
pip install -r requirements.txt
python app.py
```

## Deployment on Render

1. Connect GitHub repository
2. Set environment variables:
   - `DATABASE_URL`: PostgreSQL connection string
   - `SECRET_KEY`: Application secret key
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`

## Package Structure

Place HTML5 packages in the `packages/` directory:

```
packages/
├── Nto5/
│   └── index.html
├── AtoZ/
│   └── index.html
```

Access via: `https://your-domain.com/packages/Nto5/index.html`
