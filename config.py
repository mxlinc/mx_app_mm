import os

class Config:
    # Shared database with mx_app
    # Fix DATABASE_URL format for psycopg2: postgresql:// -> postgresql+psycopg2://
    db_url = os.environ.get('DATABASE_URL', '')
    if db_url.startswith('postgresql://'):
        db_url = db_url.replace('postgresql://', 'postgresql+psycopg2://', 1)
    SQLALCHEMY_DATABASE_URI = db_url
    SECRET_KEY = os.environ.get('SECRET_KEY')
