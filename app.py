"""
FaceFolder — Flask Application Entry Point
CECS 551 Term Project, Team 13
"""
import os
import json
import threading
import time
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_file, Response, stream_with_context
import config
from ai_pipeline.pipeline import FacePipeline
from utils.file_utils import scan_folder, create_export_folders
from utils.thumbnail import generate_thumbnail, generate_photo_thumbnail

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# Global pipeline instance
pipeline = FacePipeline()
_pipeline_thread = None

# ─── Helpers ────────────────────────────────────────────────────────────────

def get_image_id(image_path):
    """Create a stable ID from image path."""
    import hashlib
    return hashlib.md5(str(image_path).encode()).hexdigest()[:16]


# ─── Routes ─────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/upload-folder', methods=['POST'])
def upload_folder():
    data = request.get_json()
    folder_path = data.get('folder_path', '').strip()

    if not folder_path:
        return jsonify({'error': 'No folder path provided'}), 400

    folder = Path(folder_path)
    if not folder.exists():
        return jsonify({'error': f'Folder does not exist: {folder_path}'}), 400
    if not folder.is_dir():
        return jsonify({'error': 'Path is not a directory'}), 400

    try:
        images = scan_folder(folder_path)
        return jsonify({
            'success': True,
            'folder_path': str(folder),
            'image_count': len(images),
            'message': f'Found {len(images)} images'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/process', methods=['POST'])
def process():
    global _pipeline_thread

    data = request.get_json() or {}
    folder_path = data.get('folder_path', '').strip()
    eps = data.get('eps', config.DBSCAN_EPS)
    min_samples = data.get('min_samples', config.DBSCAN_MIN_SAMPLES)

    if not folder_path:
        return jsonify({'error': 'No folder path provided'}), 400

    if pipeline.get_status():
        return jsonify({'error': 'Pipeline already running'}), 409

    def run_pipeline():
        pipeline.run(folder_path, eps=eps, min_samples=min_samples)

    _pipeline_thread = threading.Thread(target=run_pipeline, daemon=True)
    _pipeline_thread.start()

    return jsonify({'success': True, 'message': 'Processing started'})


@app.route('/api/progress')
def progress():
    """SSE endpoint for real-time progress updates."""
    def generate():
        yield 'data: {"stage": "connected", "message": "Connected"}\n\n'
        while True:
            try:
                event = pipeline.progress_queue.get(timeout=30)
                yield f'data: {json.dumps(event)}\n\n'
                if event.get('stage') in ('done', 'error'):
                    break
            except Exception:
                yield 'data: {"stage": "heartbeat"}\n\n'

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive'
        }
    )


@app.route('/api/clusters', methods=['GET'])
def get_clusters():
    results = pipeline.get_results()
    if results is None:
        return jsonify({'clusters': [], 'stats': {}, 'ready': False})
    if 'error' in results:
        return jsonify({'error': results['error']}), 500

    clusters = results.get('clusters', [])
    # Return lightweight cluster info (no full image lists)
    cluster_summaries = []
    for c in clusters:
        if c.get('is_ignored'):
            continue
        cluster_summaries.append({
            'id': c['id'],
            'name': c['name'],
            'size': c['size'],
            'face_count': c['face_count'],
            'is_unknown': c['is_unknown'],
            'thumbnail': c['thumbnail'],
        })
    return jsonify({
        'clusters': cluster_summaries,
        'stats': results.get('stats', {}),
        'ready': True
    })


@app.route('/api/cluster/<cluster_id>', methods=['GET'])
def get_cluster(cluster_id):
    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results yet'}), 404

    clusters = results.get('clusters', [])
    cluster = next((c for c in clusters if c['id'] == cluster_id), None)
    if cluster is None:
        return jsonify({'error': 'Cluster not found'}), 404

    # Return full cluster with image IDs
    images_with_ids = []
    for img_path in cluster.get('images', []):
        img_id = get_image_id(img_path)
        # Find faces for this image
        faces_in_image = [f for f in cluster.get('faces', []) if f['image_path'] == img_path]
        images_with_ids.append({
            'id': img_id,
            'path': img_path,
            'faces': faces_in_image
        })

    return jsonify({
        'id': cluster['id'],
        'name': cluster['name'],
        'size': cluster['size'],
        'face_count': cluster['face_count'],
        'is_unknown': cluster['is_unknown'],
        'thumbnail': cluster['thumbnail'],
        'highlight': cluster.get('highlight'),
        'images': images_with_ids
    })


@app.route('/api/cluster/<cluster_id>/name', methods=['PUT'])
def update_cluster_name(cluster_id):
    data = request.get_json()
    name = data.get('name', '').strip()

    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    clusters = results.get('clusters', [])
    cluster = next((c for c in clusters if c['id'] == cluster_id), None)
    if cluster is None:
        return jsonify({'error': 'Cluster not found'}), 404

    cluster['name'] = name
    return jsonify({'success': True, 'name': name})


@app.route('/api/cluster/merge', methods=['POST'])
def merge_clusters():
    data = request.get_json()
    source_id = data.get('source_id')
    target_id = data.get('target_id')

    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    clusters = results.get('clusters', [])
    source = next((c for c in clusters if c['id'] == source_id), None)
    target = next((c for c in clusters if c['id'] == target_id), None)

    if not source or not target:
        return jsonify({'error': 'Cluster(s) not found'}), 404

    # Merge source into target
    target_images = set(target['images'])
    for img in source['images']:
        if img not in target_images:
            target['images'].append(img)
            target_images.add(img)
    target['faces'].extend(source['faces'])
    target['size'] = len(target['images'])
    target['face_count'] = len(target['faces'])

    # Mark source as ignored
    source['is_ignored'] = True

    return jsonify({'success': True, 'merged_into': target_id, 'new_size': target['size']})


@app.route('/api/cluster/<cluster_id>', methods=['DELETE'])
def delete_cluster(cluster_id):
    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    clusters = results.get('clusters', [])
    cluster = next((c for c in clusters if c['id'] == cluster_id), None)
    if cluster is None:
        return jsonify({'error': 'Cluster not found'}), 404

    cluster['is_ignored'] = True
    return jsonify({'success': True})


@app.route('/api/export', methods=['POST'])
def export_folders():
    data = request.get_json()
    output_path = data.get('output_path', '').strip()

    if not output_path:
        return jsonify({'error': 'No output path provided'}), 400

    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results to export'}), 404

    clusters = results.get('clusters', [])
    active_clusters = [c for c in clusters if not c.get('is_ignored')]

    try:
        summary = create_export_folders(output_path, active_clusters)
        total_photos = sum(summary.values())
        return jsonify({
            'success': True,
            'output_path': output_path,
            'summary': summary,
            'total_photos': total_photos,
            'folders_created': len(summary)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/thumbnail/<img_id>')
def serve_thumbnail(img_id):
    """Serve a 200x200 face thumbnail."""
    # Check static/thumbnails first
    thumb_dir = os.path.join(config.BASE_DIR, 'static', 'thumbnails')
    for fname in os.listdir(thumb_dir) if os.path.exists(thumb_dir) else []:
        if img_id in fname:
            return send_file(os.path.join(thumb_dir, fname), mimetype='image/jpeg')
    return jsonify({'error': 'Not found'}), 404


@app.route('/api/photo/<img_id>')
def serve_photo(img_id):
    """Serve the full-resolution photo."""
    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    clusters = results.get('clusters', [])
    for cluster in clusters:
        for img_path in cluster.get('images', []):
            if get_image_id(img_path) == img_id:
                p = Path(img_path)
                if p.exists():
                    return send_file(str(p))
    return jsonify({'error': 'Photo not found'}), 404


@app.route('/api/photo-thumb/<img_id>')
def serve_photo_thumb(img_id):
    """Serve a 400px thumbnail of a full photo."""
    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    thumb_dir = os.path.join(config.BASE_DIR, 'static', 'thumbnails', 'photos')
    os.makedirs(thumb_dir, exist_ok=True)
    thumb_path = os.path.join(thumb_dir, f'{img_id}.jpg')

    if not os.path.exists(thumb_path):
        clusters = results.get('clusters', [])
        found = False
        for cluster in clusters:
            for img_path in cluster.get('images', []):
                if get_image_id(img_path) == img_id:
                    generate_photo_thumbnail(img_path, thumb_path, size=400)
                    found = True
                    break
            if found:
                break

    if os.path.exists(thumb_path):
        return send_file(thumb_path, mimetype='image/jpeg')
    return jsonify({'error': 'Not found'}), 404


@app.route('/api/stats')
def get_stats():
    results = pipeline.get_results()
    if results is None:
        return jsonify({'ready': False, 'stats': {}})
    return jsonify({'ready': True, 'stats': results.get('stats', {})})


@app.route('/api/suggest-names', methods=['POST'])
def suggest_names():
    """Use Claude API to suggest names for clusters (LLM enhanced feature)."""
    data = request.get_json()
    clusters_info = data.get('clusters', [])

    if not config.ANTHROPIC_API_KEY:
        return jsonify({'error': 'Anthropic API key not configured'}), 400

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

        # Build prompt
        cluster_descriptions = []
        for c in clusters_info:
            desc = f"- Cluster {c['id']}: {c['size']} photos, appears in {c.get('face_count', c['size'])} faces"
            cluster_descriptions.append(desc)

        prompt = f"""You are helping organize event photos. Here are the face clusters found:

{chr(10).join(cluster_descriptions)}

The clusters are sorted by frequency (most photos first). Suggest descriptive group names for these clusters based on their relative frequency at what appears to be a wedding or social event. Use names like:
- 'Bride & Groom' or 'Couple' for the most photographed pair
- 'Main Subject' for the single most photographed person
- 'Family Member', 'Close Friend', 'Guest' for others based on frequency
- 'Background Guest' for low-frequency appearances

Return a JSON array of objects with 'cluster_id' and 'suggested_name' fields only."""

        message = client.messages.create(
            model='claude-sonnet-4-6',
            max_tokens=1024,
            messages=[{'role': 'user', 'content': prompt}]
        )

        response_text = message.content[0].text
        # Try to parse JSON from response
        import re
        json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
        if json_match:
            suggestions = json.loads(json_match.group())
            return jsonify({'success': True, 'suggestions': suggestions})
        else:
            return jsonify({'success': False, 'error': 'Could not parse suggestions'})

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/export-report', methods=['POST'])
def export_report():
    """Generate a text summary report."""
    results = pipeline.get_results()
    if results is None:
        return jsonify({'error': 'No results'}), 404

    data = request.get_json() or {}
    output_path = data.get('output_path', os.path.expanduser('~'))

    clusters = results.get('clusters', [])
    stats = results.get('stats', {})

    report_lines = [
        'FaceFolder — Export Report',
        '=' * 40,
        f"Total Images Processed: {stats.get('total_images', 0)}",
        f"Total Faces Detected: {stats.get('total_faces', 0)}",
        f"Total People Identified: {stats.get('total_clusters', 0)}",
        '',
        'Clusters:',
        '-' * 40,
    ]

    for c in clusters:
        if c.get('is_ignored'):
            continue
        name = c.get('name') or f"Person {c['id']}"
        report_lines.append(f"  {name}: {c['size']} photos ({c['face_count']} faces)")

    report_text = '\n'.join(report_lines)
    report_path = os.path.join(output_path, 'facefolder_report.txt')

    try:
        with open(report_path, 'w') as f:
            f.write(report_text)
        return jsonify({'success': True, 'report_path': report_path})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    os.makedirs(config.MODEL_DIR, exist_ok=True)
    os.makedirs(os.path.join(config.BASE_DIR, 'static', 'thumbnails'), exist_ok=True)
    import webbrowser
    port = int(os.environ.get('PORT', 8600))
    print(f'\nFaceFolder starting at http://localhost:{port}')
    print('Opening browser...\n')
    threading.Timer(1.5, lambda: webbrowser.open(f'http://localhost:{port}')).start()
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
