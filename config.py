import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, 'models')
THUMBNAIL_DIR = os.path.join(BASE_DIR, 'static', 'thumbnails')
UPLOAD_FOLDER = None  # Set dynamically

# AI Pipeline settings
DETECTOR_THRESHOLD = 0.5
DBSCAN_EPS = 0.5
DBSCAN_MIN_SAMPLES = 2
BATCH_SIZE = 50
THUMBNAIL_SIZE = 200
FACE_CROP_SIZE = 112

# Supported image extensions
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp', '.bmp'}

# LLM (optional, for smart naming)
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')

SECRET_KEY = 'facefolder-secret-key-2024'
