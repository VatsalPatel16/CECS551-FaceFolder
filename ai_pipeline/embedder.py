"""
Face embedding — insightface buffalo_l provides ArcFace embeddings directly.
This module is a thin wrapper for clarity.
"""
import numpy as np


class FaceEmbedder:
    """
    Embeddings are already computed by insightface detector (normed_embedding).
    This class provides utility methods for embedding operations.
    """

    @staticmethod
    def normalize(embedding):
        """L2-normalize an embedding vector."""
        embedding = np.array(embedding, dtype=np.float32)
        norm = np.linalg.norm(embedding)
        if norm == 0:
            return embedding
        return embedding / norm

    @staticmethod
    def build_matrix(face_records):
        """
        Build an (N, 512) embedding matrix from a list of face records.
        Each face_record must have an 'embedding' key.
        Returns (matrix, valid_indices) — skips faces with None embedding.
        """
        embeddings = []
        valid_indices = []
        for i, record in enumerate(face_records):
            emb = record.get('embedding')
            if emb is not None:
                embeddings.append(FaceEmbedder.normalize(emb))
                valid_indices.append(i)
        if not embeddings:
            return np.empty((0, 512), dtype=np.float32), []
        return np.array(embeddings, dtype=np.float32), valid_indices
