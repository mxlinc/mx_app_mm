# MM Package Server

A simple Flask webservice that serves static HTML5 Montessori Material packages to students.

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
