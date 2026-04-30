"""Utility functions for Montessori Manager"""
import os
import logging
from pathlib import Path
from flask import request, jsonify, send_from_directory, redirect

logger = logging.getLogger(__name__)

# Admin token - must be set via ADMIN_TOKEN environment variable
_raw_token = os.environ.get('ADMIN_TOKEN', '').strip()
if not _raw_token:
    logger.warning('ADMIN_TOKEN environment variable is not set; all admin requests will be rejected')
ADMIN_TOKEN = _raw_token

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


def validate_token(token):
    """Validate admin token"""
    if not token:
        return False
    return token.strip() == ADMIN_TOKEN


def is_allowed_file(filename):
    """Check if file has allowed extension"""
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def serve_file(filename, base_path, file_type='package'):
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
