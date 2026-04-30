import os
import logging
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables from .env file FIRST
load_dotenv()

from flask import Flask, send_from_directory, request, jsonify, render_template_string, render_template, redirect, url_for
from markupsafe import Markup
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

# Database Models - Users/Folders
class MmFolder(db.Model):
    __tablename__ = 'mm_folder'
    __table_args__ = {'schema': 'mm'}
    
    folder_id = db.Column(db.Integer, primary_key=True)
    folder = db.Column(db.String(255), nullable=False)
    student = db.Column(db.String(255), nullable=False)
    folder_token = db.Column(db.String(255))
    
    def to_dict(self):
        return {
            'folder_id': self.folder_id,
            'folder': self.folder,
            'student': self.student,
            'folder_token': self.folder_token
        }

# Database Models - Folder Work (junction table)
class MmFolderWork(db.Model):
    __tablename__ = 'mm_folder_work'
    __table_args__ = {'schema': 'mm'}
    
    w_id = db.Column(db.Integer, primary_key=True)
    folder_id = db.Column(db.Integer, primary_key=True)
    date_uploaded = db.Column(db.DateTime, default=datetime.utcnow)
    m_views = db.Column(db.Integer, default=0)
    
    def to_dict(self):
        return {
            'w_id': self.w_id,
            'folder_id': self.folder_id,
            'date_uploaded': self.date_uploaded.isoformat() if self.date_uploaded else None,
            'm_views': self.m_views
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

def generate_header_html(include_punchline=True, buttons_html=''):
    """
    Generate the header HTML with logo, company name, optional punchline, and optional buttons.
    
    Args:
        include_punchline (bool): Whether to include the company punchline
        buttons_html (str): HTML for header buttons/actions (should include div.header-right wrapper if needed)
    
    Returns:
        str: Complete header HTML
    """
    punchline = '<p class="header-punchline">Cultivating lifelong love for learning. Early on.</p>' if include_punchline else ''
    buttons_section = buttons_html if buttons_html else ''
    
    return f'''<div class="header">
            <img src="/static/logo.png" alt="MX Learning" class="header-logo">
            <div class="header-branding">
                <h1>Montessori Experience Inc.</h1>
                {punchline}
            </div>
            {buttons_section}
        </div>'''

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
    """Home page - redirect to users management"""
    token = request.args.get('token', '').strip()
    if token:
        return redirect(url_for('users_page', token=token))
    # No token provided, show login/info
    return jsonify({
        'name': 'Montessori Manager',
        'status': 'running',
        'info': 'Please provide a valid admin token'
    }), 200

@app.route('/admin', methods=['GET'])
def admin():
    """Repository management (PDF/Pack management) - requires valid token"""
    try:
        # Get token from query parameter or Authorization header
        token = request.args.get('token', '').strip()
        if not token:
            token = request.headers.get('Authorization', '').replace('Bearer ', '').strip()
        
        # Validate token
        if not validate_token(token):
            logger.warning(f"Unauthorized repository access attempt from {request.remote_addr}")
            return jsonify({'error': 'Unauthorized - Invalid or missing token'}), 401
        
        logger.info(f"Repository access granted from {request.remote_addr}")
        
        # Generate header without buttons
        header_html = Markup(generate_header_html(include_punchline=True, buttons_html=''))
        
        # Render repository dashboard HTML
        html = render_template_string(REPOSITORY_HTML, environment=ENVIRONMENT, header_html=header_html)
        return html, 200
    
    except Exception as e:
        logger.error(f"Repository route error: {str(e)}")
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
            'w_id': f.w_id,
            'w_file': f.w_file,
            'w_display': f.w_display,
            'path': f'{w_type}/{subject}/{topic}/{f.w_file}'
        } for f in files]
        
        return jsonify({'files': file_list}), 200
    except Exception as e:
        logger.error(f"Error fetching files: {str(e)}")
        return jsonify({'error': 'Error fetching files'}), 500

@app.route('/api/files/<int:w_id>', methods=['PUT', 'POST'])
def update_file(w_id):
    """Update w_display for a file"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        data = request.get_json()
        w_display = data.get('w_display', '').strip()
        
        if not w_display:
            return jsonify({'error': 'w_display cannot be empty'}), 400
        
        file_record = db.session.query(MmWork).filter(MmWork.w_id == w_id).first()
        if not file_record:
            return jsonify({'error': 'File not found'}), 404
        
        file_record.w_display = w_display
        db.session.commit()
        
        logger.info(f"Updated file {w_id} w_display to: {w_display}")
        return jsonify({'success': True, 'message': 'File updated successfully'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating file {w_id}: {str(e)}")
        return jsonify({'error': 'Error updating file'}), 500

@app.route('/api/upload-pdf', methods=['POST'])
def upload_pdf():
    """Upload a new PDF file"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        # Get form data
        subject = request.form.get('subject', '').strip().lower()
        topic = request.form.get('topic', '').strip()
        display_name = request.form.get('display_name', '').strip()
        
        # Validate inputs
        if not subject:
            return jsonify({'error': 'Subject is required'}), 400
        if not topic:
            return jsonify({'error': 'Topic is required'}), 400
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate file type (must be PDF)
        if not file.filename.lower().endswith('.pdf'):
            return jsonify({'error': 'Only PDF files are allowed'}), 400
        
        # Validate file size (max 50MB for PDFs)
        max_size = 50 * 1024 * 1024
        file.seek(0, 2)  # Seek to end
        file_size = file.tell()
        file.seek(0)  # Seek back to start
        
        if file_size > max_size:
            return jsonify({'error': 'File size exceeds 50MB limit'}), 400
        
        # Create directory path: pdfs/{subject}/{topic}/
        pdf_base_path = Path(BASE_PATH_PDF) / subject / topic
        
        try:
            pdf_base_path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.error(f"Error creating directory {pdf_base_path}: {str(e)}")
            return jsonify({'error': 'Error creating upload directory'}), 500
        
        # Check if file already exists
        file_path = pdf_base_path / file.filename
        if file_path.exists():
            return jsonify({'error': f'File "{file.filename}" already exists in this topic'}), 409
        
        # Save the file
        try:
            file.save(str(file_path))
            logger.info(f"Saved PDF to: {file_path}")
        except Exception as e:
            logger.error(f"Error saving file: {str(e)}")
            return jsonify({'error': 'Error saving file to disk'}), 500
        
        # Use display name if provided, otherwise use filename
        final_display_name = display_name if display_name else file.filename
        
        # Create database record
        try:
            new_work = MmWork(
                w_type='pdfs',
                w_sub=subject,
                w_topic=topic,
                w_file=file.filename,
                w_display=final_display_name
            )
            
            db.session.add(new_work)
            db.session.commit()
            
            logger.info(f"Created PDF record in database: {subject}/{topic}/{file.filename}")
            
            return jsonify({
                'success': True,
                'message': 'PDF uploaded successfully',
                'filename': file.filename,
                'display_name': final_display_name,
                'subject': subject,
                'topic': topic
            }), 200
            
        except Exception as e:
            db.session.rollback()
            # Try to delete the file if database save failed
            try:
                file_path.unlink()
            except:
                pass
            logger.error(f"Error saving to database: {str(e)}")
            return jsonify({'error': 'Error saving file metadata to database'}), 500
    
    except Exception as e:
        logger.error(f"Unexpected error in upload_pdf: {str(e)}")
        return jsonify({'error': 'An unexpected error occurred'}), 500

@app.route('/users', methods=['GET'])
def users_page():
    """Users management page (admin home) - requires valid token"""
    try:
        # Get token from query parameter or Authorization header
        token = request.args.get('token', '').strip()
        if not token:
            token = request.headers.get('Authorization', '').replace('Bearer ', '').strip()
        
        # Validate token
        if not validate_token(token):
            logger.warning(f"Unauthorized users page access attempt from {request.remote_addr}")
            return jsonify({'error': 'Unauthorized - Invalid or missing token'}), 401
        
        logger.info(f"Users page accessed from {request.remote_addr}")
        
        # Generate header without buttons
        header_html = Markup(generate_header_html(include_punchline=True, buttons_html=''))
        
        # Render users page HTML
        return render_template('users.html', header_html=header_html)
    
    except Exception as e:
        logger.error(f"Users page error: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/assign', methods=['GET'])
def assign_page():
    """Assignment page for a student"""
    try:
        # Get token from query parameter
        token = request.args.get('token', '').strip()
        folder = request.args.get('folder', '').strip()
        student = request.args.get('student', '').strip()
        
        if not token or not folder or not student:
            return jsonify({'error': 'Missing required parameters'}), 400
        
        # Validate token
        if not validate_token(token):
            logger.warning(f"Unauthorized assign page access attempt from {request.remote_addr}")
            return jsonify({'error': 'Unauthorized - Invalid or missing token'}), 401
        
        # Get folder_id from mm_folder table
        folder_record = db.session.query(MmFolder).filter(
            MmFolder.folder == folder,
            MmFolder.student == student
        ).first()
        
        if not folder_record:
            return jsonify({'error': 'Folder record not found'}), 404
        
        logger.info(f"Assign page accessed for {student} in {folder}")
        
        # Generate header with punchline but no buttons
        header_html = Markup(generate_header_html(include_punchline=True, buttons_html=''))
        
        # Render assignment page using template
        return render_template('assign.html', folder=folder, student=student, token=token, folder_id=folder_record.folder_id, header_html=header_html)
    
    except Exception as e:
        logger.error(f"Assign page error: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500

# Route: Student Folder View (via folder_token)
@app.route('/folder/<folder_token>', methods=['GET'])
def folder_view(folder_token):
    try:
        # Validate folder_token
        folder_obj = db.session.query(MmFolder).filter(
            MmFolder.folder_token == folder_token
        ).first()
        
        if not folder_obj:
            return 'Invalid or expired folder token', 401
        
        folder_name = folder_obj.folder
        student_name = folder_obj.student
        
        # Determine if independent student or folder group
        is_independent = (folder_name == student_name)
        
        if is_independent:
            # Single student view
            folder_id = folder_obj.folder_id
            
            logger.info(f"Independent student view for '{student_name}' (folder_id={folder_id})")
            
            # Get all work for this folder
            folder_work_records = db.session.query(MmFolderWork).filter(
                MmFolderWork.folder_id == folder_id
            ).order_by(MmFolderWork.date_uploaded.asc()).all()
            
            logger.info(f"Found {len(folder_work_records)} folder_work records")
            
            work_list = []
            if folder_work_records:
                work_ids = [fw.w_id for fw in folder_work_records]
                works = db.session.query(MmWork).filter(MmWork.w_id.in_(work_ids)).all()
                logger.info(f"Found {len(works)} work records")
                
                # Create a dict for quick lookup
                work_dict = {w.w_id: w for w in works}
                
                # Build work_list maintaining order
                for fw in folder_work_records:
                    if fw.w_id in work_dict:
                        work = work_dict[fw.w_id]
                        work_list.append({
                            'w_id': work.w_id,
                            'w_type': work.w_type,
                            'w_sub': work.w_sub,
                            'w_topic': work.w_topic,
                            'w_file': work.w_file,
                            'w_display': work.w_display,
                            'path': f'{work.w_type}/{work.w_sub}/{work.w_topic}/{work.w_file}',
                            'date_uploaded': fw.date_uploaded.strftime('%b %d, %Y') if fw.date_uploaded else 'N/A',
                            'folder_id': folder_id
                        })
                        logger.info(f"  {work.w_sub}: {work.w_display}")
            
            # Separate by subject
            english_work = [w for w in work_list if w['w_sub'].lower() == 'english']
            math_work = [w for w in work_list if w['w_sub'].lower() == 'math']
            
            logger.info(f"Split: {len(english_work)} English, {len(math_work)} Math")
            
            # Generate header with punchline but no buttons
            header_html = Markup(generate_header_html(include_punchline=True, buttons_html=''))
            
            return render_template('folder.html',
                                  is_single_student=True,
                                  student=student_name,
                                  english_work=english_work,
                                  math_work=math_work,
                                  folder_token=folder_token,
                                  header_html=header_html)
        else:
            # Folder group view - show all students in this folder
            all_folders = db.session.query(MmFolder).filter(
                MmFolder.folder == folder_name
            ).all()
            
            logger.info(f"Folder group view for '{folder_name}': found {len(all_folders)} students")
            
            # Generate header with punchline but no buttons
            header_html = Markup(generate_header_html(include_punchline=True, buttons_html=''))
            
            if not all_folders:
                return render_template('folder.html',
                                      is_single_student=False,
                                      folder_name=folder_name,
                                      students=[],
                                      folder_token=folder_token,
                                      header_html=header_html)
            
            students_data = []
            
            # Get ALL work for ALL folders in this group in one query
            folder_ids = [f.folder_id for f in all_folders]
            all_folder_work = db.session.query(MmFolderWork).filter(
                MmFolderWork.folder_id.in_(folder_ids)
            ).all()
            
            logger.info(f"Total folder_work records found: {len(all_folder_work)}")
            
            # Get all work IDs
            all_work_ids = [fw.w_id for fw in all_folder_work]
            logger.info(f"Work IDs in folder group: {all_work_ids}")
            
            # Get all work details in one query
            work_dict = {}
            if all_work_ids:
                works = db.session.query(MmWork).filter(MmWork.w_id.in_(all_work_ids)).all()
                logger.info(f"Found {len(works)} work records")
                for work in works:
                    work_dict[work.w_id] = work
                    logger.info(f"  Work {work.w_id}: {work.w_sub} - {work.w_display}")
            
            # Now group by folder_id and build student data
            for folder in all_folders:
                folder_id = folder.folder_id
                
                # Get work records for this specific folder
                folder_work_for_student = [fw for fw in all_folder_work if fw.folder_id == folder_id]
                logger.info(f"Folder {folder_id} ({folder.student}): {len(folder_work_for_student)} work records")
                
                work_list = []
                for fw in folder_work_for_student:
                    if fw.w_id in work_dict:
                        work = work_dict[fw.w_id]
                        work_list.append({
                            'w_id': work.w_id,
                            'w_type': work.w_type,
                            'w_sub': work.w_sub,
                            'w_topic': work.w_topic,
                            'w_file': work.w_file,
                            'w_display': work.w_display,
                            'path': f'{work.w_type}/{work.w_sub}/{work.w_topic}/{work.w_file}',
                            'date_uploaded': fw.date_uploaded.strftime('%b %d, %Y') if fw.date_uploaded else 'N/A',
                            'folder_id': folder_id
                        })
                        logger.info(f"    Added: {work.w_sub} - {work.w_display}")
                
                # Separate by subject
                english_work = [w for w in work_list if w['w_sub'].lower() == 'english']
                math_work = [w for w in work_list if w['w_sub'].lower() == 'math']
                
                logger.info(f"Folder {folder_id} ({folder.student}): {len(english_work)} English, {len(math_work)} Math")
                
                students_data.append({
                    'student': folder.student,
                    'english_work': english_work,
                    'math_work': math_work,
                    'folder_id': folder_id
                })
            
            return render_template('folder.html',
                                  is_single_student=False,
                                  folder_name=folder_name,
                                  students=students_data,
                                  folder_token=folder_token,
                                  header_html=header_html)
    except Exception as e:
        logger.error(f"Error in folder_view: {str(e)}")
        return f'Error: {str(e)}', 500

@app.route('/api/debug/users-table', methods=['GET'])
def debug_users_table():
    """Debug endpoint to see mm_folder table structure"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        # Get table metadata
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        
        # Get columns for mm_folder table
        columns = inspector.get_columns('mm_folder', schema='mm')
        
        logger.info(f"mm_folder table columns: {columns}")
        
        return jsonify({
            'table': 'mm_folder',
            'schema': 'mm',
            'columns': [{'name': col['name'], 'type': str(col['type'])} for col in columns]
        }), 200
    except Exception as e:
        logger.error(f"Error getting table info: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/users', methods=['GET', 'POST'])
def get_users():
    """Get all users from mm_folder or create a new user"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        if request.method == 'POST':
            # Create new user
            data = request.get_json()
            folder = data.get('folder', '').strip()
            student = data.get('student', '').strip()
            
            if not folder or not student:
                return jsonify({'error': 'folder and student are required'}), 400
            
            try:
                # Check if folder already exists
                existing_folder = db.session.query(MmFolder).filter(MmFolder.folder == folder).first()
                
                if existing_folder:
                    # Use existing folder's token
                    folder_token = existing_folder.folder_token
                else:
                    # Generate a random token (16 character hex string)
                    import secrets
                    folder_token = secrets.token_hex(8)
                
                new_user = MmFolder(
                    folder=folder,
                    student=student,
                    folder_token=folder_token
                )
                
                db.session.add(new_user)
                db.session.commit()
                
                logger.info(f"Created new user: folder={folder}, student={student}, token_reused={bool(existing_folder)}")
                return jsonify({
                    'success': True,
                    'message': 'User created successfully',
                    'user': new_user.to_dict()
                }), 201
            except Exception as db_error:
                db.session.rollback()
                logger.error(f"Database error creating user: {str(db_error)}")
                return jsonify({'error': f'Database error: {str(db_error)}'}), 500
        
        # GET method - get all users
        try:
            users = db.session.query(MmFolder).all()
            return jsonify({'users': [u.to_dict() for u in users]}), 200
        except Exception as query_error:
            logger.error(f"Database query error: {str(query_error)}")
            return jsonify({'error': f'Database error: {str(query_error)}'}), 500
    except Exception as e:
        logger.error(f"Error in users endpoint: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/users/<int:folder_id>', methods=['DELETE'])
def delete_user(folder_id):
    """Delete a user from mm_folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        user = db.session.query(MmFolder).filter(MmFolder.folder_id == folder_id).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        db.session.delete(user)
        db.session.commit()
        
        logger.info(f"Deleted user {folder_id}")
        return jsonify({'success': True, 'message': 'User deleted successfully'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting user {folder_id}: {str(e)}")
        return jsonify({'error': f'Error deleting user: {str(e)}'}), 500

@app.route('/api/folder-work/<int:folder_id>', methods=['GET'])
def get_folder_work(folder_id):
    """Get all work assigned to a folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        # Get all work IDs for this folder
        folder_work = db.session.query(MmFolderWork).filter(MmFolderWork.folder_id == folder_id).all()
        work_ids = [fw.w_id for fw in folder_work]
        
        # Get the full work details for these IDs
        if work_ids:
            works = db.session.query(MmWork).filter(MmWork.w_id.in_(work_ids)).all()
            return jsonify({'works': [w.to_dict() for w in works]}), 200
        else:
            return jsonify({'works': []}), 200
    except Exception as e:
        logger.error(f"Error fetching folder work: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/folder-work', methods=['POST'])
def add_folder_work():
    """Add a work item to a folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        data = request.get_json()
        folder_id = data.get('folder_id')
        w_id = data.get('w_id')
        
        if not folder_id or not w_id:
            return jsonify({'error': 'folder_id and w_id are required'}), 400
        
        # Check if work already exists for this folder
        existing = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        
        if existing:
            return jsonify({'error': 'This work is already assigned to this folder'}), 400
        
        # Check if work exists
        work = db.session.query(MmWork).filter(MmWork.w_id == w_id).first()
        if not work:
            return jsonify({'error': 'Work not found'}), 404
        
        # Add the work
        folder_work = MmFolderWork(folder_id=folder_id, w_id=w_id)
        db.session.add(folder_work)
        db.session.commit()
        
        logger.info(f"Added work {w_id} to folder {folder_id}")
        return jsonify({'success': True, 'message': 'Work added successfully', 'work': work.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error adding folder work: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/api/folder-work/<int:folder_id>/<int:w_id>', methods=['DELETE'])
def remove_folder_work(folder_id, w_id):
    """Remove a work item from a folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401
        
        folder_work = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        
        if not folder_work:
            return jsonify({'error': 'Work not found in folder'}), 404
        
        db.session.delete(folder_work)
        db.session.commit()
        
        logger.info(f"Removed work {w_id} from folder {folder_id}")
        return jsonify({'success': True, 'message': 'Work removed successfully'}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error removing folder work: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

# API: Track work view (increment m_views) - Only from student folder page
@app.route('/api/folder-work/<int:folder_id>/<int:w_id>/view', methods=['POST'])
def track_work_view(folder_id, w_id):
    """Increment view count for work in a folder (only from student-facing page)"""
    try:
        token = request.args.get('token', '').strip()
        
        # Validate token - must be folder_token (not admin token)
        folder_obj = db.session.query(MmFolder).filter(
            MmFolder.folder_token == token,
            MmFolder.folder_id == folder_id
        ).first()
        
        if not folder_obj:
            return jsonify({'error': 'Unauthorized'}), 401
        
        folder_work = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        
        if not folder_work:
            return jsonify({'error': 'Work not found in folder'}), 404
        
        # Increment view count
        folder_work.m_views = (folder_work.m_views or 0) + 1
        db.session.commit()
        
        logger.info(f"Tracked view: work {w_id} in folder {folder_id} (total views: {folder_work.m_views})")
        return jsonify({'success': True, 'views': folder_work.m_views}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error tracking work view: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500

@app.route('/health')
def health_check():
    """Health check endpoint for deployment monitoring"""
    return jsonify({'status': 'healthy', 'service': 'mm_app'}), 200

# Repository Management HTML Template (PDF/Pack Management)
REPOSITORY_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Montessori Manager - Admin Dashboard</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f5f5f0; min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { background: rgba(252, 239, 230); color: #2c3e50; padding: 15px 30px; margin: 20px -20px 20px -20px; display: flex; justify-content: flex-start; align-items: center; gap: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .header-branding { flex: 1; }
        .header h1 { font-size: 1.3em; margin: 0; font-weight: 600; border-bottom: 2px solid #2c3e50; padding-bottom: 8px; }
        .header-punchline { font-style: italic; color: #8B1538; font-family: 'Georgia', serif; font-size: 0.95em; margin: 8px 0 0 0; font-weight: 500; }
        .header-right { display: flex; align-items: center; gap: 10px; margin-left: auto; }
        .header-logo { height: 60px; object-fit: contain; }
        .show-users-btn { background: #2c3e50; color: white; border: none; padding: 8px 16px; border-radius: 5px; font-weight: 600; cursor: pointer; font-size: 0.95em; }
        .show-users-btn:hover { background: #1a252f; }
        .heading-buttons { display: flex; gap: 12px; align-items: center; }
        .student-heading { background: linear-gradient(135deg, rgba(44, 62, 80, 0.08) 0%, rgba(139, 21, 56, 0.05) 100%); padding: 25px 30px; border-radius: 0; margin: 0 -20px 30px -20px; box-shadow: none; display: flex; justify-content: space-between; align-items: center; gap: 20px; }
        .student-heading h2 { font-size: 1.8em; margin: 0; color: #2c3e50; font-weight: 600; flex: 1; }
        .dashboard { display: grid; grid-template-columns: 1fr 1fr; gap: 30px; width: 100%; margin: 0 -20px; padding: 0 30px; }
        .panel { background: white; border-radius: 10px; padding: 30px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); }
        .panel h2 { color: #2c3e50; margin-bottom: 20px; font-size: 1.6em; font-weight: 700; }
        .panel-content { margin-top: 20px; }
        .form-group { margin-bottom: 20px; }
        .form-group label { display: block; margin-bottom: 8px; color: #333; font-weight: 600; }
        .form-group select { width: 100%; padding: 10px; border: 2px solid #ddd; border-radius: 5px; font-size: 1em; }
        .form-group select:focus { outline: none; border-color: #2c3e50; }
        .file-list { margin-top: 15px; max-height: 500px; overflow-y: auto; }
        .file-item { padding: 6px 0; border-bottom: 1px solid #eee; display: flex; justify-content: space-between; align-items: center; font-size: 0.95em; }
        .file-item:last-child { border-bottom: none; }
        .file-item a { color: #2c3e50; text-decoration: none; }
        .file-item a:hover { text-decoration: underline; }
        .file-actions { display: flex; gap: 8px; align-items: center; }
        .edit-btn { background: none; border: none; cursor: pointer; color: #2c3e50; font-size: 1.1em; padding: 0; }
        .edit-btn:hover { color: #1a252f; }
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.5); }
        .modal.show { display: flex; align-items: center; justify-content: center; }
        .modal-content { background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 10px 40px rgba(0,0,0,0.3); max-width: 500px; width: 90%; }
        .modal-header { font-size: 1.3em; color: #2c3e50; margin-bottom: 20px; font-weight: 600; }
        .modal-field { margin-bottom: 15px; }
        .modal-field label { display: block; margin-bottom: 5px; color: #333; font-weight: 600; font-size: 0.9em; }
        .modal-field input, .modal-field textarea { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 5px; font-family: inherit; font-size: 0.95em; }
        .modal-field input[readonly] { background-color: #f5f5f5; color: #999; cursor: not-allowed; }
        .modal-field input[readonly]:focus { outline: none; border-color: #ddd; box-shadow: none; }
        .modal-field input:focus, .modal-field textarea:focus { outline: none; border-color: #2c3e50; box-shadow: 0 0 0 2px rgba(44, 62, 80, 0.1); }
        .modal-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
        .modal-btn { padding: 8px 16px; border: none; border-radius: 5px; cursor: pointer; font-weight: 600; font-size: 0.95em; }
        .modal-btn-save { background: #2c3e50; color: white; }
        .modal-btn-save:hover { background: #1a252f; }
        .modal-btn-cancel { background: #e0e0e0; color: #333; }
        .modal-btn-cancel:hover { background: #d0d0d0; }
        .loading { color: #999; font-size: 0.9em; }
        .error { color: #e74c3c; background: #fadbd8; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .success { color: #27ae60; background: #d5f4e6; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .placeholder { color: #999; font-style: italic; }
        @media (max-width: 768px) { 
            .dashboard { grid-template-columns: 1fr; }
            .header h1 { font-size: 1.8em; }
        }
    </style>
</head>
<body>
    <div class="container">
        {{ header_html }}
        
        <div class="student-heading">
            <h2>Repository Management</h2>
            <div class="heading-buttons">
                <button class="show-users-btn" onclick="openUploadModal()">Upload PDF</button>
                <button class="show-users-btn" onclick="window.location.href='/users?token=' + new URLSearchParams(window.location.search).get('token')">Show Users</button>
            </div>
        </div>
        
        <div class="dashboard">
            <!-- Montessori Packs Section -->
            <div class="panel">
                <h2>📦 Montessori Packs</h2>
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
    
    <!-- Edit Modal -->
    <div id="editModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Edit File</div>
            <div class="modal-field">
                <label>File ID:</label>
                <input type="text" id="modalFileId" readonly>
            </div>
            <div class="modal-field">
                <label>File Name:</label>
                <input type="text" id="modalFileName" readonly>
            </div>
            <div class="modal-field">
                <label>Display Name:</label>
                <textarea id="modalFileDisplay" rows="3"></textarea>
            </div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" onclick="saveChanges()">Save</button>
            </div>
        </div>
    </div>
    
    <!-- Upload PDF Modal -->
    <div id="uploadModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Upload PDF</div>
            <div class="modal-field">
                <label>Subject:</label>
                <select id="uploadSubject" onchange="updateUploadTopics()">
                    <option value="">-- Select Subject --</option>
                    <option value="english">English</option>
                    <option value="math">Math</option>
                </select>
            </div>
            <div class="modal-field">
                <label>Topic:</label>
                <div style="display: flex; gap: 8px;">
                    <select id="uploadTopic" style="flex: 1;">
                        <option value="">-- Select or Add Topic --</option>
                    </select>
                    <button style="padding: 8px 12px; background: #2c3e50; color: white; border: none; border-radius: 5px; cursor: pointer; font-weight: 600; white-space: nowrap;" onclick="toggleNewTopicInput()">+ New</button>
                </div>
                <input type="text" id="newTopicInput" placeholder="Enter new topic name" style="display: none; margin-top: 8px;">
            </div>
            <div class="modal-field">
                <label>Display Name (Optional):</label>
                <input type="text" id="uploadDisplayName" placeholder="e.g., Lesson 1 - Introduction">
            </div>
            <div class="modal-field">
                <label>PDF File:</label>
                <input type="file" id="uploadFile" accept=".pdf" style="cursor: pointer;">
            </div>
            <div id="uploadStatus"></div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeUploadModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" onclick="uploadPdf()">Upload</button>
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
                        <div class="file-actions">
                            <button class="edit-btn" title="Edit this item" onclick="openModal(${file.w_id}, '${file.w_file}', '${file.w_display.replace(/'/g, "\\'\'")}')">✏️</button>
                        </div>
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
                        <div class="file-actions">
                            <button class="edit-btn" title="Edit this item" onclick="openModal(${file.w_id}, '${file.w_file}', '${file.w_display.replace(/'/g, "\\'\'")}')">✏️</button>
                        </div>
                    </div>
                `).join('');
            } catch (e) {
                fileList.innerHTML = `<div class="error">Error loading files: ${e.message}</div>`;
                console.error('Error loading PDF files:', e);
            }
        }
        
        // ===== MODAL FUNCTIONS =====
        function openModal(wId, wFile, wDisplay) {
            document.getElementById('modalFileId').value = wId;
            document.getElementById('modalFileName').value = wFile;
            document.getElementById('modalFileDisplay').value = wDisplay;
            document.getElementById('editModal').classList.add('show');
        }
        
        function closeModal() {
            document.getElementById('editModal').classList.remove('show');
        }
        
        async function saveChanges() {
            const wId = document.getElementById('modalFileId').value;
            const wDisplay = document.getElementById('modalFileDisplay').value.trim();
            
            if (!wDisplay) {
                alert('Display name cannot be empty');
                return;
            }
            
            try {
                const res = await fetch(`/api/files/${wId}?token=${token}`, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ w_display: wDisplay })
                });
                
                const data = await res.json();
                
                if (res.ok) {
                    alert('File updated successfully');
                    closeModal();
                    // Refresh the current file list
                    const packSubject = document.getElementById('packSubject').value;
                    const packTopic = document.getElementById('packTopic').value;
                    if (packSubject && packTopic) {
                        updatePackFiles();
                    }
                    const pdfSubject = document.getElementById('pdfSubject').value;
                    const pdfTopic = document.getElementById('pdfTopic').value;
                    if (pdfSubject && pdfTopic) {
                        updatePdfFiles();
                    }
                } else {
                    alert('Error updating file: ' + (data.error || 'Unknown error'));
                }
            } catch (e) {
                alert('Error saving changes: ' + e.message);
                console.error('Error:', e);
            }
        }
        
        // ===== UPLOAD PDF MODAL FUNCTIONS =====
        async function updateUploadTopics() {
            const subject = document.getElementById('uploadSubject').value;
            const topicSelect = document.getElementById('uploadTopic');
            topicSelect.innerHTML = '<option value="">-- Select or Add Topic --</option>';
            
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
                console.error('Error loading topics:', e);
            }
        }
        
        function toggleNewTopicInput() {
            const newTopicInput = document.getElementById('newTopicInput');
            const topicSelect = document.getElementById('uploadTopic');
            
            if (newTopicInput.style.display === 'none') {
                newTopicInput.style.display = 'block';
                topicSelect.style.display = 'none';
                newTopicInput.focus();
            } else {
                newTopicInput.style.display = 'none';
                topicSelect.style.display = 'block';
                newTopicInput.value = '';
            }
        }
        
        function openUploadModal() {
            document.getElementById('uploadSubject').value = '';
            document.getElementById('uploadTopic').innerHTML = '<option value="">-- Select or Add Topic --</option>';
            document.getElementById('uploadTopic').style.display = 'block';
            document.getElementById('newTopicInput').style.display = 'none';
            document.getElementById('newTopicInput').value = '';
            document.getElementById('uploadDisplayName').value = '';
            document.getElementById('uploadFile').value = '';
            document.getElementById('uploadStatus').innerHTML = '';
            document.getElementById('uploadModal').classList.add('show');
        }
        
        function closeUploadModal() {
            document.getElementById('uploadModal').classList.remove('show');
        }
        
        async function uploadPdf() {
            const subject = document.getElementById('uploadSubject').value.trim();
            let topic = document.getElementById('uploadTopic').value.trim();
            const newTopic = document.getElementById('newTopicInput').value.trim();
            const displayName = document.getElementById('uploadDisplayName').value.trim();
            const fileInput = document.getElementById('uploadFile');
            const statusDiv = document.getElementById('uploadStatus');
            
            // Validate inputs
            if (!subject) {
                statusDiv.innerHTML = '<div class="error">Please select a subject</div>';
                return;
            }
            
            if (newTopic) {
                topic = newTopic;
            }
            
            if (!topic) {
                statusDiv.innerHTML = '<div class="error">Please select or enter a topic</div>';
                return;
            }
            
            if (!fileInput.files || fileInput.files.length === 0) {
                statusDiv.innerHTML = '<div class="error">Please select a PDF file</div>';
                return;
            }
            
            const file = fileInput.files[0];
            
            // Validate file type
            if (!file.name.toLowerCase().endsWith('.pdf')) {
                statusDiv.innerHTML = '<div class="error">Please select a valid PDF file</div>';
                return;
            }
            
            // Validate file size (max 50MB for PDFs)
            const maxSize = 50 * 1024 * 1024;
            if (file.size > maxSize) {
                statusDiv.innerHTML = '<div class="error">File size exceeds 50MB limit</div>';
                return;
            }
            
            statusDiv.innerHTML = '<div class="loading">Uploading...</div>';
            
            try {
                const formData = new FormData();
                formData.append('subject', subject);
                formData.append('topic', topic);
                formData.append('display_name', displayName || file.name);
                formData.append('file', file);
                
                const res = await fetch(`/api/upload-pdf?token=${token}`, {
                    method: 'POST',
                    body: formData
                });
                
                const data = await res.json();
                
                if (res.ok) {
                    statusDiv.innerHTML = `<div class="success">
                        ✓ PDF uploaded successfully!<br>
                        <small>File: ${data.filename}<br>
                        Display Name: ${data.display_name}</small>
                    </div>`;
                    
                    setTimeout(() => {
                        closeUploadModal();
                        // Refresh PDF files if viewing the same subject/topic
                        const pdfSubject = document.getElementById('pdfSubject').value;
                        const pdfTopic = document.getElementById('pdfTopic').value;
                        if (pdfSubject.toLowerCase() === subject.toLowerCase() && pdfTopic === topic) {
                            updatePdfFiles();
                        }
                    }, 2000);
                } else {
                    statusDiv.innerHTML = `<div class="error">Error: ${data.error || 'Upload failed'}</div>`;
                }
            } catch (e) {
                statusDiv.innerHTML = `<div class="error">Error uploading file: ${e.message}</div>`;
                console.error('Error:', e);
            }
        }
        
        // Close upload modal when clicking outside of it
        document.addEventListener('click', function(event) {
            const uploadModal = document.getElementById('uploadModal');
            if (event.target === uploadModal) {
                closeUploadModal();
            }
        });
        
        updatePackSubjects();
        updatePdfSubjects();
    </script>
</body>
</html>
'''

# Users Page HTML Template
USERS_PAGE_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Users Management - Montessori Manager</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f5f5f0; min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { background: rgba(252, 239, 230); color: #2c3e50; padding: 15px 30px; margin: -20px -20px 30px -20px; display: flex; justify-content: flex-start; align-items: center; gap: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); flex-wrap: wrap; }
        .header-branding { flex: 1; }
        .header h1 { font-size: 1.3em; margin: 0; font-weight: 600; border-bottom: 2px solid #2c3e50; padding-bottom: 8px; }
        .header-punchline { font-style: italic; color: #8B1538; font-family: 'Georgia', serif; font-size: 0.95em; margin: 8px 0 0 0; font-weight: 500; }
        .header-right { display: flex; align-items: center; gap: 10px; margin-left: auto; }
        .header-logo { height: 60px; object-fit: contain; }
        .back-btn { background: #2c3e50; color: white; border: none; padding: 8px 16px; border-radius: 5px; font-weight: 600; cursor: pointer; font-size: 0.95em; }
        .back-btn:hover { background: #1a252f; }
        .content { background: white; border-radius: 10px; padding: 30px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); width: 100%; margin: 0 -20px; padding-left: 30px; padding-right: 30px; }
        .content-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 25px; }
        .content h2 { color: #2c3e50; font-size: 1.6em; }
        .create-btn { background: #2c3e50; color: white; border: none; padding: 10px 20px; border-radius: 5px; font-weight: 600; cursor: pointer; font-size: 0.95em; }
        .create-btn:hover { background: #5568d3; }
        .section { margin-bottom: 30px; }
        .section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; padding-bottom: 10px; border-bottom: 2px solid #2c3e50; }
        .section-header h3 { color: #2c3e50; font-size: 1.2em; margin: 0; }
        .teacher-section .section-header { border-bottom: 2px solid #2c3e50; background: rgb(239, 247, 255); padding: 12px; margin: -12px -12px 15px -12px; border-radius: 5px; cursor: pointer; user-select: none; }
        .teacher-section .section-header h3 { color: #8B1538; }
        .teacher-section .section-header .collapse-arrow { font-size: 1em; transition: transform 0.2s ease; display: inline-block; margin-right: 8px; }
        .teacher-section .section-header.collapsed .collapse-arrow { transform: rotate(-90deg); }
        .teacher-students-list { max-height: 1000px; overflow: hidden; transition: max-height 0.3s ease; }
        .teacher-students-list.collapsed { max-height: 0; }

        .teacher-meta { display: flex; gap: 15px; align-items: center; }
        .independent-section .section-header { border-bottom: 2px solid #3498db; }
        .independent-section .section-header h3 { color: #2c3e50; }
        .teacher-students-list { display: flex; flex-direction: column; gap: 0; }
        .teacher-student-item { display: flex; justify-content: space-between; align-items: center; padding: 8px 0; border-bottom: 1px solid #2c3e50; }
        .teacher-student-item:last-child { border-bottom: none; }
        .teacher-student-item .student-name-link { margin-right: auto; }
        .students-list { display: flex; flex-direction: column; gap: 12px; }
        .student-item { display: flex; justify-content: space-between; align-items: center; padding: 12px; background: #f9f9f9; border-radius: 5px; border-left: 4px solid #2c3e50; }
        .student-item:hover { background: #f0f0f0; }
        .student-info { display: flex; gap: 15px; align-items: center; flex: 1; }
        .student-name-link { font-weight: 600; color: #2c3e50; text-decoration: none; cursor: pointer; }
        .student-name-link:hover { text-decoration: underline; color: #1a252f; }
        .student-actions { display: flex; gap: 12px; align-items: center; }
        .action-link { color: #2c3e50; text-decoration: none; cursor: pointer; font-weight: 600; font-size: 0.9em; }
        .action-link:hover { text-decoration: underline; }
        .delete-btn { background: none; border: none; cursor: pointer; font-size: 1.2em; color: #e74c3c; padding: 0; }
        .delete-btn:hover { color: #c0392b; }
        .copy-link { color: #2c3e50; text-decoration: none; cursor: pointer; font-weight: 600; font-size: 0.85em; white-space: nowrap; }
        .copy-link:hover { text-decoration: underline; }
        .empty-state { text-align: center; padding: 40px; color: #999; }
        .empty-state p { font-size: 1.1em; margin-bottom: 20px; }
        .loading { text-align: center; color: #999; padding: 20px; }
        .error { color: #e74c3c; background: #fadbd8; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .success { color: #27ae60; background: #d5f4e6; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.5); }
        .modal.show { display: flex; align-items: center; justify-content: center; }
        .modal-content { background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 10px 40px rgba(0,0,0,0.3); max-width: 500px; width: 90%; }
        .modal-header { font-size: 1.3em; color: #2c3e50; margin-bottom: 20px; font-weight: 600; }
        .modal-field { margin-bottom: 15px; }
        .modal-field label { display: block; margin-bottom: 8px; color: #333; font-weight: 600; }
        .modal-field input, .modal-field select { width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 5px; font-size: 0.95em; font-family: inherit; }
        .modal-field input:focus, .modal-field select:focus { outline: none; border-color: #2c3e50; box-shadow: 0 0 0 2px rgba(44, 62, 80, 0.1); }
        .modal-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
        .modal-btn { padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; font-weight: 600; font-size: 0.95em; }
        .modal-btn-save { background: #2c3e50; color: white; }
        .modal-btn-save:hover { background: #1a252f; }
        .modal-btn-cancel { background: #e0e0e0; color: #333; }
        .modal-btn-cancel:hover { background: #d0d0d0; }
    </style>
</head>
<body>
    <div class="container">
        {{ header_html }}
        
        <div class="content">
            <div class="content-header">
                <h2>Users Management</h2>
                <button class="create-btn" onclick="openCreateModal()">+ Create New</button>
            </div>
            
            <div id="usersList">
                <p class="loading">Loading users...</p>
            </div>
        </div>
    </div>
    
    <!-- Create User Modal -->
    <div id="createModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Create New User</div>
            <div class="modal-field">
                <label for="folderSelect">Folder:</label>
                <select id="folderSelect" onchange="handleFolderChange()">
                    <option value="">-- Select Existing Folder --</option>
                </select>
                <input type="text" id="newFolderInput" placeholder="Or enter new folder name" style="display: none; margin-top: 8px;">
            </div>
            <div class="modal-field">
                <label for="newStudent">Student Name:</label>
                <input type="text" id="newStudent" placeholder="e.g., Student Name">
            </div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeCreateModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" onclick="saveNewUser()">Create</button>
            </div>
        </div>
    </div>
    
    <script>
        const token = new URLSearchParams(window.location.search).get('token');
        
        async function loadUsers() {
            try {
                const res = await fetch(`/api/users?token=${token}`);
                const data = await res.json();
                
                if (!res.ok) {
                    document.getElementById('usersList').innerHTML = `<div class="error">Error loading users: ${data.error}</div>`;
                    return;
                }
                
                if (data.users.length === 0) {
                    document.getElementById('usersList').innerHTML = '<div class="empty-state"><p>No users found</p></div>';
                    return;
                }
                
                // Separate teachers and independent students
                const teachers = {};
                const independentStudents = [];
                
                data.users.forEach(user => {
                    if (user.folder === user.student) {
                        // Independent student
                        independentStudents.push(user);
                    } else {
                        // This user's folder is a teacher
                        if (!teachers[user.folder]) {
                            teachers[user.folder] = [];
                        }
                        teachers[user.folder].push(user);
                    }
                });
                
                let html = '';
                
                // Render teachers and their students
                Object.entries(teachers).forEach(([teacherFolder, students]) => {
                    const teacherToken = students[0].folder_token; // All students under teacher share same token
                    html += `
                        <div class="section teacher-section">
                            <div class="section-header" onclick="toggleCollapse(this)">
                                <h3><span class="collapse-arrow">▼</span>${teacherFolder}</h3>
                                <div class="teacher-meta">
                                    <span class="copy-link" onclick="event.stopPropagation(); copyToken('${teacherToken}', this)">📋 Copy Token</span>
                                </div>
                            </div>
                            <div class="teacher-students-list">
                                ${students.map(user => `
                                    <div class="teacher-student-item">
                                        <a href="/assign?token=${token}&folder=${encodeURIComponent(user.folder)}&student=${encodeURIComponent(user.student)}" class="student-name-link">${user.student}</a>
                                        <div class="student-actions">
                                            <button class="delete-btn" title="Delete student" onclick="deleteUser(${user.folder_id})">✕</button>
                                        </div>
                                    </div>
                                `).join('')}
                            </div>
                        </div>
                    `;
                });
                
                // Render independent students
                if (independentStudents.length > 0) {
                    html += `
                        <div class="section independent-section">
                            <div class="section-header">
                                <h3>Students</h3>
                            </div>
                            <div class="students-list">
                                ${independentStudents.map(user => `
                                    <div class="student-item">
                                        <div class="student-info">
                                            <a href="/assign?token=${token}&folder=${encodeURIComponent(user.folder)}&student=${encodeURIComponent(user.student)}" class="student-name-link">${user.student}</a>
                                        </div>
                                        <div class="student-actions">
                                            <span class="copy-link" onclick="copyToken('${user.folder_token}', this)">📋 Copy Token</span>
                                            <button class="delete-btn" title="Delete student" onclick="deleteUser(${user.folder_id})">✕</button>
                                        </div>
                                    </div>
                                `).join('')}
                            </div>
                        </div>
                    `;
                }
                
                document.getElementById('usersList').innerHTML = html;
            } catch (e) {
                document.getElementById('usersList').innerHTML = `<div class="error">Error: ${e.message}</div>`;
                console.error('Error loading users:', e);
            }
        }
        
        function copyToken(token, element) {
            const fullUrl = 'https://mx-app-mm.onrender.com/folder/' + token;
            navigator.clipboard.writeText(fullUrl).then(() => {
                const originalText = element.textContent;
                element.textContent = 'Copied!';
                setTimeout(() => {
                    element.textContent = originalText;
                }, 2000);
            }).catch(() => {
                alert('Failed to copy token');
            });
        }
        
        function toggleCollapse(headerElement) {
            const header = headerElement;
            const studentsList = headerElement.nextElementSibling;
            header.classList.toggle('collapsed');
            studentsList.classList.toggle('collapsed');
        }
        
        async function deleteUser(folderId) {
            if (!confirm('Are you sure you want to delete this user?')) {
                return;
            }
            
            try {
                const res = await fetch(`/api/users/${folderId}?token=${token}`, {
                    method: 'DELETE'
                });
                
                const data = await res.json();
                
                if (res.ok) {
                    // Reload users list
                    loadUsers();
                } else {
                    alert('Error deleting user: ' + (data.error || 'Unknown error'));
                }
            } catch (e) {
                alert('Error: ' + e.message);
                console.error('Error deleting user:', e);
            }
        }
        
        function openCreateModal() {
            // Clear inputs
            document.getElementById('folderSelect').value = '';
            document.getElementById('newFolderInput').value = '';
            document.getElementById('newFolderInput').style.display = 'none';
            document.getElementById('newStudent').value = '';
            
            // Populate folder dropdown with existing folders
            populateFolderDropdown();
            
            document.getElementById('createModal').classList.add('show');
            document.getElementById('folderSelect').focus();
        }
        
        function populateFolderDropdown() {
            const select = document.getElementById('folderSelect');
            // Keep only the first option (-- Select Existing Folder --)
            while (select.options.length > 1) {
                select.remove(1);
            }
            
            // Get all teachers (non-independent students)
            const allTeachers = new Set();
            const teachers = {};
            const independentStudents = [];
            
            // We need to fetch the users first, let me add that logic
            fetch(`/api/users?token=${token}`)
                .then(res => res.json())
                .then(data => {
                    if (data.users) {
                        data.users.forEach(user => {
                            if (user.folder !== user.student) {
                                // It's a teacher
                                if (!allTeachers.has(user.folder)) {
                                    allTeachers.add(user.folder);
                                    const option = document.createElement('option');
                                    option.value = user.folder;
                                    option.textContent = user.folder;
                                    select.appendChild(option);
                                }
                            }
                        });
                    }
                    
                    // Add "Add New Folder" option
                    const newOption = document.createElement('option');
                    newOption.value = '__NEW__';
                    newOption.textContent = '+ Add New Folder';
                    select.appendChild(newOption);
                })
                .catch(err => console.error('Error loading folders:', err));
        }
        
        function handleFolderChange() {
            const select = document.getElementById('folderSelect');
            const newFolderInput = document.getElementById('newFolderInput');
            
            if (select.value === '__NEW__') {
                newFolderInput.style.display = 'block';
                newFolderInput.focus();
            } else {
                newFolderInput.style.display = 'none';
                newFolderInput.value = '';
            }
        }
        
        function closeCreateModal() {
            document.getElementById('createModal').classList.remove('show');
        }
        
        async function saveNewUser() {
            const folderSelect = document.getElementById('folderSelect');
            const newFolderInput = document.getElementById('newFolderInput');
            const student = document.getElementById('newStudent').value.trim();
            
            let folder = folderSelect.value;
            
            if (folder === '__NEW__') {
                folder = newFolderInput.value.trim();
                if (!folder) {
                    alert('Please enter a new folder name');
                    return;
                }
            } else if (!folder) {
                alert('Please select or create a folder');
                return;
            }
            
            if (!student) {
                alert('Please enter a student name');
                return;
            }
            
            try {
                const res = await fetch(`/api/users?token=${token}`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ folder, student })
                });
                
                const data = await res.json();
                
                if (res.ok) {
                    closeCreateModal();
                    loadUsers();
                } else {
                    alert('Error creating user: ' + (data.error || 'Unknown error'));
                }
            } catch (e) {
                alert('Error: ' + e.message);
                console.error('Error creating user:', e);
            }
        }
        
        // Close modal when clicking outside of it
        document.addEventListener('click', function(event) {
            const modal = document.getElementById('createModal');
            if (event.target === modal) {
                closeCreateModal();
            }
        });
        
        // Load users on page load
        loadUsers();
    </script>
</body>
</html>
'''

# Folder View - Single Student HTML Template
FOLDER_VIEW_SINGLE_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>My Work</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background-color: #f5f5f5;
            padding: 20px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
        }
        .header {
            background: rgba(252, 239, 230);
            color: #2c3e50;
            padding: 15px 30px;
            margin: -20px -20px 30px -20px;
            display: flex;
            justify-content: flex-start;
            align-items: center;
            gap: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }
        .header-branding {
            flex: 1;
        }
        .header h1 {
            font-size: 1.3em;
            margin: 0;
            font-weight: 600;
            border-bottom: 2px solid #2c3e50;
            padding-bottom: 8px;
        }
        .header-punchline { font-style: italic; color: #8B1538; font-family: 'Georgia', serif; font-size: 0.95em; margin: 8px 0 0 0; font-weight: 500; }
        .header-logo { height: 60px; object-fit: contain; }
        .header p {
            font-size: 14px;
            opacity: 0.9;
        }
        .student-heading { background: white; padding: 25px 30px; border-radius: 10px; margin-top: 20px; margin-bottom: 25px; margin-left: -20px; margin-right: -20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .student-heading h2 { color: #8B1538; font-size: 1.8em; margin: 0; }
        .content { display: grid; grid-template-columns: 1fr 1fr; gap: 30px; width: 100%; margin: 0 -20px; padding: 0 30px; }
        .subject-section {
            background: rgb(239, 247, 255);
            padding: 25px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .english-section {
            border-left: 5px solid #2c3e50;
        }
        .math-section {
            border-left: 5px solid #2c3e50;
        }
        .section-title {
            font-size: 22px;
            font-weight: 700;
            margin-bottom: 20px;
            color: #2c3e50;
        }
        .work-list {
            display: flex;
            flex-direction: column;
            gap: 12px;
        }
        .work-item {
            padding: 12px;
            background: #f9f9f9;
            border-left: 3px solid #ddd;
            border-radius: 4px;
            display: flex;
            align-items: center;
            gap: 8px;
            transition: all 0.2s ease;
            cursor: pointer;
        }
        .work-item:hover {
            background: #f0f0f0;
            border-left-color: #2c3e50;
        }
        .work-item-content {
            flex: 1;
        }
        .work-item-name {
            color: #2c3e50;
            text-decoration: none;
            font-weight: 500;
            font-size: 15px;
        }
        .work-item-name:hover {
            text-decoration: underline;
        }
        .work-item-meta {
            font-size: 12px;
            color: #999;
            margin-top: 4px;
        }
        .work-item-icon {
            font-size: 1.2em;
            min-width: 20px;
            flex-shrink: 0;
        }
        .empty-message {
            text-align: center;
            color: #999;
            padding: 40px 20px;
            font-style: italic;
        }
        @media (max-width: 768px) {
            .content {
                grid-template-columns: 1fr;
            }
            .header h1 {
                font-size: 20px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        {{ header_html }}
        
        <div class="student-heading">
            <h2>Learning Resources for {{ student }}</h2>
        </div>
        
        <div class="content">
            <!-- English Section -->
            <div class="subject-section english-section">
                <div class="section-title">English</div>
                {% if english_work %}
                    <div class="work-list">
                        {% for work in english_work %}
                            <div class="work-item" onclick="trackAndOpen({{ work.folder_id }}, {{ work.w_id }}, '{{ work.path }}')">
                                <span class="work-item-icon">{% if work.w_type == 'Packs' %}📦{% else %}📄{% endif %}</span>
                                <div class="work-item-content">
                                    <a href="#" class="work-item-name">{{ work.w_display }}</a>
                                    <div class="work-item-meta">Uploaded: {{ work.date_uploaded }}</div>
                                </div>
                            </div>
                        {% endfor %}
                    </div>
                {% else %}
                    <div class="empty-message">No Work Assigned</div>
                {% endif %}
            </div>
            
            <!-- Math Section -->
            <div class="subject-section math-section">
                <div class="section-title">Math</div>
                {% if math_work %}
                    <div class="work-list">
                        {% for work in math_work %}
                            <div class="work-item" onclick="trackAndOpen({{ work.folder_id }}, {{ work.w_id }}, '{{ work.path }}')">
                                <span class="work-item-icon">{% if work.w_type == 'Packs' %}📦{% else %}📄{% endif %}</span>
                                <div class="work-item-content">
                                    <a href="#" class="work-item-name">{{ work.w_display }}</a>
                                    <div class="work-item-meta">Uploaded: {{ work.date_uploaded }}</div>
                                </div>
                            </div>
                        {% endfor %}
                    </div>
                {% else %}
                    <div class="empty-message">No Work Assigned</div>
                {% endif %}
            </div>
        </div>
    </div>
    
    <script>
        const folderToken = '{{ folder_token }}';
        
        async function trackAndOpen(folderId, wId, path) {
            try {
                // Track the view (only from student folder page)
                await fetch(`/api/folder-work/${folderId}/${wId}/view?token=${folderToken}`, {
                    method: 'POST'
                }).catch(err => console.error('Error tracking view:', err));
                
                // Open the work
                window.open(`/packages/${path}`, '_blank');
            } catch (error) {
                console.error('Error:', error);
                window.open(`/packages/${path}`, '_blank');
            }
        }
    </script>
</body>
</html>
'''

# Folder View - Group (Multiple Students) HTML Template
FOLDER_VIEW_GROUP_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ folder_name }}</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background-color: #f5f5f5;
            padding: 20px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
        }
        .header {
            background: rgba(252, 239, 230);
            color: #2c3e50;
            padding: 15px 30px;
            margin: -20px -20px 30px -20px;
            display: flex;
            justify-content: flex-start;
            align-items: center;
            gap: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }
        .header-branding {
            flex: 1;
        }
        .header h1 {
            font-size: 1.3em;
            margin: 0;
            font-weight: 600;
            border-bottom: 2px solid #2c3e50;
            padding-bottom: 8px;
        }
        .header-punchline { font-style: italic; color: #8B1538; font-family: 'Georgia', serif; font-size: 0.95em; margin: 8px 0 0 0; font-weight: 500; }
        .header-logo { height: 60px; object-fit: contain; }
        .student-heading { background: white; padding: 25px 30px; border-radius: 10px; margin-top: 20px; margin-bottom: 25px; margin-left: -20px; margin-right: -20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .student-heading h2 { color: #8B1538; font-size: 1.8em; margin: 0; }
        .students-container {
            display: flex;
            flex-direction: column;
            gap: 20px;
            width: 100%;
            margin: 0 -20px;
            padding: 0 30px;
        }
        .student-group {
            background: rgb(239, 247, 255);
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            width: 100%;
        }
        .student-header {
            background: linear-gradient(135deg, #2c3e50 0%, #1a252f 100%);
            color: white;
            padding: 15px 25px;
            font-size: 18px;
            font-weight: 600;
        }
        .student-content {
            padding: 25px;
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 30px;
            width: 100%;
        }
        .subject-section {
            padding: 0;
        }
        .english-section {
            border-left: 5px solid #2c3e50;
            padding-left: 20px;
        }
        .math-section {
            border-left: 5px solid #2c3e50;
            padding-left: 20px;
        }
        .section-title {
            font-size: 18px;
            font-weight: 700;
            margin-bottom: 15px;
            color: #2c3e50;
        }
        .work-list {
            display: flex;
            flex-direction: column;
            gap: 10px;
        }
        .work-item {
            padding: 10px 0;
            border-bottom: 1px solid rgba(0,0,0,0.05);
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 1.1em;
            cursor: pointer;
        }
        .work-item:last-child {
            border-bottom: none;
        }
        .work-item-content {
            display: flex;
            align-items: center;
            gap: 10px;
            flex: 1;
        }
        .work-item-icon {
            font-size: 1.2em;
            min-width: 20px;
            flex-shrink: 0;
        }
        .work-item-name {
            color: #2c3e50;
            text-decoration: none;
            font-weight: 600;
            font-size: 1em;
        }
        .work-item-name:hover {
            text-decoration: underline;
        }
        .work-item-meta {
            font-size: 11px;
            color: #999;
            margin-top: 2px;
        }
        .empty-message {
            text-align: center;
            color: #999;
            padding: 20px;
            font-style: italic;
            font-size: 13px;
        }
        .no-students-message {
            text-align: center;
            color: #999;
            padding: 40px 20px;
            font-style: italic;
            background: white;
            border-radius: 8px;
        }
        @media (max-width: 768px) {
            .student-content {
                grid-template-columns: 1fr;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        {{ header_html }}
        
        <div class="student-heading">
            <h2>Teaching Resources for {{ folder_name }}</h2>
        </div>
        </div>
        
        {% if students %}
            <div class="students-container">
                {% for student in students %}
                    <div class="student-group">
                        <div class="student-header">{{ student.student }}</div>
                        <div class="student-content">
                            <!-- English Section -->
                            <div class="subject-section english-section">
                                <div class="section-title">English</div>
                                {% if student.english_work %}
                                    <div class="work-list">
                                        {% for work in student.english_work %}
                                            <div class="work-item" onclick="trackAndOpen({{ work.folder_id }}, {{ work.w_id }}, '{{ work.path }}')">
                                                <span class="work-item-icon">{% if work.w_type == 'Packs' %}📦{% else %}📄{% endif %}</span>
                                                <div class="work-item-content">
                                                    <a href="#" class="work-item-name">{{ work.w_display }}</a>
                                                    <div class="work-item-meta">{{ work.date_uploaded }}</div>
                                                </div>
                                            </div>
                                        {% endfor %}
                                    </div>
                                {% else %}
                                    <div class="empty-message">No Work Assigned</div>
                                {% endif %}
                            </div>
                            
                            <!-- Math Section -->
                            <div class="subject-section math-section">
                                <div class="section-title">Math</div>
                                {% if student.math_work %}
                                    <div class="work-list">
                                        {% for work in student.math_work %}
                                            <div class="work-item" onclick="trackAndOpen({{ work.folder_id }}, {{ work.w_id }}, '{{ work.path }}')">
                                                <span class="work-item-icon">{% if work.w_type == 'Packs' %}📦{% else %}📄{% endif %}</span>
                                                <div class="work-item-content">
                                                    <a href="#" class="work-item-name">{{ work.w_display }}</a>
                                                    <div class="work-item-meta">{{ work.date_uploaded }}</div>
                                                </div>
                                            </div>
                                        {% endfor %}
                                    </div>
                                {% else %}
                                    <div class="empty-message">No Work Assigned</div>
                                {% endif %}
                            </div>
                        </div>
                    </div>
                {% endfor %}
            </div>
        {% else %}
            <div class="no-students-message">No Student Added</div>
        {% endif %}
    </div>
    
    <script>
        const folderToken = '{{ folder_token }}';
        
        async function trackAndOpen(folderId, wId, path) {
            try {
                // Track the view (only from student folder page)
                await fetch(`/api/folder-work/${folderId}/${wId}/view?token=${folderToken}`, {
                    method: 'POST'
                }).catch(err => console.error('Error tracking view:', err));
                
                // Open the work
                window.open(`/packages/${path}`, '_blank');
            } catch (error) {
                console.error('Error:', error);
                window.open(`/packages/${path}`, '_blank');
            }
        }
    </script>
</body>
</html>
'''

# Assignment Page HTML Template
ASSIGN_PAGE_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Assignment - Montessori Manager</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f5f5f0; min-height: 100vh; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { background: rgba(252, 239, 230); color: #2c3e50; padding: 15px 30px; margin: -20px -20px 30px -20px; display: flex; justify-content: flex-start; align-items: center; gap: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .header-branding { flex: 1; }
        .header h1 { font-size: 1.3em; margin: 0; font-weight: 600; border-bottom: 2px solid #2c3e50; padding-bottom: 8px; }
        .header-punchline { font-style: italic; color: #8B1538; font-family: 'Georgia', serif; font-size: 0.95em; margin: 8px 0 0 0; font-weight: 500; }
        .header-logo { height: 60px; object-fit: contain; }
        .student-heading { background: white; padding: 25px 30px; border-radius: 10px; margin-top: 20px; margin-bottom: 25px; margin-left: -20px; margin-right: -20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .student-heading h2 { font-size: 1.8em; margin: 0; }
        .student-heading .folder-name { color: #8B1538; font-weight: 600; }
        .student-heading .student-name { color: #000; font-weight: 400; }
        .student-heading p { color: #666; margin-top: 8px; font-size: 1.05em; }
        
        .sections-container { display: grid; grid-template-columns: 1fr 1fr; gap: 25px; width: 100%; margin: 0 -20px; padding: 0 30px; }
        .section { border-radius: 10px; padding: 25px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .section.english { background: rgb(239, 247, 255); border-left: 5px solid #2c3e50; }
        .section.math { background: rgb(239, 247, 255); border-left: 5px solid #2c3e50; }
        
        .section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
        .section-header h3 { font-size: 1.4em; font-weight: 700; margin: 0; color: #2c3e50; }
        
        .section-actions { display: flex; gap: 15px; }
        .add-link { color: #8B1538; text-decoration: none; cursor: pointer; font-weight: 600; font-size: 0.9em; white-space: nowrap; }
        .add-link:hover { text-decoration: underline; }
        
        .work-list { display: flex; flex-direction: column; gap: 6px; }
        .work-item { padding: 10px 0; border-bottom: 1px solid rgba(0,0,0,0.05); display: flex; justify-content: space-between; align-items: center; font-size: 1.1em; }
        .work-item:last-child { border-bottom: none; }
        .work-item-content { display: flex; align-items: center; gap: 10px; flex: 1; }
        .work-item-checkbox { width: 18px; height: 18px; cursor: pointer; }
        .work-item-icon { font-size: 1.2em; min-width: 20px; }
        .work-item a { color: #2c3e50; text-decoration: none; flex: 1; font-weight: 600; }
        .work-item a:hover { text-decoration: underline; }
        
        .action-buttons { display: flex; gap: 10px; margin-bottom: 20px; }
        .action-btn { padding: 10px 16px; border: none; border-radius: 5px; cursor: pointer; font-weight: 600; font-size: 0.9em; transition: opacity 0.2s; }
        .action-btn:disabled { opacity: 0.5; cursor: not-allowed; }
        .action-btn-delete { background: #2c3e50; color: white; }
        .action-btn-delete:hover:not(:disabled) { background: #1a252f; }
        .action-btn-move { background: #2c3e50; color: white; }
        .action-btn-move:hover:not(:disabled) { background: #1a252f; }
        
        .empty-state { color: #999; padding: 12px 0; text-align: center; font-style: italic; font-size: 0.9em; }
        .placeholder { color: #999; font-style: italic; padding: 8px 0; text-align: center; font-size: 0.9em; }
        
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.5); }
        .modal.show { display: flex; align-items: center; justify-content: center; }
        .modal-content { background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 10px 40px rgba(0,0,0,0.3); max-width: 500px; width: 90%; }
        .modal-header { font-size: 1.3em; color: #2c3e50; margin-bottom: 20px; font-weight: 600; }
        .modal-field { margin-bottom: 15px; }
        .modal-field label { display: block; margin-bottom: 8px; color: #333; font-weight: 600; font-size: 0.9em; }
        .modal-field select { width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 5px; font-size: 0.95em; font-family: inherit; }
        .modal-field select:focus { outline: none; border-color: #2c3e50; box-shadow: 0 0 0 2px rgba(44, 62, 80, 0.1); }
        .modal-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
        .modal-btn { padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; font-weight: 600; font-size: 0.95em; }
        .modal-btn-save { background: #2c3e50; color: white; }
        .modal-btn-save:hover { background: #1a252f; }
        .modal-btn-save:disabled { background: #ccc; cursor: not-allowed; }
        .modal-btn-cancel { background: #e0e0e0; color: #333; }
        .modal-btn-cancel:hover { background: #d0d0d0; }
        
        @media (max-width: 1000px) {
            .sections-container { grid-template-columns: 1fr; }
            .section-header { flex-direction: column; align-items: flex-start; }
            .section-actions { margin-top: 12px; }
        }
    </style>
</head>
<body>
    <div class="container">
        {{ header_html }}
        <div class="student-heading">
            {% if folder != student %}
                <h2><span class="folder-name">{{ folder }}</span> / <span class="student-name">{{ student }}</span></h2>
            {% else %}
                <h2><span class="student-name">{{ student }}</span></h2>
            {% endif %}
        </div>
        
        <div class="action-buttons" style="margin-bottom: 25px;">
            <button class="action-btn action-btn-delete" id="globalDeleteBtn" onclick="deleteAllSelected()" disabled>Delete</button>
            <button class="action-btn action-btn-move" id="globalMoveBtn" onclick="openMoveModal()" disabled>Move/Copy</button>
        </div>
        
        <div class="sections-container">
            <div class="section english">
                <div class="section-header">
                    <h3>English</h3>
                    <div class="section-actions">
                        <a href="#" onclick="event.preventDefault(); openAddModal('english', 'packs')" class="add-link">+ add pack</a>
                        <a href="#" onclick="event.preventDefault(); openAddModal('english', 'pdfs')" class="add-link">+ add pdf</a>
                    </div>
                </div>
                <div id="englishContent">
                    <p class="placeholder">Loading assignments...</p>
                </div>
            </div>
            
            <div class="section math">
                <div class="section-header">
                    <h3>Math</h3>
                    <div class="section-actions">
                        <a href="#" onclick="event.preventDefault(); openAddModal('math', 'packs')" class="add-link">+ add pack</a>
                        <a href="#" onclick="event.preventDefault(); openAddModal('math', 'pdfs')" class="add-link">+ add pdf</a>
                    </div>
                </div>
                <div id="mathContent">
                    <p class="placeholder">Loading assignments...</p>
                </div>
            </div>
        </div>
    </div>
    
    <!-- Add Pack Modal -->
    <div id="addPackModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Add Pack</div>
            <div class="modal-field">
                <label for="packTopicSelect">Topic:</label>
                <select id="packTopicSelect" onchange="updatePackFiles()">
                    <option value="">-- Select Topic --</option>
                </select>
            </div>
            <div class="modal-field">
                <label for="packFileSelect">File:</label>
                <select id="packFileSelect" disabled>
                    <option value="">-- Select File --</option>
                </select>
            </div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeAddModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" id="addPackBtn" onclick="addWorkToFolder('pack')" disabled>Add Pack</button>
            </div>
        </div>
    </div>
    
    <!-- Add PDF Modal -->
    <div id="addPdfModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Add PDF</div>
            <div class="modal-field">
                <label for="pdfTopicSelect">Topic:</label>
                <select id="pdfTopicSelect" onchange="updatePdfFiles()">
                    <option value="">-- Select Topic --</option>
                </select>
            </div>
            <div class="modal-field">
                <label for="pdfFileSelect">File:</label>
                <select id="pdfFileSelect" disabled>
                    <option value="">-- Select File --</option>
                </select>
            </div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeAddModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" id="addPdfBtn" onclick="addWorkToFolder('pdf')" disabled>Add PDF</button>
            </div>
        </div>
    </div>
    
    <!-- Move/Copy Modal -->
    <div id="moveModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">Move / Copy Assignment</div>
            <div class="modal-field">
                <label for="moveFolderSelect">Folder:</label>
                <select id="moveFolderSelect" onchange="updateMoveStudents()">
                    <option value="">-- Select Folder --</option>
                </select>
            </div>
            <div class="modal-field">
                <label for="moveStudentSelect">Student:</label>
                <select id="moveStudentSelect" onchange="updateMoveCopyButtons()" disabled>
                    <option value="">-- Select Student --</option>
                </select>
            </div>
            <div class="modal-actions">
                <button class="modal-btn modal-btn-cancel" onclick="closeMoveModal()">Cancel</button>
                <button class="modal-btn modal-btn-save" id="copyBtn" onclick="performMoveOrCopy('copy')" disabled>Copy</button>
                <button class="modal-btn modal-btn-save" id="moveBtn" onclick="performMoveOrCopy('move')" disabled>Move</button>
            </div>
        </div>
    </div>
    
    <script>
        const token = new URLSearchParams(window.location.search).get('token');
        const folderId = {{ folder_id }};
        const folder = '{{ folder }}';
        const student = '{{ student }}';
        const isSingleStudent = folder === student; // True when folder and student are the same
        let currentSubject = ''; // 'english' or 'math'
        let currentType = ''; // 'packs' or 'pdfs'
        let allWorks = {};
        let selectedWorkIds = { english: [], math: [] };
        let allFolders = [];
        let moveSubject = ''; // Subject for move/copy operation
        
        async function loadFolderWork() {
            try {
                const res = await fetch(`/api/folder-work/${folderId}?token=${token}`);
                const data = await res.json();
                
                if (!res.ok) {
                    console.error('Error loading works:', data);
                    return;
                }
                
                // Organize works by type and subject
                const worksByTypeAndSubject = {};
                
                data.works.forEach(work => {
                    const key = `${work.w_type}_${work.w_sub}`;
                    if (!worksByTypeAndSubject[key]) {
                        worksByTypeAndSubject[key] = [];
                    }
                    worksByTypeAndSubject[key].push(work);
                });
                
                allWorks = worksByTypeAndSubject;
                renderSections();
            } catch (e) {
                console.error('Error loading folder work:', e);
            }
        }
        
        function renderSections() {
            renderSubject('english');
            renderSubject('math');
        }
        
        function getTypeIcon(workType) {
            return workType === 'packs' ? '📦' : '📄';
        }
        
        function renderSubject(subject) {
            const contentId = subject === 'english' ? 'englishContent' : 'mathContent';
            const content = document.getElementById(contentId);
            
            // Collect all works for this subject (both packs and pdfs)
            const packKey = `packs_${subject}`;
            const pdfKey = `pdfs_${subject}`;
            
            const allSubjectWorks = [];
            
            if (allWorks[packKey]) {
                allWorks[packKey].forEach(work => {
                    allSubjectWorks.push({ ...work, icon: '📦' });
                });
            }
            
            if (allWorks[pdfKey]) {
                allWorks[pdfKey].forEach(work => {
                    allSubjectWorks.push({ ...work, icon: '📄' });
                });
            }
            
            let html = '';
            
            if (allSubjectWorks.length === 0) {
                html = '<div class="empty-state">No assignments yet</div>';
            } else {
                html = '<div class="work-list">';
                allSubjectWorks.forEach(work => {
                    const path = `${work.w_type}/${work.w_sub}/${work.w_topic}/${work.w_file}`;
                    html += `
                        <div class="work-item">
                            <div class="work-item-content">
                                <input type="checkbox" class="work-item-checkbox" data-subject="${subject}" data-work-id="${work.w_id}" onchange="updateGlobalActionButtons()">
                                <span class="work-item-icon">${work.icon}</span>
                                <a href="/packages/${path}" target="_blank">${work.w_display}</a>
                            </div>
                        </div>
                    `;
                });
                html += '</div>';
            }
            
            content.innerHTML = html;
            selectedWorkIds[subject] = [];
        }
        
        function updateActionButtons(subject) {
            const checkboxes = document.querySelectorAll(`.work-item-checkbox[data-subject="${subject}"]`);
            const checkedCount = Array.from(checkboxes).filter(cb => cb.checked).length;
            
            selectedWorkIds[subject] = Array.from(checkboxes)
                .filter(cb => cb.checked)
                .map(cb => parseInt(cb.dataset.workId));
            
            const deleteBtn = document.getElementById(`${subject}DeleteBtn`);
            const moveBtn = document.getElementById(`${subject}MoveBtn`);
            
            deleteBtn.disabled = checkedCount === 0;
            moveBtn.disabled = checkedCount === 0;
        }
        
        function updateGlobalActionButtons() {
            // Get all checked checkboxes across all subjects
            const allCheckboxes = document.querySelectorAll('.work-item-checkbox');
            const allChecked = Array.from(allCheckboxes).filter(cb => cb.checked);
            const checkedCount = allChecked.length;
            
            // Update selectedWorkIds for all subjects
            selectedWorkIds['english'] = Array.from(document.querySelectorAll('.work-item-checkbox[data-subject="english"]'))
                .filter(cb => cb.checked)
                .map(cb => parseInt(cb.dataset.workId));
            
            selectedWorkIds['math'] = Array.from(document.querySelectorAll('.work-item-checkbox[data-subject="math"]'))
                .filter(cb => cb.checked)
                .map(cb => parseInt(cb.dataset.workId));
            
            // Update global buttons
            const deleteBtn = document.getElementById('globalDeleteBtn');
            const moveBtn = document.getElementById('globalMoveBtn');
            
            // When folder and student are the same (single student view), always enable buttons
            // Otherwise, only enable when items are checked
            deleteBtn.disabled = isSingleStudent ? false : checkedCount === 0;
            moveBtn.disabled = isSingleStudent ? false : checkedCount === 0;
        }
        
        async function deleteAllSelected() {
            const workIds = [...selectedWorkIds['english'], ...selectedWorkIds['math']];
            if (workIds.length === 0) {
                alert('Please select at least one item to delete');
                return;
            }
            
            for (const w_id of workIds) {
                try {
                    const res = await fetch(`/api/folder-work/${folderId}/${w_id}?token=${token}`, {
                        method: 'DELETE'
                    });
                    
                    if (!res.ok) {
                        console.error(`Error deleting work ${w_id}`);
                    }
                } catch (e) {
                    console.error('Error:', e);
                }
            }
            
            loadFolderWork();
        }
        
        async function deleteSelected(subject) {
            const workIds = selectedWorkIds[subject];
            if (workIds.length === 0) return;
            
            for (const w_id of workIds) {
                try {
                    const res = await fetch(`/api/folder-work/${folderId}/${w_id}?token=${token}`, {
                        method: 'DELETE'
                    });
                    
                    if (!res.ok) {
                        console.error(`Error deleting work ${w_id}`);
                    }
                } catch (e) {
                    console.error('Error:', e);
                }
            }
            
            loadFolderWork();
        }
        
        async function openMoveModal() {
            moveSubject = null; // No single subject, we're working with all selected
            document.getElementById('moveFolderSelect').innerHTML = '<option value="">-- Select Folder --</option>';
            document.getElementById('moveStudentSelect').innerHTML = '<option value="">-- Select Student --</option>';
            document.getElementById('moveStudentSelect').disabled = true;
            document.getElementById('copyBtn').disabled = true;
            document.getElementById('moveBtn').disabled = true;
            
            // Load all folders
            try {
                const res = await fetch(`/api/users?token=${token}`);
                const data = await res.json();
                
                if (res.ok) {
                    // Get unique folders
                    const uniqueFolders = [...new Set(data.users.map(u => u.folder))];
                    const folderSelect = document.getElementById('moveFolderSelect');
                    
                    uniqueFolders.forEach(folderName => {
                        const option = document.createElement('option');
                        option.value = folderName;
                        option.textContent = folderName;
                        folderSelect.appendChild(option);
                    });
                }
            } catch (e) {
                console.error('Error loading folders:', e);
            }
            
            document.getElementById('moveModal').classList.add('show');
        }
        
        function closeMoveModal() {
            document.getElementById('moveModal').classList.remove('show');
            moveSubject = '';
        }
        
        async function updateMoveStudents() {
            const folderSelect = document.getElementById('moveFolderSelect');
            const studentSelect = document.getElementById('moveStudentSelect');
            const folder = folderSelect.value;
            
            studentSelect.innerHTML = '<option value="">-- Select Student --</option>';
            studentSelect.disabled = !folder;
            document.getElementById('copyBtn').disabled = true;
            document.getElementById('moveBtn').disabled = true;
            
            if (!folder) return;
            
            try {
                const res = await fetch(`/api/users?token=${token}`);
                const data = await res.json();
                
                if (res.ok) {
                    // Get students in the selected folder
                    const students = data.users.filter(u => u.folder === folder);
                    
                    students.forEach(user => {
                        const option = document.createElement('option');
                        option.value = `${user.folder}|${user.student}|${user.folder_id}`;
                        option.textContent = user.student;
                        studentSelect.appendChild(option);
                    });
                }
            } catch (e) {
                console.error('Error loading students:', e);
            }
        }
        
        function updateMoveCopyButtons() {
            const studentSelect = document.getElementById('moveStudentSelect');
            const hasSelection = studentSelect.value !== '';
            document.getElementById('copyBtn').disabled = !hasSelection;
            document.getElementById('moveBtn').disabled = !hasSelection;
        }
        
        async function performMoveOrCopy(action) {
            const studentSelect = document.getElementById('moveStudentSelect');
            const selectedValue = studentSelect.value;
            
            if (!selectedValue) {
                alert('Please select a student');
                return;
            }
            
            const [folder, student, targetFolderId] = selectedValue.split('|');
            // Get all selected work IDs from both English and Math
            const workIds = [...selectedWorkIds['english'], ...selectedWorkIds['math']];
            
            if (workIds.length === 0) {
                alert('Please select at least one item to ' + action);
                return;
            }
            
            for (const w_id of workIds) {
                try {
                    // Add work to target folder
                    const res = await fetch(`/api/folder-work?token=${token}`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({ folder_id: parseInt(targetFolderId), w_id: w_id })
                    });
                    
                    if (!res.ok) {
                        console.error(`Error adding work ${w_id} to target folder`);
                        continue;
                    }
                    
                    // If move action, delete from current folder
                    if (action === 'move') {
                        const deleteRes = await fetch(`/api/folder-work/${folderId}/${w_id}?token=${token}`, {
                            method: 'DELETE'
                        });
                        if (!deleteRes.ok) {
                            console.error(`Error deleting work ${w_id} from current folder`);
                        }
                    }
                } catch (e) {
                    console.error('Error:', e);
                }
            }
            
            closeMoveModal();
            loadFolderWork();
        }
        
        async function openAddModal(subject, type) {
            currentSubject = subject;
            currentType = type;
            
            const modalId = type === 'packs' ? 'addPackModal' : 'addPdfModal';
            const topicSelectId = type === 'packs' ? 'packTopicSelect' : 'pdfTopicSelect';
            const fileSelectId = type === 'packs' ? 'packFileSelect' : 'pdfFileSelect';
            
            // Reset selects
            document.getElementById(topicSelectId).innerHTML = '<option value="">-- Select Topic --</option>';
            document.getElementById(fileSelectId).innerHTML = '<option value="">-- Select File --</option>';
            document.getElementById(fileSelectId).disabled = true;
            document.getElementById(type === 'packs' ? 'addPackBtn' : 'addPdfBtn').disabled = true;
            
            // Load topics for this subject and type
            try {
                const res = await fetch(`/api/topics/${subject}?token=${token}&w_type=${type}`);
                const data = await res.json();
                
                const select = document.getElementById(topicSelectId);
                data.topics.forEach(topic => {
                    const option = document.createElement('option');
                    option.value = topic;
                    option.textContent = topic;
                    select.appendChild(option);
                });
            } catch (e) {
                console.error('Error loading topics:', e);
            }
            
            document.getElementById(modalId).classList.add('show');
        }
        
        async function updatePackFiles() {
            updateModalFiles('packTopicSelect', 'packFileSelect', 'addPackBtn', 'packs');
        }
        
        async function updatePdfFiles() {
            updateModalFiles('pdfTopicSelect', 'pdfFileSelect', 'addPdfBtn', 'pdfs');
        }
        
        async function updateModalFiles(topicSelectId, fileSelectId, addBtnId, type) {
            const topic = document.getElementById(topicSelectId).value;
            const fileSelect = document.getElementById(fileSelectId);
            const addBtn = document.getElementById(addBtnId);
            
            fileSelect.innerHTML = '<option value="">-- Select File --</option>';
            fileSelect.disabled = !topic;
            addBtn.disabled = true;
            
            if (!topic) return;
            
            try {
                const res = await fetch(`/api/files/${currentSubject}/${topic}?token=${token}&w_type=${type}`);
                const data = await res.json();
                
                data.files.forEach(file => {
                    const option = document.createElement('option');
                    option.value = file.w_id;
                    option.textContent = file.w_display;
                    fileSelect.appendChild(option);
                });
                
                // Add event listener to enable button when file is selected
                fileSelect.onchange = function() {
                    addBtn.disabled = !this.value;
                };
            } catch (e) {
                console.error('Error loading files:', e);
            }
        }
        
        function closeAddModal() {
            document.getElementById('addPackModal').classList.remove('show');
            document.getElementById('addPdfModal').classList.remove('show');
            currentSubject = '';
            currentType = '';
        }
        
        async function addWorkToFolder(type) {
            const fileSelectId = type === 'pack' ? 'packFileSelect' : 'pdfFileSelect';
            const w_id = parseInt(document.getElementById(fileSelectId).value);
            
            if (!w_id) {
                alert('Please select a file');
                return;
            }
            
            try {
                const res = await fetch(`/api/folder-work?token=${token}`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ folder_id: folderId, w_id: w_id })
                });
                
                const data = await res.json();
                
                if (res.ok) {
                    closeAddModal();
                    loadFolderWork();
                } else {
                    alert('Error: ' + (data.error || 'Unknown error'));
                }
            } catch (e) {
                alert('Error adding work: ' + e.message);
                console.error('Error:', e);
            }
        }
        
        // Close modals when clicking outside
        document.addEventListener('click', function(event) {
            const addPackModal = document.getElementById('addPackModal');
            const addPdfModal = document.getElementById('addPdfModal');
            const moveModal = document.getElementById('moveModal');
            if (event.target === addPackModal || event.target === addPdfModal || event.target === moveModal) {
                closeAddModal();
                closeMoveModal();
            }
        });
        
        // Load works on page load and initialize button states
        loadFolderWork();
        updateGlobalActionButtons();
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
