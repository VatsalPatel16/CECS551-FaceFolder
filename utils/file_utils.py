"""
File system utilities: image scanning, folder creation, photo copying.
"""
import os
import shutil
from pathlib import Path
import config


def scan_folder(folder_path):
    """
    Recursively scan a folder for image files.
    Returns sorted list of Path objects.
    """
    folder = Path(folder_path)
    if not folder.exists():
        raise FileNotFoundError(f'Folder not found: {folder_path}')

    image_files = []
    for ext in config.IMAGE_EXTENSIONS:
        image_files.extend(folder.rglob(f'*{ext}'))
        image_files.extend(folder.rglob(f'*{ext.upper()}'))

    # Deduplicate and sort
    seen = set()
    unique_files = []
    for f in sorted(image_files):
        if str(f) not in seen:
            seen.add(str(f))
            unique_files.append(f)
    return unique_files


def create_export_folders(output_path, clusters, progress_callback=None):
    """
    Create named subfolders and copy photos into them.
    A photo with multiple recognized faces goes into multiple folders.
    Returns summary dict.
    """
    output_dir = Path(output_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    summary = {}
    total_clusters = len(clusters)

    for i, cluster in enumerate(clusters):
        if cluster.get('is_ignored'):
            continue

        name = cluster.get('name') or f"Person_{cluster['id']}"
        # Sanitize folder name
        safe_name = ''.join(c for c in name if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_name:
            safe_name = f"Person_{cluster['id']}"

        folder = output_dir / safe_name
        folder.mkdir(exist_ok=True)

        copied = 0
        for img_path in cluster.get('images', []):
            src = Path(img_path)
            if src.exists():
                dst = folder / src.name
                # Handle name conflicts
                if dst.exists():
                    stem = src.stem
                    suffix = src.suffix
                    counter = 1
                    while dst.exists():
                        dst = folder / f'{stem}_{counter}{suffix}'
                        counter += 1
                shutil.copy2(str(src), str(dst))
                copied += 1

        summary[safe_name] = copied
        if progress_callback:
            progress_callback(i + 1, total_clusters, f'Exporting {safe_name}: {copied} photos')

    # Handle group photos (5+ faces in image)
    # Collect images that appear in 5+ clusters
    from collections import defaultdict
    image_cluster_count = defaultdict(int)
    for cluster in clusters:
        if not cluster.get('is_ignored'):
            for img_path in cluster.get('images', []):
                image_cluster_count[img_path] += 1

    group_photos = [p for p, count in image_cluster_count.items() if count >= 5]
    if group_photos:
        group_folder = output_dir / 'Group_Photos'
        group_folder.mkdir(exist_ok=True)
        for img_path in group_photos:
            src = Path(img_path)
            if src.exists():
                dst = group_folder / src.name
                if not dst.exists():
                    shutil.copy2(str(src), str(dst))
        summary['Group_Photos'] = len(group_photos)

    return summary
