"""Routes module - initialize route blueprints"""
from flask import Blueprint

# Create route blueprints
admin_bp = Blueprint('admin', __name__, url_prefix='/admin')
users_bp = Blueprint('users', __name__)
assign_bp = Blueprint('assign', __name__, url_prefix='/assign')
folder_bp = Blueprint('folder', __name__, url_prefix='/folder')
packages_bp = Blueprint('packages', __name__, url_prefix='/packages')
api_bp = Blueprint('api', __name__, url_prefix='/api')

def register_routes(app):
    """Register all route blueprints with the Flask app"""
    # Import route handlers after blueprint creation to avoid circular imports
    from . import admin, users, assign, folder, packages, api_routes
    
    app.register_blueprint(packages_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(assign_bp)
    app.register_blueprint(folder_bp)


__all__ = ['register_routes', 'admin_bp', 'users_bp', 'assign_bp', 'folder_bp', 'packages_bp', 'api_bp']
