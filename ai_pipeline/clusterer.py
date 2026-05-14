"""
DBSCAN clustering of face embeddings.
"""
from sklearn.cluster import DBSCAN
import numpy as np


class FaceClusterer:
    def __init__(self, eps=0.5, min_samples=2):
        self.eps = eps
        self.min_samples = min_samples

    def cluster(self, embeddings):
        """
        Cluster face embeddings using DBSCAN with cosine metric.
        embeddings: np.array of shape (N, 512), L2-normalized.
        Returns: array of labels (length N). Label -1 = noise/unknown.
        """
        if len(embeddings) == 0:
            return np.array([], dtype=int)
        if len(embeddings) == 1:
            return np.array([0], dtype=int)

        clustering = DBSCAN(
            eps=self.eps,
            min_samples=self.min_samples,
            metric='cosine',
            n_jobs=-1
        ).fit(embeddings)
        return clustering.labels_

    def set_params(self, eps=None, min_samples=None):
        if eps is not None:
            self.eps = eps
        if min_samples is not None:
            self.min_samples = min_samples
