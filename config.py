import os

class Config:
    # Shared database with mx_app
    # SQLAlchemy will auto-detect psycopg v3 from requirements.txt
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')
    SECRET_KEY = os.environ.get('SECRET_KEY')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
