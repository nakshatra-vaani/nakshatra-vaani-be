import sys
import os

# Add the project root directory to the python path to make imports from `app` work seamlessly on Vercel
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app
