"""
Thumbnail generation for the web UI.
"""
import cv2
import numpy as np
from pathlib import Path
from PIL import Image


def generate_thumbnail(image_path, bbox, output_path, size=200, padding=0.3):
    """
    Crop the face region from an image with padding and resize to (size x size).
    Falls back to full image thumbnail if bbox is None.
    """
    try:
        # Load image
        img = None
        try:
            img = cv2.imread(str(image_path))
            if img is not None:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        except Exception:
            pass

        if img is None:
            try:
                pil_img = Image.open(str(image_path)).convert('RGB')
                img = np.array(pil_img)
            except Exception:
                return False

        h, w = img.shape[:2]

        if bbox is not None:
            x1, y1, x2, y2 = [float(v) for v in bbox[:4]]
            face_w = x2 - x1
            face_h = y2 - y1

            # Add padding
            pad_x = face_w * padding
            pad_y = face_h * padding
            x1 = max(0, int(x1 - pad_x))
            y1 = max(0, int(y1 - pad_y))
            x2 = min(w, int(x2 + pad_x))
            y2 = min(h, int(y2 + pad_y))

            face_crop = img[y1:y2, x1:x2]
        else:
            # Full image thumbnail
            face_crop = img

        if face_crop.size == 0:
            face_crop = img

        # Resize to square
        pil_crop = Image.fromarray(face_crop)
        pil_crop = pil_crop.resize((size, size), Image.LANCZOS)

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        pil_crop.save(str(output_path), 'JPEG', quality=85)
        return True

    except Exception as e:
        return False


def generate_photo_thumbnail(image_path, output_path, size=400):
    """Generate a thumbnail for the full photo (used in cluster detail view)."""
    try:
        pil_img = Image.open(str(image_path)).convert('RGB')
        pil_img.thumbnail((size, size), Image.LANCZOS)
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        pil_img.save(str(output_path), 'JPEG', quality=85)
        return True
    except Exception:
        return False
