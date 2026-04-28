# Montessori Learning Manager - Admin Dashboard Guide

## Features

### Admin Dashboard (`/admin`)
Access the admin dashboard with your token:
```
http://localhost:5000/admin?token=your-admin-token
```

### Two Main Sections

#### 1. **Montessori Packs** 📚
- **Subject Dropdown**: Select "English" or "Math" (or any `w_sub` in database)
- **Topic Dropdown**: Shows unique topics (`w_topic`) for selected subject
- **File List**: Shows all files (`w_file`) for the selected topic with display names (`w_display`)
- **Links**: Click any file to serve it from the base path

#### 2. **Montessori PDFs** 📄
- Coming soon (TBD)

## Environment Configuration

The app supports two environments with **automatic path handling**:

### Local Development
```
ENVIRONMENT=local
```
- **Base Path**: `C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\000-PUBLISHED`
- **Files served from**: `{base_path}/{w_topic}/{w_file}`
- Example: `C:\OneDrive...000-PUBLISHED\003-WP\WP-1`

### Render Deployment
```
ENVIRONMENT=render
```
- **Base Path**: `/data/packs`
- **Files served from**: `/data/packs/{w_topic}/{w_file}`
- Example: `/data/packs/003-WP/WP-1`

## Database Schema

The app uses three PostgreSQL tables in the `mm` schema:

### mm_folder
- `folder_id` (SERIAL PRIMARY KEY)
- `folder` (VARCHAR)
- `student` (VARCHAR)
- `folder_token` (VARCHAR)

### mm_work
- `w_id` (SERIAL PRIMARY KEY)
- `w_type` (VARCHAR) - "packs" or "pdf"
- `w_sub` (VARCHAR) - "English", "Math", etc.
- `w_topic` (VARCHAR) - "003-WP", "001-Addition", etc.
- `w_file` (VARCHAR) - File name
- `w_display` (VARCHAR) - Display name shown to users

### mm_folder_work
- `w_id` (INT, FK)
- `folder_id` (INT, FK)
- PRIMARY KEY (w_id, folder_id)

## API Endpoints

### Authentication
All API endpoints require a `token` query parameter.

### Get Subjects
```
GET /api/subjects?token={token}
Response: { "subjects": ["English", "Math", ...] }
```

### Get Topics by Subject
```
GET /api/topics/{subject}?token={token}
Response: { "topics": ["003-WP", "001-Addition", ...] }
```

### Get Files by Subject and Topic
```
GET /api/files/{subject}/{topic}?token={token}
Response: {
  "files": [
    {
      "w_file": "WP-1",
      "w_display": "Word Problems - Part 1",
      "path": "English/003-WP/WP-1"
    },
    ...
  ]
}
```

## Setup Instructions

### 1. Environment Setup
Create a `.env` file:
```
ENVIRONMENT=local
ADMIN_TOKEN=your-secure-token
DATABASE_URL=postgresql://user:password@localhost:5432/mm_app
FLASK_ENV=development
```

### 2. Database Setup
Run the TestData.sql script to populate the database:
```
psql -U username -d mm_app -f TestData.sql
```

### 3. Run Locally
```powershell
python app.py
```

Access: `http://localhost:5000/admin?token=your-secure-token`

### 4. Deploy to Render

Set environment variables in Render Dashboard → Environment:
```
ENVIRONMENT=render
ADMIN_TOKEN=your-secure-token
DATABASE_URL=postgresql://...
```

Upload your packs to Render Disk:
```powershell
rsync -av -e "ssh -i ~/.ssh/render_key" "C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\000-PUBLISHED\" srv-xxx@ssh.oregon.render.com:/data/packs/
```

## File Structure Example

### Local (Windows)
```
C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\000-PUBLISHED\
├── 001-Addition\
│   ├── Addition-Static-2d\
│   ├── Addition-Dynamic-3d\
│   └── ...
├── 002-Subtraction\
│   └── ...
└── 003-WP\
    ├── WP-1\
    ├── WP-2\
    └── ...
```

### Render Disk
```
/data/packs/
├── 001-Addition\
├── 002-Subtraction\
└── 003-WP\
    ├── WP-1\
    ├── WP-2\
    └── ...
```

## Security Features

- ✅ Token-based authentication
- ✅ Security headers (HSTS, X-Frame-Options, etc.)
- ✅ Path traversal prevention
- ✅ File extension whitelist
- ✅ Comprehensive error handling
- ✅ Activity logging

## Troubleshooting

### Files not showing?
1. Check database connectivity: `SELECT * FROM mm.mm_work;`
2. Verify base path exists
3. Check ENVIRONMENT variable is correct
4. Check logs for errors

### Admin page shows error?
1. Verify token is correct
2. Check DATABASE_URL
3. Ensure mm schema exists
4. Run TestData.sql again if needed

## Future Enhancements

- [ ] Montessori PDFs section
- [ ] File upload interface
- [ ] Search functionality
- [ ] User-specific permissions
- [ ] Content preview
- [ ] Analytics/usage tracking
