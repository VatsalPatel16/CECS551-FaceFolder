"""
FaceFolder — Unit Tests
Run with: pytest tests/test_pipeline.py -v
"""
import os
import sys
import shutil
import tempfile
import numpy as np
import pytest
from pathlib import Path
from PIL import Image

# Make sure project root is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def temp_image_dir():
    """Create a temporary directory with a few dummy JPEG images."""
    tmpdir = tempfile.mkdtemp()
    for i in range(5):
        img = Image.new('RGB', (100, 100), color=(i * 40, i * 20, 100))
        img.save(os.path.join(tmpdir, f'photo_{i:03d}.jpg'))
    # Also create a subdirectory with images
    subdir = os.path.join(tmpdir, 'subdir')
    os.makedirs(subdir)
    for i in range(3):
        img = Image.new('RGB', (80, 80), color=(255, i * 50, 0))
        img.save(os.path.join(subdir, f'sub_photo_{i}.jpg'))
    yield tmpdir
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def temp_output_dir():
    """Create a temporary output directory for export tests."""
    tmpdir = tempfile.mkdtemp()
    yield tmpdir
    shutil.rmtree(tmpdir, ignore_errors=True)


# ─── Test: scan_folder ────────────────────────────────────────────────────────

def test_scan_folder_finds_images(temp_image_dir):
    """scan_folder should find all image files recursively."""
    from utils.file_utils import scan_folder
    found = scan_folder(temp_image_dir)
    # 5 top-level + 3 in subdir = 8 total
    assert len(found) == 8, f"Expected 8 images, found {len(found)}"
    # All should be Path objects
    for p in found:
        assert isinstance(p, Path)
        assert p.exists()


def test_scan_folder_only_images(temp_image_dir):
    """scan_folder should not return non-image files."""
    # Create a text file
    txt_path = os.path.join(temp_image_dir, 'notes.txt')
    with open(txt_path, 'w') as f:
        f.write('This is not an image')

    from utils.file_utils import scan_folder
    found = scan_folder(temp_image_dir)
    for p in found:
        assert p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp', '.bmp'}


def test_scan_folder_missing_dir():
    """scan_folder should raise FileNotFoundError for missing directories."""
    from utils.file_utils import scan_folder
    with pytest.raises(FileNotFoundError):
        scan_folder('/nonexistent/path/that/does/not/exist')


def test_scan_folder_deduplicates(temp_image_dir):
    """scan_folder should not return duplicate paths."""
    from utils.file_utils import scan_folder
    found = scan_folder(temp_image_dir)
    paths_str = [str(p) for p in found]
    assert len(paths_str) == len(set(paths_str)), "Duplicate paths found!"


# ─── Test: FaceClusterer ──────────────────────────────────────────────────────

def test_clusterer_basic():
    """Two clearly similar embeddings should cluster together."""
    from ai_pipeline.clusterer import FaceClusterer
    clusterer = FaceClusterer(eps=0.5, min_samples=2)

    # Create two nearly identical embeddings (same cluster)
    e1 = np.zeros(512, dtype=np.float32)
    e1[0] = 1.0  # unit vector along axis 0

    e2 = np.zeros(512, dtype=np.float32)
    e2[0] = 0.99
    e2[1] = 0.01  # very close to e1

    # Normalize
    e1 = e1 / np.linalg.norm(e1)
    e2 = e2 / np.linalg.norm(e2)

    embeddings = np.stack([e1, e2], axis=0)
    labels = clusterer.cluster(embeddings)

    assert len(labels) == 2
    assert labels[0] == labels[1], "Similar embeddings should be in same cluster"
    assert labels[0] != -1, "Should not be labeled as noise"


def test_clusterer_noise():
    """Isolated embeddings should be labeled as noise (-1)."""
    from ai_pipeline.clusterer import FaceClusterer
    clusterer = FaceClusterer(eps=0.1, min_samples=3)  # strict settings

    # Create very different unit vectors
    embeddings = []
    for i in range(5):
        e = np.zeros(512, dtype=np.float32)
        e[i] = 1.0  # orthogonal unit vectors — maximally different
        embeddings.append(e)

    embedding_matrix = np.stack(embeddings, axis=0)
    labels = clusterer.cluster(embedding_matrix)

    # With strict settings and orthogonal vectors, all should be noise
    assert all(l == -1 for l in labels), f"All should be noise, got {labels}"


def test_clusterer_empty():
    """Empty input should return empty labels."""
    from ai_pipeline.clusterer import FaceClusterer
    clusterer = FaceClusterer()
    labels = clusterer.cluster(np.empty((0, 512), dtype=np.float32))
    assert len(labels) == 0


def test_clusterer_single():
    """Single embedding should return label 0."""
    from ai_pipeline.clusterer import FaceClusterer
    clusterer = FaceClusterer()
    e = np.random.randn(1, 512).astype(np.float32)
    e = e / np.linalg.norm(e)
    labels = clusterer.cluster(e)
    assert len(labels) == 1
    assert labels[0] == 0


def test_clusterer_set_params():
    """set_params should update eps and min_samples."""
    from ai_pipeline.clusterer import FaceClusterer
    clusterer = FaceClusterer(eps=0.5, min_samples=2)
    clusterer.set_params(eps=0.3, min_samples=5)
    assert clusterer.eps == 0.3
    assert clusterer.min_samples == 5


# ─── Test: FaceEmbedder ───────────────────────────────────────────────────────

def test_embedder_normalize_unit_vector():
    """Normalized embedding should have L2 norm = 1."""
    from ai_pipeline.embedder import FaceEmbedder
    raw = np.random.randn(512).astype(np.float32) * 5.0  # arbitrary scale
    normed = FaceEmbedder.normalize(raw)
    norm = np.linalg.norm(normed)
    assert abs(norm - 1.0) < 1e-5, f"Expected norm=1, got {norm}"


def test_embedder_normalize_zero():
    """Zero vector should remain zero (no NaN)."""
    from ai_pipeline.embedder import FaceEmbedder
    zero = np.zeros(512, dtype=np.float32)
    result = FaceEmbedder.normalize(zero)
    assert not np.any(np.isnan(result))
    assert np.allclose(result, 0)


def test_embedder_build_matrix_basic():
    """build_matrix should correctly stack embeddings."""
    from ai_pipeline.embedder import FaceEmbedder
    records = [
        {'embedding': np.random.randn(512).tolist(), 'image_path': 'a.jpg'},
        {'embedding': np.random.randn(512).tolist(), 'image_path': 'b.jpg'},
        {'embedding': None, 'image_path': 'c.jpg'},  # should be skipped
    ]
    matrix, valid_idx = FaceEmbedder.build_matrix(records)
    assert matrix.shape == (2, 512), f"Expected (2, 512), got {matrix.shape}"
    assert valid_idx == [0, 1]


def test_embedder_build_matrix_all_none():
    """build_matrix with all None embeddings returns empty matrix."""
    from ai_pipeline.embedder import FaceEmbedder
    records = [{'embedding': None}, {'embedding': None}]
    matrix, valid_idx = FaceEmbedder.build_matrix(records)
    assert matrix.shape == (0, 512)
    assert valid_idx == []


# ─── Test: file_utils.create_export_folders ───────────────────────────────────

def test_file_utils_create_export(temp_image_dir, temp_output_dir):
    """create_export_folders should create named subdirs and copy photos."""
    from utils.file_utils import scan_folder, create_export_folders

    images = scan_folder(temp_image_dir)
    image_paths = [str(p) for p in images[:4]]  # use first 4

    clusters = [
        {
            'id': 'cluster_0',
            'name': 'Alice',
            'is_ignored': False,
            'images': image_paths[:2],
            'faces': []
        },
        {
            'id': 'cluster_1',
            'name': 'Bob',
            'is_ignored': False,
            'images': image_paths[2:4],
            'faces': []
        },
        {
            'id': 'cluster_2',
            'name': 'Ignored Person',
            'is_ignored': True,
            'images': [],
            'faces': []
        }
    ]

    summary = create_export_folders(temp_output_dir, clusters)

    # Should create Alice and Bob folders (not Ignored Person)
    alice_dir = Path(temp_output_dir) / 'Alice'
    bob_dir = Path(temp_output_dir) / 'Bob'
    ignored_dir = Path(temp_output_dir) / 'Ignored Person'

    assert alice_dir.exists(), "Alice folder should be created"
    assert bob_dir.exists(), "Bob folder should be created"
    assert not ignored_dir.exists(), "Ignored cluster should not be exported"

    assert summary['Alice'] == 2
    assert summary['Bob'] == 2
    assert 'Ignored Person' not in summary


def test_file_utils_export_name_sanitization(temp_image_dir, temp_output_dir):
    """Folder names with special chars should be sanitized."""
    from utils.file_utils import scan_folder, create_export_folders

    images = [str(p) for p in scan_folder(temp_image_dir)[:1]]
    clusters = [{
        'id': 'cluster_0',
        'name': 'Alice/Bob: Best Friends!',
        'is_ignored': False,
        'images': images,
        'faces': []
    }]

    summary = create_export_folders(temp_output_dir, clusters)
    # The sanitized name should exist as a directory
    output_dirs = list(Path(temp_output_dir).iterdir())
    assert len(output_dirs) == 1
    folder_name = output_dirs[0].name
    # Should not contain / or : or !
    assert '/' not in folder_name
    assert ':' not in folder_name


# ─── Test: thumbnail generation ──────────────────────────────────────────────

def test_thumbnail_generation_full_image(temp_image_dir, tmp_path):
    """generate_thumbnail with no bbox should create a valid JPEG."""
    from utils.thumbnail import generate_thumbnail

    images = list(Path(temp_image_dir).glob('*.jpg'))
    assert len(images) > 0
    src = str(images[0])

    out_path = str(tmp_path / 'thumb_test.jpg')
    result = generate_thumbnail(src, bbox=None, output_path=out_path, size=100)

    assert result is True, "generate_thumbnail should return True"
    assert Path(out_path).exists(), "Thumbnail file should exist"

    # Verify it's a valid image
    img = Image.open(out_path)
    assert img.size == (100, 100), f"Expected 100x100, got {img.size}"


def test_thumbnail_generation_with_bbox(temp_image_dir, tmp_path):
    """generate_thumbnail with bbox should crop the face region."""
    from utils.thumbnail import generate_thumbnail

    images = list(Path(temp_image_dir).glob('*.jpg'))
    src = str(images[0])

    # bbox: [x1, y1, x2, y2] — within the 100x100 image
    bbox = [10, 10, 60, 60]
    out_path = str(tmp_path / 'thumb_bbox.jpg')
    result = generate_thumbnail(src, bbox=bbox, output_path=out_path, size=80)

    assert result is True
    assert Path(out_path).exists()
    img = Image.open(out_path)
    assert img.size == (80, 80)


def test_thumbnail_generation_missing_file(tmp_path):
    """generate_thumbnail with missing source should return False gracefully."""
    from utils.thumbnail import generate_thumbnail
    out_path = str(tmp_path / 'should_not_exist.jpg')
    result = generate_thumbnail('/nonexistent/file.jpg', bbox=None, output_path=out_path)
    assert result is False


def test_photo_thumbnail_generation(temp_image_dir, tmp_path):
    """generate_photo_thumbnail should create a proportionally scaled JPEG."""
    from utils.thumbnail import generate_photo_thumbnail

    images = list(Path(temp_image_dir).glob('*.jpg'))
    src = str(images[0])
    out_path = str(tmp_path / 'photo_thumb.jpg')
    result = generate_photo_thumbnail(src, out_path, size=200)

    assert result is True
    assert Path(out_path).exists()
    img = Image.open(out_path)
    # Dimensions should be <= 200
    assert img.size[0] <= 200
    assert img.size[1] <= 200


# ─── Test: quality scoring ────────────────────────────────────────────────────

def test_quality_score_nonzero(temp_image_dir):
    """score_image should return a non-negative float for a valid image."""
    from ai_pipeline.quality import score_image
    images = list(Path(temp_image_dir).glob('*.jpg'))
    score = score_image(str(images[0]))
    assert isinstance(score, float)
    assert score >= 0.0


def test_quality_score_missing_file():
    """score_image should return 0.0 for missing file."""
    from ai_pipeline.quality import score_image
    score = score_image('/nonexistent/image.jpg')
    assert score == 0.0


def test_find_best_photo(temp_image_dir):
    """find_best_photo should return a valid path from the input list."""
    from ai_pipeline.quality import find_best_photo
    images = [str(p) for p in Path(temp_image_dir).glob('*.jpg')]
    best = find_best_photo(images)
    assert best is not None
    assert best in images


def test_find_best_photo_empty():
    """find_best_photo with empty list should return None."""
    from ai_pipeline.quality import find_best_photo
    assert find_best_photo([]) is None


# ─── Run as script ────────────────────────────────────────────────────────────
if __name__ == '__main__':
    pytest.main([__file__, '-v'])
