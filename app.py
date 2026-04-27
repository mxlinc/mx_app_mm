from flask import Flask, send_from_directory
from config import Config
import os

app = Flask(__name__)
app.config.from_object(Config)

# Serve static packages
@app.route('/packages/<path:filename>')
def serve_package(filename):
    return send_from_directory('packages', filename)

@app.route('/')
def index():
    return "MM Package Server Running"

if __name__ == '__main__':
    app.run(debug=False, port=int(os.environ.get('PORT', 5000)))
