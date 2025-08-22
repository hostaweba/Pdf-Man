import os

# Ensure paths are relative to the script location
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_FILE = os.path.join(BASE_DIR, "..", "resources", "pdfs.json")
THUMB_DIR = os.path.join(BASE_DIR, "..", "resources", "thumbnails")

# Create thumbnails directory if it doesn't exist
os.makedirs(THUMB_DIR, exist_ok=True)

