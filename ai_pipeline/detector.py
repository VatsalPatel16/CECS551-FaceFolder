"""
Face detection using insightface (RetinaFace via buffalo_l model pack).
"""
import os
import cv2
import numpy as np


class FaceDetector:
    def __init__(self, model_dir='./models', threshold=0.5):
        self.threshold = threshold
        self.app = None
        self._init_model(model_dir)

    def _init_model(self, model_dir):
        import insightface
        os.makedirs(model_dir, exist_ok=True)
        self.app = insightface.app.FaceAnalysis(
            name='buffalo_l',
            root=model_dir,
            allowed_modules=['detection', 'recognition']
        )
        self.app.prepare(ctx_id=-1, det_size=(640, 640))  # ctx_id=-1 = CPU

    def detect_faces(self, image_path):
        """
        Detect all faces in an image.
        Returns list of dicts: {bbox, landmarks, embedding, confidence}
        """
        try:
            img = cv2.imread(str(image_path))
            if img is None:
                # Try with PIL for HEIC support
                from PIL import Image
                pil_img = Image.open(str(image_path)).convert('RGB')
                img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            return []

        if img is None:
            return []

        try:
            faces = self.app.get(img)
        except Exception as e:
            return []

        results = []
        for face in faces:
            if face.det_score < self.threshold:
                continue
            results.append({
                'bbox': face.bbox.tolist(),
                'landmarks': face.kps.tolist() if face.kps is not None else None,
                'embedding': face.normed_embedding.tolist() if face.normed_embedding is not None else None,
                'confidence': float(face.det_score)
            })
        return results
