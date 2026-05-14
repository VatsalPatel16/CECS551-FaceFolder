"""
Main orchestrator: scan folder -> detect faces -> cluster -> build result structure.
"""
import os
import json
import queue
import threading
import numpy as np
from pathlib import Path

from .detector import FaceDetector
from .clusterer import FaceClusterer
from .embedder import FaceEmbedder
from .quality import score_image
from utils.file_utils import scan_folder
from utils.thumbnail import generate_thumbnail
import config


class FacePipeline:
    def __init__(self):
        self.detector = None
        self.clusterer = FaceClusterer(
            eps=config.DBSCAN_EPS,
            min_samples=config.DBSCAN_MIN_SAMPLES
        )
        self.progress_queue = queue.Queue()
        self.is_running = False
        self.results = None  # Stored after processing
        self._lock = threading.Lock()

    def _ensure_detector(self):
        if self.detector is None:
            self.detector = FaceDetector(
                model_dir=config.MODEL_DIR,
                threshold=config.DETECTOR_THRESHOLD
            )

    def emit_progress(self, stage, current, total, message=''):
        self.progress_queue.put({
            'stage': stage,
            'current': current,
            'total': total,
            'message': message,
            'percent': int(current / total * 100) if total > 0 else 0
        })

    def run(self, folder_path, eps=None, min_samples=None):
        """
        Full pipeline: scan -> detect -> embed -> cluster -> build clusters.
        Runs synchronously; call in a background thread from Flask.
        """
        with self._lock:
            self.is_running = True
            self.results = None

        try:
            if eps is not None:
                self.clusterer.set_params(eps=float(eps))
            if min_samples is not None:
                self.clusterer.set_params(min_samples=int(min_samples))

            # Step 1: Scan folder
            self.emit_progress('scanning', 0, 1, 'Scanning folder for images...')
            image_paths = scan_folder(folder_path)
            total_images = len(image_paths)
            self.emit_progress('scanning', 1, 1, f'Found {total_images} images')

            if total_images == 0:
                with self._lock:
                    self.results = {'clusters': [], 'stats': {'total_images': 0, 'total_faces': 0, 'total_clusters': 0}}
                    self.is_running = False
                self.emit_progress('done', 1, 1, 'No images found')
                return

            # Step 2: Detect faces (in batches)
            self._ensure_detector()
            all_face_records = []  # List of {image_path, bbox, landmarks, embedding, confidence}

            batch_size = config.BATCH_SIZE
            for batch_start in range(0, total_images, batch_size):
                batch = image_paths[batch_start:batch_start + batch_size]
                for i, img_path in enumerate(batch):
                    global_i = batch_start + i
                    self.emit_progress(
                        'detecting',
                        global_i + 1,
                        total_images,
                        f'Detecting faces: {global_i + 1}/{total_images}'
                    )
                    faces = self.detector.detect_faces(img_path)
                    for face in faces:
                        face['image_path'] = str(img_path)
                        all_face_records.append(face)

            total_faces = len(all_face_records)
            self.emit_progress('embedding', total_faces, total_faces, f'Found {total_faces} faces, clustering...')

            # Step 3: Build embedding matrix
            embedding_matrix, valid_indices = FaceEmbedder.build_matrix(all_face_records)
            valid_records = [all_face_records[i] for i in valid_indices]

            # Step 4: Cluster
            self.emit_progress('clustering', 0, 1, 'Running DBSCAN clustering...')
            if len(embedding_matrix) > 0:
                labels = self.clusterer.cluster(embedding_matrix)
            else:
                labels = np.array([], dtype=int)
            self.emit_progress('clustering', 1, 1, 'Clustering complete')

            # Step 5: Build cluster mapping
            cluster_map = {}  # label -> list of records
            for idx, label in enumerate(labels):
                label = int(label)
                if label not in cluster_map:
                    cluster_map[label] = []
                cluster_map[label].append(valid_records[idx])

            # Step 6: Build structured cluster data (sorted by size descending)
            thumbnail_base = os.path.join(config.BASE_DIR, 'static', 'thumbnails')
            os.makedirs(thumbnail_base, exist_ok=True)

            clusters = []
            for label, records in cluster_map.items():
                is_unknown = label == -1
                cluster_id = f'cluster_{label}' if label >= 0 else 'unknown'

                # Select representative face (closest to centroid)
                embeddings = np.array([FaceEmbedder.normalize(r['embedding']) for r in records if r['embedding']])
                if len(embeddings) > 0:
                    centroid = embeddings.mean(axis=0)
                    dists = np.linalg.norm(embeddings - centroid, axis=1)
                    rep_idx = int(np.argmin(dists))
                    representative = records[rep_idx]
                else:
                    representative = records[0]

                # Generate thumbnail for representative face
                thumb_filename = f'{cluster_id}_thumb.jpg'
                thumb_path = os.path.join(thumbnail_base, thumb_filename)
                generate_thumbnail(
                    representative['image_path'],
                    representative.get('bbox'),
                    thumb_path,
                    size=config.THUMBNAIL_SIZE
                )

                # Collect unique images in this cluster
                unique_images = list({r['image_path'] for r in records})

                # Quality scoring — find highlight image
                highlight = None
                if len(unique_images) > 0:
                    try:
                        scores = [(p, score_image(p)) for p in unique_images]
                        highlight = max(scores, key=lambda x: x[1])[0]
                    except Exception:
                        highlight = unique_images[0]

                clusters.append({
                    'id': cluster_id,
                    'label': label,
                    'name': '',
                    'size': len(unique_images),
                    'face_count': len(records),
                    'is_unknown': is_unknown,
                    'is_ignored': False,
                    'thumbnail': f'thumbnails/{thumb_filename}',
                    'highlight': highlight,
                    'images': unique_images,
                    'faces': [
                        {
                            'image_path': r['image_path'],
                            'bbox': r['bbox'],
                            'confidence': r['confidence']
                        }
                        for r in records
                    ]
                })

            # Sort: named/valid clusters by size desc, unknown last
            named_clusters = [c for c in clusters if not c['is_unknown']]
            unknown_clusters = [c for c in clusters if c['is_unknown']]
            named_clusters.sort(key=lambda x: x['size'], reverse=True)
            clusters = named_clusters + unknown_clusters

            stats = {
                'total_images': total_images,
                'total_faces': total_faces,
                'total_clusters': len(named_clusters),
                'unknown_faces': len(unknown_clusters[0]['images']) if unknown_clusters else 0
            }

            with self._lock:
                self.results = {
                    'clusters': clusters,
                    'stats': stats,
                    'folder_path': str(folder_path)
                }
                self.is_running = False

            self.emit_progress('done', total_images, total_images, f'Done! Found {len(named_clusters)} people')

        except Exception as e:
            import traceback
            error_msg = f'Pipeline error: {str(e)}\n{traceback.format_exc()}'
            with self._lock:
                self.results = {'error': error_msg, 'clusters': [], 'stats': {}}
                self.is_running = False
            self.emit_progress('error', 0, 1, error_msg)

    def get_results(self):
        with self._lock:
            return self.results

    def get_status(self):
        with self._lock:
            return self.is_running
