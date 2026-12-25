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
