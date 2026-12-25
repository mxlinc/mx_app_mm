import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file FIRST
load_dotenv()

from flask import Flask, send_from_directory, request, jsonify, render_template, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from config import Config
from api.models import db, MmWork, MmFolder, MmFolderWork
from api.utils import validate_token, is_allowed_file, serve_file
from mx_work.app import app as catalog_manager_app

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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

# Base paths by environment - Advanced
BASE_PATHS_ADVANCED = {
    'local': r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\advanced',
    'render': '/data/advanced'
}
BASE_PATH_ADVANCED = BASE_PATHS_ADVANCED.get(ENVIRONMENT, BASE_PATHS_ADVANCED['local'])

logger.info(f"Environment: {ENVIRONMENT}")
logger.info(f"Base path (packs): {BASE_PATH}")
logger.info(f"Base path (pdfs): {BASE_PATH_PDF}")
logger.info(f"Base path (advanced): {BASE_PATH_ADVANCED}")

if ENVIRONMENT == 'render':
    catalog_manager_app.config['CATALOG_DIR'] = os.environ.get(
        'CATALOG_DIR', '/data/catalog'
    )
    catalog_manager_app.config['PRINT_CATALOG_DIR'] = os.environ.get(
        'PRINT_CATALOG_DIR',
        r'C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\work\catalog'
    )
    catalog_manager_app.config['ALLOW_CATALOG_DELETE'] = False

app.wsgi_app = DispatcherMiddleware(
    app.wsgi_app,
    {'/work': catalog_manager_app}
)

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


# Serve static packages (packs)
@app.route('/packages/packs/<path:filename>')
def serve_package(filename):
    """Serve pack files from packs directory"""
    return serve_file(filename, BASE_PATH, 'pack')

# Serve static packages (PDFs)
@app.route('/packages/pdfs/<path:filename>')
def serve_pdfs(filename):
    """Serve PDF files from pdfs directory"""
    return serve_file(filename, BASE_PATH_PDF, 'pdf')

# Serve advanced content
@app.route('/packages/advanced/<path:filename>')
def serve_advanced(filename):
    """Serve advanced content from advanced directory"""
    return serve_file(filename, BASE_PATH_ADVANCED, 'advanced')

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
        
        return render_template('admin.html', environment=ENVIRONMENT)
    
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
            except Exception as cleanup_err:
                logger.warning(f"Could not clean up file after DB error: {cleanup_err}")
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
        
        return render_template('users.html')
    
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
        
        return render_template('assign.html', folder=folder, student=student, token=token, folder_id=folder_record.folder_id)
    
    except Exception as e:
        logger.error(f"Assign page error: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500

# Route: Student Folder View (via folder_token)
def _build_work_list(folder_id, folder_work_records, work_dict):
    """Build a list of work item dicts for a folder, preserving upload order."""
    work_list = []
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
                'date_uploaded': fw.date_uploaded.strftime('%b %d') if fw.date_uploaded else '',
                'm_views': fw.m_views or 0,
                'folder_id': folder_id
            })
    return work_list


@app.route('/folder/<folder_token>', methods=['GET'])
def folder_view(folder_token):
    try:
        folder_obj = db.session.query(MmFolder).filter(
            MmFolder.folder_token == folder_token
        ).first()

        if not folder_obj:
            return 'Invalid or expired folder token', 401

        folder_name = folder_obj.folder
        student_name = folder_obj.student
        is_independent = (folder_name == student_name)

        if is_independent:
            folder_id = folder_obj.folder_id
            folder_work_records = db.session.query(MmFolderWork).filter(
                MmFolderWork.folder_id == folder_id
            ).order_by(MmFolderWork.date_uploaded.asc()).all()

            work_dict = {}
            if folder_work_records:
                work_ids = [fw.w_id for fw in folder_work_records]
                works = db.session.query(MmWork).filter(MmWork.w_id.in_(work_ids)).all()
                work_dict = {w.w_id: w for w in works}

            work_list = _build_work_list(folder_id, folder_work_records, work_dict)
            english_work = [w for w in work_list if w['w_sub'].lower() == 'english']
            math_work = [w for w in work_list if w['w_sub'].lower() == 'math']

            return render_template('folder.html',
                                   is_single_student=True,
                                   student=student_name,
                                   english_work=english_work,
                                   math_work=math_work,
                                   folder_token=folder_token)
        else:
            all_folders = db.session.query(MmFolder).filter(
                MmFolder.folder == folder_name
            ).all()

            if not all_folders:
                return render_template('folder.html',
                                       is_single_student=False,
                                       folder_name=folder_name,
                                       students=[],
                                       folder_token=folder_token)

            folder_ids = [f.folder_id for f in all_folders]
            all_folder_work = db.session.query(MmFolderWork).filter(
                MmFolderWork.folder_id.in_(folder_ids)
            ).all()

            all_work_ids = [fw.w_id for fw in all_folder_work]
            work_dict = {}
            if all_work_ids:
                works = db.session.query(MmWork).filter(MmWork.w_id.in_(all_work_ids)).all()
                work_dict = {w.w_id: w for w in works}

            students_data = []
            for folder in all_folders:
                folder_work_for_student = [fw for fw in all_folder_work if fw.folder_id == folder.folder_id]
                work_list = _build_work_list(folder.folder_id, folder_work_for_student, work_dict)
                students_data.append({
                    'student': folder.student,
                    'english_work': [w for w in work_list if w['w_sub'].lower() == 'english'],
                    'math_work': [w for w in work_list if w['w_sub'].lower() == 'math'],
                    'folder_id': folder.folder_id
                })

            return render_template('folder.html',
                                   is_single_student=False,
                                   folder_name=folder_name,
                                   students=students_data,
                                   folder_token=folder_token)
    except Exception as e:
        logger.error(f"Error in folder_view: {str(e)}")
        return 'An error occurred loading this page', 500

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
        fw_by_work = {fw.w_id: fw for fw in folder_work}
        work_ids = list(fw_by_work.keys())
        
        # Get the full work details for these IDs
        if work_ids:
            works = db.session.query(MmWork).filter(MmWork.w_id.in_(work_ids)).all()
            result = []
            for w in works:
                d = w.to_dict()
                fw = fw_by_work.get(w.w_id)
                d['m_views'] = (fw.m_views or 0) if fw else 0
                d['date_uploaded'] = fw.date_uploaded.strftime('%d %b').lstrip('0') if fw and fw.date_uploaded else ''
                result.append(d)
            return jsonify({'works': result}), 200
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

@app.route('/api/folder-work/<int:folder_id>/<int:w_id>/copy', methods=['POST'])
def copy_folder_work(folder_id, w_id):
    """Copy a work item to another folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401

        target_folder_id = request.args.get('target_folder_id', '').strip()
        if not target_folder_id:
            return jsonify({'error': 'target_folder_id is required'}), 400
        target_folder_id = int(target_folder_id)

        # Check target folder exists
        target_folder = db.session.query(MmFolder).filter(MmFolder.folder_id == target_folder_id).first()
        if not target_folder:
            return jsonify({'error': 'Target folder not found'}), 404

        # Skip if already assigned
        exists = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == target_folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        if not exists:
            new_fw = MmFolderWork(folder_id=target_folder_id, w_id=w_id)
            db.session.add(new_fw)
            db.session.commit()

        logger.info(f"Copied work {w_id} from folder {folder_id} to folder {target_folder_id}")
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error copying folder work: {str(e)}")
        return jsonify({'error': f'Error: {str(e)}'}), 500


@app.route('/api/folder-work/<int:folder_id>/<int:w_id>/move', methods=['POST'])
def move_folder_work(folder_id, w_id):
    """Move a work item to another folder"""
    try:
        token = request.args.get('token', '').strip()
        if not validate_token(token):
            return jsonify({'error': 'Unauthorized'}), 401

        target_folder_id = request.args.get('target_folder_id', '').strip()
        if not target_folder_id:
            return jsonify({'error': 'target_folder_id is required'}), 400
        target_folder_id = int(target_folder_id)

        # Check target folder exists
        target_folder = db.session.query(MmFolder).filter(MmFolder.folder_id == target_folder_id).first()
        if not target_folder:
            return jsonify({'error': 'Target folder not found'}), 404

        # Copy to target if not already there
        exists = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == target_folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        if not exists:
            new_fw = MmFolderWork(folder_id=target_folder_id, w_id=w_id)
            db.session.add(new_fw)

        # Remove from source
        source_fw = db.session.query(MmFolderWork).filter(
            MmFolderWork.folder_id == folder_id,
            MmFolderWork.w_id == w_id
        ).first()
        if source_fw:
            db.session.delete(source_fw)

        db.session.commit()
        logger.info(f"Moved work {w_id} from folder {folder_id} to folder {target_folder_id}")
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error moving folder work: {str(e)}")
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


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV', 'production') == 'development'
    
    logger.info(f"Starting MM Package Server on port {port}")
    logger.info(f"Debug mode: {debug}")
    
    app.run(debug=debug, host='0.0.0.0', port=port)
