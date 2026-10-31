import os
import shutil
import hashlib
import json
from pathlib import Path
from datetime import datetime

DOWNLOADS_DIR = Path.home() / "Downloads"
MANIFEST_FILE = Path.home() / ".openjarvis/.state/downloads_undo_manifest.json"

CATEGORIES = {
    "Documents": [".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".md", ".rtf"],
    "Images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".heic", ".tiff", ".bmp"],
    "Media": [".mp3", ".mp4", ".mov", ".wav", ".mkv", ".m4a", ".aac", ".flac"],
    "Installers & Archives": [".dmg", ".pkg", ".zip", ".tar.gz", ".tar", ".gz", ".rar", ".7z", ".iso"],
    "Code & Web": [".py", ".js", ".ts", ".html", ".css", ".json", ".sh", ".swift", ".rs", ".cpp", ".c", ".java"]
}

def get_file_hash(path, chunk_size=65536):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(chunk_size):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None

def analyze_downloads():
    """Analyze downloads folder for count, size, categories, and duplicates."""
    try:
        if not DOWNLOADS_DIR.exists():
            return "Downloads folder does not exist, Sir."
        files = [f for f in DOWNLOADS_DIR.iterdir() if f.is_file() and not f.name.startswith(".")]
    except PermissionError:
        return (
            "📁 **DOWNLOADS AUDIT REPORT**\n"
            "• **Total files:** Access restricted by macOS sandbox / permissions.\n"
            "• Full disk access is required to audit files, Sir."
        )
    total_size = sum(f.stat().st_size for f in files)
    total_size_mb = round(total_size / (1024 * 1024), 1)

    # Detect duplicates by size first, then hash
    size_map = {}
    duplicates = []
    for f in files:
        sz = f.stat().st_size
        if sz > 1024 * 10:  # Only check files > 10KB
            size_map.setdefault(sz, []).append(f)

    for sz, flist in size_map.items():
        if len(flist) > 1:
            hashes = {}
            for f in flist:
                h = get_file_hash(f)
                if h:
                    if h in hashes:
                        duplicates.append((f.name, hashes[h].name, round(sz / (1024*1024), 1)))
                    else:
                        hashes[h] = f

    # Identify large files > 200MB
    large_files = [(f.name, round(f.stat().st_size / (1024 * 1024), 1)) for f in files if f.stat().st_size > 200 * 1024 * 1024]
    large_files.sort(key=lambda x: x[1], reverse=True)

    summary = (
        f"📊 **DOWNLOADS AUDIT REPORT**\n"
        f"• Total files: **{len(files)}** files ({total_size_mb} MB total)\n"
        f"• Exact duplicates found: **{len(duplicates)}** pairs\n"
        f"• Large files (>200MB): **{len(large_files)}** files\n"
    )

    if duplicates:
        summary += "\n**Duplicate Samples:**\n"
        for d in duplicates[:3]:
            summary += f"• `{d[0]}` is identical to `{d[1]}` ({d[2]} MB)\n"

    if large_files:
        summary += "\n**Largest Files:**\n"
        for l in large_files[:3]:
            summary += f"• `{l[0]}` ({l[1]} MB)\n"

    return summary

def preview_downloads_cleanup(downloads_dir=None):
    """Generate a structured dry-run execution plan without moving any files."""
    target_dir = Path(downloads_dir) if downloads_dir else DOWNLOADS_DIR
    if not target_dir.exists():
        return "Downloads folder not found, Sir."
    files = [f for f in target_dir.iterdir() if f.is_file() and not f.name.startswith(".") and not f.name.endswith(".download")]
    if not files:
        return "Your Downloads folder is already clean and organized, Sir. No actions needed."

    category_counts = {}
    planned_moves = []
    for file_path in files:
        ext = file_path.suffix.lower()
        target_category = "Other"
        for cat, ext_list in CATEGORIES.items():
            if ext in ext_list:
                target_category = cat
                break
        category_counts[target_category] = category_counts.get(target_category, 0) + 1
        planned_moves.append(f"• `{file_path.name}` ➔ `{target_category}/`")

    lines = [
        f"📋 **DOWNLOADS CLEANUP DRY-RUN PREVIEW**",
        f"Found **{len(files)}** loose files staged for reorganization:\n"
    ]
    for cat, count in sorted(category_counts.items()):
        lines.append(f"• **{cat}**: {count} files")
    lines.append("\n**Planned Operations Preview (First 5):**")
    for m in planned_moves[:5]:
        lines.append(m)
    lines.append("\n*To execute, say 'organize downloads' or 'confirm organize downloads'.*")
    return "\n".join(lines)

def organize_downloads(downloads_dir=None, dry_run: bool = False):
    """Safely categorize loose files in ~/Downloads into organized subfolders."""
    target_dir = Path(downloads_dir) if downloads_dir else DOWNLOADS_DIR
    if dry_run:
        return preview_downloads_cleanup(downloads_dir=target_dir)

    if not target_dir.exists():
        return "Downloads folder not found, Sir."

    # Identify files in root of Downloads
    files = [f for f in target_dir.iterdir() if f.is_file() and not f.name.startswith(".") and not f.name.endswith(".download")]
    if not files:
        return "Your Downloads folder is already clean and organized, Sir."

    manifest = {
        "timestamp": datetime.now().isoformat(),
        "moves": []
    }

    moved_count = 0
    category_counts = {}

    for file_path in files:
        ext = file_path.suffix.lower()
        target_category = "Other"

        for cat, ext_list in CATEGORIES.items():
            if ext in ext_list:
                target_category = cat
                break

        # Don't move files that are already inside folders
        cat_dir = DOWNLOADS_DIR / target_category
        cat_dir.mkdir(parents=True, exist_ok=True)

        target_path = cat_dir / file_path.name
        # Handle collision if destination name already exists
        if target_path.exists():
            stem = file_path.stem
            suffix = file_path.suffix
            counter = 1
            while target_path.exists():
                target_path = cat_dir / f"{stem}_{counter}{suffix}"
                counter += 1

        try:
            shutil.move(str(file_path), str(target_path))
            manifest["moves"].append({
                "from": str(file_path),
                "to": str(target_path)
            })
            moved_count += 1
            category_counts[target_category] = category_counts.get(target_category, 0) + 1
        except Exception as e:
            print(f"Error moving {file_path.name}: {e}")

    # Save undo manifest
    MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    res = [f"📁 **DOWNLOADS ORGANIZED SUCCESSFULLY**\nOrganized **{moved_count}** files into categorized folders, Sir:\n"]
    for cat, count in sorted(category_counts.items()):
        res.append(f"• **{cat}**: {count} files")

    res.append("\n*Safety Manifest created. Say 'undo organize downloads' if you ever wish to revert.*")
    return "\n".join(res)

def undo_organize():
    """Revert last organization using saved manifest."""
    if not MANIFEST_FILE.exists():
        return "No reorganization manifest found to undo, Sir."

    try:
        manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        moves = manifest.get("moves", [])
        reverted = 0
        for m in moves:
            src = Path(m["to"])
            orig = Path(m["from"])
            if src.exists():
                shutil.move(str(src), str(orig))
                reverted += 1
        MANIFEST_FILE.unlink()
        return f"Reverted {reverted} files back to root Downloads, Sir."
    except Exception as e:
        return f"Undo operation encountered an error, Sir: {e}"
