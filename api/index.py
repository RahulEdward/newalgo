import os
from flask import Flask

# Create a simple Flask app
app = Flask(__name__)

# Basic configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')

# Basic route for health check
@app.route('/')
def index():
    return {"status": "AlgoGenie API is running", "version": "1.0.01"}

@app.route('/health')
def health():
    return {"status": "healthy", "service": "algogenie"}

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return {"error": "Not found"}, 404

@app.errorhandler(500)
def internal_error(error):
    return {"error": "Internal server error"}, 500

# Export the app for Vercel
# Vercel will automatically detect the 'app' variable
# For local development
if __name__ == '__main__':
    app.run(debug=True)