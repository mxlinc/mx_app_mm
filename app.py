import os
import logging
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables from .env file FIRST
load_dotenv()

from flask import Flask, send_from_directory, request, jsonify, render_template_string, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# Initialize database
db = SQLAlchemy(app)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Admin token (should be moved to environment variable)
ADMIN_TOKEN = os.environ.get('ADMIN_TOKEN', 'Yabu18300381Neole1x!').strip()

# Environment-based path configuration
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'local')  # 'local' or 'render'

# Base paths by environment - PACKS
BASE_PATHS = {
    'local': r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\000-PUBLISHED',
    'render': '/data/packs'
}

# Base paths by environment - PDFs
BASE_PATHS_PDF = {
    'local': r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\pdfs',
    'render': '/data/pdfs'
}

BASE_PATH = BASE_PATHS.get(ENVIRONMENT, BASE_PATHS['local'])
BASE_PATH_PDF = BASE_PATHS_PDF.get(ENVIRONMENT, BASE_PATHS_PDF['local'])

logger.info(f"Environment: {ENVIRONMENT}")
logger.info(f"Base path (packs): {BASE_PATH}")
logger.info(f"Base path (pdfs): {BASE_PATH_PDF}")

# Allowed file extensions for packages
ALLOWED_EXTENSIONS = {
    # Documents
    '.pdf', '.zip', '.tar', '.gz', '.rar',
    # Web assets
    '.html', '.htm', '.css', '.js', '.json', '.xml', '.svg',
    # Images
    '.png', '.jpg', '.jpeg', '.gif', '.ico', '.webp', '.bmp',
    # Media
    '.mp4', '.mp3', '.webm', '.ogg', '.wav', '.m4a',
    # Fonts
    '.woff', '.woff2', '.ttf', '.eot', '.otf',
    # Source maps
    '.map',
    # Data
    '.txt', '.csv', '.xml', '.yaml', '.yml'
}
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB

# Database Models
class MmWork(db.Model):
    __tablename__ = 'mm_work'
    __table_args__ = {'schema': 'mm'}
    
    w_id = db.Column(db.Integer, primary_key=True)
    w_type = db.Column(db.String(100))
    w_sub = db.Column(db.String(100))
    w_topic = db.Column(db.String(100))
    w_file = db.Column(db.String(255))
    w_display = db.Column(db.String(255))
    
    def to_dict(self):
        return {
            'w_id': self.w_id,
            'w_type': self.w_type,
            'w_sub': self.w_sub,
            'w_topic': self.w_topic,
            'w_file': self.w_file,
            'w_display': self.w_display
        }

# Security headers middleware
@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

# Error handlers
@app.errorhandler(404)
def not_found(error):
    logger.warning(f"404 Error: {request.path}")
    return jsonify({'error': 'Resource not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"500 Error: {str(error)}")
    return jsonify({'error': 'Internal server error'}), 500

@app.errorhandler(403)
def forbidden(error):
    return jsonify({'error': 'Forbidden - Access denied'}), 403

def validate_token(token):
    """Validate admin token"""
    if not token:
        return False
    return token.strip() == ADMIN_TOKEN

def is_allowed_file(filename):
    """Check if file has allowed extension"""
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS

def _serve_file(filename, base_path, file_type='package'):
    """Internal helper to serve files with validation - serves index.html for directories"""
    try:
        # Security: Prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            logger.warning(f"Attempted path traversal: {filename}")
            return jsonify({'error': 'Invalid file path'}), 400
        
        # Resolve the full path using base_path
        file_path = Path(base_path) / filename
        
        # Additional security: Ensure the path is still within base_path
        try:
            file_path.resolve().relative_to(Path(base_path).resolve())
        except ValueError:
            logger.warning(f"Attempted path outside base_path: {filename}")
            return jsonify({'error': 'Invalid file path'}), 400
        
        # Check if path is a directory
        if file_path.is_dir():
            # If URL doesn't end with slash, redirect to add it
            if not request.path.endswith('/'):
                logger.info(f"Redirecting to URL with trailing slash: {filename}")
                return redirect(request.path + '/')
            
            # Look for index.html in the directory
            index_path = file_path / 'index.html'
            if index_path.exists():
                logger.info(f"Serving index.html from directory: {filename}")
                return send_from_directory(str(file_path), 'index.html')
            else:
                logger.warning(f"No index.html found in directory: {filename}")
                return jsonify({'error': 'No index.html found in this folder'}), 404
        
        # For files, validate file extension
        if not is_allowed_file(filename):
            logger.warning(f"Attempted access to non-allowed file: {filename}")
            return jsonify({'error': 'File type not allowed'}), 403
        
        # Check if file exists
        if not file_path.exists():
            logger.warning(f"File not found: {filename}")
            return jsonify({'error': 'File not found'}), 404
        
        logger.info(f"Serving {file_type}: {filename}")
        return send_from_directory(str(file_path.parent), file_path.name)
    
    except Exception as e:
        logger.error(f"Error serving {file_type} {filename}: {str(e)}")
        return jsonify({'error': 'Error serving file'}), 500

# Serve static packages (packs)
@app.route('/packages/packs/<path:filename>')
def serve_package(filename):
    """Serve pack files from packs directory"""
    return _serve_file(filename, BASE_PATH, 'pack')

# Serve static packages (PDFs)
@app.route('/packages/pdfs/<path:filename>')
def serve_pdfs(filename):
    """Serve PDF files from pdfs directory"""
    return _serve_file(filename, BASE_PATH_PDF, 'pdf')

@app.route('/')
def index():
    """Home page"""
    return jsonify({
        'name': 'MM Package Server',
        'status': 'running',
        'version': '1.0'
    }), 200

@app.route('/admin', methods=['GET'])
def admin():
    """Admin dashboard - requires valid token"""
    try:
        # Get token from query parameter or Authorization header
        token = request.args.get('token', '').strip()
        if not token:
            token = request.headers.get('Authorization', '').replace('Bearer ', '').strip()
        
        # Validate token
        if not validate_token(token):
            logger.warning(f"Unauthorized admin access attempt from {request.remote_addr}")
            return jsonify({'error': 'Unauthorized - Invalid or missing token'}), 401
        
        logger.info(f"Admin access granted from {request.remote_addr}")
        
        # Render admin dashboard HTML
        html = render_template_string(ADMIN_DASHBOARD_HTML, environment=ENVIRONMENT)
        return html, 200
    
    except Exception as e:
        logger.error(f"Admin route error: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/api/subjects', methods=['GET'])
def get_subjects():
    """Get unique w_sub values (English, Math, etc.) filtered by w_type"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        w_type = request.args.get('w_type', 'packs').strip()
        subjects = db.session.query(MmWork.w_sub).filter(MmWork.w_type == w_type).distinct().all()
        return jsonify({'subjects': [s[0] for s in subjects if s[0]]}), 200
    except Exception as e:
        logger.error(f"Error fetching subjects: {str(e)}")
        return jsonify({'error': 'Error fetching subjects'}), 500

@app.route('/api/topics/<subject>', methods=['GET'])
def get_topics(subject):
    """Get unique w_topic values for a given subject, filtered by w_type"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        w_type = request.args.get('w_type', 'packs').strip()
        topics = db.session.query(MmWork.w_topic).filter(
            MmWork.w_sub == subject,
            MmWork.w_type == w_type
        ).distinct().all()
        
        return jsonify({'topics': [t[0] for t in topics if t[0]]}), 200
    except Exception as e:
        logger.error(f"Error fetching topics: {str(e)}")
        return jsonify({'error': 'Error fetching topics'}), 500

@app.route('/api/files/<subject>/<topic>', methods=['GET'])
def get_files(subject, topic):
    """Get w_file entries for a given subject and topic, filtered by w_type"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        w_type = request.args.get('w_type', 'packs').strip()
        files = db.session.query(MmWork).filter(
            MmWork.w_sub == subject,
            MmWork.w_topic == topic,
            MmWork.w_type == w_type
        ).all()
        
        file_list = [{
            'w_file': f.w_file,
            'w_display': f.w_display,
            'path': f'{w_type}/{subject}/{topic}/{f.w_file}'
        } for f in files]
        
        return jsonify({'files': file_list}), 200
    except Exception as e:
        logger.error(f"Error fetching files: {str(e)}")
        return jsonify({'error': 'Error fetching files'}), 500

@app.route('/health')
def health_check():
    """Health check endpoint for deployment monitoring"""
    return jsonify({'status': 'healthy', 'service': 'mm_app'}), 200

# Admin Dashboard HTML Template
ADMIN_DASHBOARD_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Montessori Manager - Admin Dashboard</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { text-align: center; color: white; margin-bottom: 40px; }
        .header h1 { font-size: 2.5em; margin-bottom: 10px; }
        .header p { font-size: 1.1em; opacity: 0.9; }
        .dashboard { display: grid; grid-template-columns: 1fr 1fr; gap: 30px; }
        .panel { background: white; border-radius: 10px; padding: 30px; box-shadow: 0 10px 30px rgba(0,0,0,0.3); }
        .panel h2 { color: #667eea; margin-bottom: 20px; font-size: 1.8em; }
        .panel-content { margin-top: 20px; }
        .form-group { margin-bottom: 20px; }
        .form-group label { display: block; margin-bottom: 8px; color: #333; font-weight: 600; }
        .form-group select { width: 100%; padding: 10px; border: 2px solid #ddd; border-radius: 5px; font-size: 1em; }
        .form-group select:focus { outline: none; border-color: #667eea; }
        .file-list { margin-top: 20px; max-height: 400px; overflow-y: auto; }
        .file-item { background: #f5f5f5; padding: 15px; margin-bottom: 10px; border-radius: 5px; border-left: 4px solid #667eea; }
        .file-item a { color: #667eea; text-decoration: none; font-weight: 600; }
        .file-item a:hover { text-decoration: underline; }
        .file-name { color: #666; font-size: 0.9em; margin-top: 5px; }
        .loading { color: #999; font-size: 0.9em; }
        .error { color: #e74c3c; background: #fadbd8; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .placeholder { color: #999; font-style: italic; }
        @media (max-width: 768px) { 
            .dashboard { grid-template-columns: 1fr; }
            .header h1 { font-size: 1.8em; }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>👋 Welcome Admin!</h1>
            <p>Montessori Learning Manager - Content Library</p>
        </div>
        
        <div class="dashboard">
            <!-- Montessori Packs Section -->
            <div class="panel">
                <h2>📚 Montessori Packs</h2>
                <div class="panel-content">
                    <div class="form-group">
                        <label for="packSubject">Subject:</label>
                        <select id="packSubject" onchange="updatePackTopics()">
                            <option value="">-- Select Subject --</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label for="packTopic">Topic:</label>
                        <select id="packTopic" onchange="updatePackFiles()" disabled>
                            <option value="">-- Select Topic --</option>
                        </select>
                    </div>
                    
                    <div id="packFileList" class="file-list">
                        <p class="placeholder">Select a subject and topic to view files</p>
                    </div>
                </div>
            </div>
            
            <!-- Montessori PDFs Section -->
            <div class="panel">
                <h2>📄 Montessori PDFs</h2>
                <div class="panel-content">
                    <div class="form-group">
                        <label for="pdfSubject">Subject:</label>
                        <select id="pdfSubject" onchange="updatePdfTopics()">
                            <option value="">-- Select Subject --</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label for="pdfTopic">Topic:</label>
                        <select id="pdfTopic" onchange="updatePdfFiles()" disabled>
                            <option value="">-- Select Topic --</option>
                        </select>
                    </div>
                    
                    <div id="pdfFileList" class="file-list">
                        <p class="placeholder">Select a subject and topic to view files</p>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        const token = new URLSearchParams(window.location.search).get('token');
        
        // ===== PACKS PANEL =====
        async function updatePackSubjects() {
            try {
                const res = await fetch(`/api/subjects?token=${token}&w_type=packs`);
                const data = await res.json();
                const select = document.getElementById('packSubject');
                
                data.subjects.forEach(subject => {
                    const option = document.createElement('option');
                    option.value = subject;
                    option.textContent = subject.charAt(0).toUpperCase() + subject.slice(1);
                    select.appendChild(option);
                });
            } catch (e) {
                console.error('Error loading pack subjects:', e);
            }
        }
        
        async function updatePackTopics() {
            const subject = document.getElementById('packSubject').value;
            const topicSelect = document.getElementById('packTopic');
            topicSelect.innerHTML = '<option value="">-- Select Topic --</option>';
            topicSelect.disabled = !subject;
            document.getElementById('packFileList').innerHTML = '<p class="placeholder">Select a topic to view files</p>';
            
            if (!subject) return;
            
            try {
                const res = await fetch(`/api/topics/${subject}?token=${token}&w_type=packs`);
                const data = await res.json();
                
                data.topics.forEach(topic => {
                    const option = document.createElement('option');
                    option.value = topic;
                    option.textContent = topic;
                    topicSelect.appendChild(option);
                });
            } catch (e) {
                console.error('Error loading pack topics:', e);
            }
        }
        
        async function updatePackFiles() {
            const subject = document.getElementById('packSubject').value;
            const topic = document.getElementById('packTopic').value;
            const fileList = document.getElementById('packFileList');
            
            if (!subject || !topic) {
                fileList.innerHTML = '<p class="placeholder">Select a topic to view files</p>';
                return;
            }
            
            fileList.innerHTML = '<p class="loading">Loading files...</p>';
            
            try {
                const res = await fetch(`/api/files/${subject}/${topic}?token=${token}&w_type=packs`);
                const data = await res.json();
                
                if (data.files.length === 0) {
                    fileList.innerHTML = '<p class="placeholder">No files found for this topic</p>';
                    return;
                }
                
                fileList.innerHTML = data.files.map(file => `
                    <div class="file-item">
                        <a href="/packages/${file.path}" target="_blank">${file.w_display}</a>
                        <div class="file-name">${file.w_file}</div>
                    </div>
                `).join('');
            } catch (e) {
                fileList.innerHTML = `<div class="error">Error loading files: ${e.message}</div>`;
                console.error('Error loading pack files:', e);
            }
        }
        
        // ===== PDFS PANEL =====
        async function updatePdfSubjects() {
            try {
                const res = await fetch(`/api/subjects?token=${token}&w_type=pdfs`);
                const data = await res.json();
                const select = document.getElementById('pdfSubject');
                
                data.subjects.forEach(subject => {
                    const option = document.createElement('option');
                    option.value = subject;
                    option.textContent = subject.charAt(0).toUpperCase() + subject.slice(1);
                    select.appendChild(option);
                });
            } catch (e) {
                console.error('Error loading PDF subjects:', e);
            }
        }
        
        async function updatePdfTopics() {
            const subject = document.getElementById('pdfSubject').value;
            const topicSelect = document.getElementById('pdfTopic');
            topicSelect.innerHTML = '<option value="">-- Select Topic --</option>';
            topicSelect.disabled = !subject;
            document.getElementById('pdfFileList').innerHTML = '<p class="placeholder">Select a topic to view files</p>';
            
            if (!subject) return;
            
            try {
                const res = await fetch(`/api/topics/${subject}?token=${token}&w_type=pdfs`);
                const data = await res.json();
                
                data.topics.forEach(topic => {
                    const option = document.createElement('option');
                    option.value = topic;
                    option.textContent = topic;
                    topicSelect.appendChild(option);
                });
            } catch (e) {
                console.error('Error loading PDF topics:', e);
            }
        }
        
        async function updatePdfFiles() {
            const subject = document.getElementById('pdfSubject').value;
            const topic = document.getElementById('pdfTopic').value;
            const fileList = document.getElementById('pdfFileList');
            
            if (!subject || !topic) {
                fileList.innerHTML = '<p class="placeholder">Select a topic to view files</p>';
                return;
            }
            
            fileList.innerHTML = '<p class="loading">Loading files...</p>';
            
            try {
                const res = await fetch(`/api/files/${subject}/${topic}?token=${token}&w_type=pdfs`);
                const data = await res.json();
                
                if (data.files.length === 0) {
                    fileList.innerHTML = '<p class="placeholder">No files found for this topic</p>';
                    return;
                }
                
                fileList.innerHTML = data.files.map(file => `
                    <div class="file-item">
                        <a href="/packages/${file.path}" target="_blank">${file.w_display}</a>
                        <div class="file-name">${file.w_file}</div>
                    </div>
                `).join('');
            } catch (e) {
                fileList.innerHTML = `<div class="error">Error loading files: ${e.message}</div>`;
                console.error('Error loading PDF files:', e);
            }
        }
        
        // Initialize both panels
        updatePackSubjects();
        updatePdfSubjects();
    </script>
</body>
</html>
'''

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV', 'production') == 'development'
    
    logger.info(f"Starting MM Package Server on port {port}")
    logger.info(f"Debug mode: {debug}")
    
    app.run(debug=debug, host='0.0.0.0', port=port)
