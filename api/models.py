"""Database models for Montessori Manager application"""
from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class MmWork(db.Model):
    """Work items (packs, PDFs, assignments)"""
    __tablename__ = 'mm_work'
    __table_args__ = {'schema': 'mm'}
    
    w_id = db.Column(db.Integer, primary_key=True)
    w_type = db.Column(db.String(100))  # 'packs' or 'pdfs'
    w_sub = db.Column(db.String(100))   # Subject: 'english', 'math', etc.
    w_topic = db.Column(db.String(100)) # Topic within subject
    w_file = db.Column(db.String(255))  # Filename
    w_display = db.Column(db.String(255))  # Display name
    
    def to_dict(self):
        return {
            'w_id': self.w_id,
            'w_type': self.w_type,
            'w_sub': self.w_sub,
            'w_topic': self.w_topic,
            'w_file': self.w_file,
            'w_display': self.w_display
        }


class MmFolder(db.Model):
    """Folders (student groups or individual students)"""
    __tablename__ = 'mm_folder'
    __table_args__ = {'schema': 'mm'}
    
    folder_id = db.Column(db.Integer, primary_key=True)
    folder = db.Column(db.String(255), nullable=False)  # Folder/group name
    student = db.Column(db.String(255), nullable=False)  # Student name
    folder_token = db.Column(db.String(255))  # Access token
    
    def to_dict(self):
        return {
            'folder_id': self.folder_id,
            'folder': self.folder,
            'student': self.student,
            'folder_token': self.folder_token
        }


class MmFolderWork(db.Model):
    """Junction table linking work items to folders"""
    __tablename__ = 'mm_folder_work'
    __table_args__ = {'schema': 'mm'}
    
    w_id = db.Column(db.Integer, primary_key=True)
    folder_id = db.Column(db.Integer, primary_key=True)
    date_uploaded = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    m_views = db.Column(db.Integer, default=0)
    
    def to_dict(self):
        return {
            'w_id': self.w_id,
            'folder_id': self.folder_id,
            'date_uploaded': self.date_uploaded.isoformat() if self.date_uploaded else None,
            'm_views': self.m_views
        }
