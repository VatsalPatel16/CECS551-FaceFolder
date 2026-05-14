"""
Image quality scoring using Laplacian variance (blur detection).
"""
import cv2
import numpy as np


def compute_laplacian_variance(image_path):
    """Compute Laplacian variance as a sharpness/blur score."""
    try:
        img = cv2.imread(str(image_path))
        if img is None:
            return 0.0
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())
    except Exception:
        return 0.0


def compute_brightness(image_path):
    """Compute average brightness of the image."""
    try:
        img = cv2.imread(str(image_path))
        if img is None:
            return 0.0
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        return float(hsv[:, :, 2].mean())
    except Exception:
        return 0.0


def score_image(image_path):
    """
    Return a quality score for an image.
    Higher is better. Combines sharpness and brightness.
    """
    sharpness = compute_laplacian_variance(image_path)
    brightness = compute_brightness(image_path)
    # Penalize very dark (< 40) or overexposed (> 220) images
    brightness_penalty = 1.0
    if brightness < 40 or brightness > 220:
        brightness_penalty = 0.5
    return sharpness * brightness_penalty


def find_best_photo(image_paths):
    """Return the image path with the highest quality score."""
    if not image_paths:
        return None
    scores = [(path, score_image(path)) for path in image_paths]
    return max(scores, key=lambda x: x[1])[0]
