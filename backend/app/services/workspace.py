"""Project-isolated text workspace storage service.

This module provides safe, beginner-friendly functions to manage project files
and folders on the disk. It enforces strict workspace boundaries so that
code cannot read or write outside the assigned project folder (preventing path traversal).
It never executes code inside the workspace.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath
from fastapi import HTTPException
from app.core.config import settings

# Supported file extensions for reading/writing via the editor
TEXT_EXTENSIONS = {
    ".py", ".java", ".js", ".jsx", ".ts", ".tsx",
    ".html", ".css", ".json", ".sql", ".md", ".txt",
    ".yml", ".yaml", ".xml", ".svg", ".gitignore"
}


def get_workspace_root() -> Path:
    """Return the absolute root path where all project workspaces reside."""
    return Path(settings.ORBIT_WORKSPACE_ROOT).resolve()


def workspace_path(project_id: int) -> Path:
    """Get the absolute path for a specific project's workspace folder.
    
    Verifies that project_id is positive and stays strictly inside the workspace root.
    """
    if project_id < 1:
        raise HTTPException(
            status_code=422,
            detail="Project ID must be positive"
        )
    root = get_workspace_root()
    workspace = (root / f"project_{project_id}").resolve()
    if workspace.parent != root:
        raise HTTPException(
            status_code=400,
            detail="Invalid workspace"
        )
    return workspace


def ensure_workspace(project_id: int) -> Path:
    """Ensure the project directory exists with standard initial structure."""
    workspace = workspace_path(project_id)
    (workspace / "src").mkdir(parents=True, exist_ok=True)
    (workspace / "tests").mkdir(parents=True, exist_ok=True)
    
    readme_file = workspace / "README.md"
    if not readme_file.exists():
        initial_text = f"# ORBIT project {project_id}\n\nProject workspace managed by ORBIT.\n"
        readme_file.write_text(initial_text, encoding="utf-8")
    return workspace


def safe_path(project_id: int, relative_path: str, *, create_parent: bool = False) -> Path:
    """Validate and resolve a relative file path safely within the project workspace.
    
    Blocks path traversal (e.g. '../'), absolute paths, symlinks, and invalid characters.
    """
    if not isinstance(relative_path, str) or not relative_path.strip() or len(relative_path) > 512:
        raise HTTPException(
            status_code=422,
            detail="A workspace path between 1 and 512 characters is required"
        )
    
    cleaned_path = relative_path.strip()
    if cleaned_path.startswith(("/", "\\")):
        raise HTTPException(
            status_code=400,
            detail="Workspace paths must be relative and cannot contain traversal segments"
        )

    # Normalize backslashes to forward slashes
    normalized_path = cleaned_path.replace("\\", "/")
    pure_path = PurePosixPath(normalized_path)

    # Check for path traversal segments
    if pure_path.is_absolute() or any(part in {"", ".", ".."} for part in pure_path.parts):
        raise HTTPException(
            status_code=400,
            detail="Workspace paths must be relative and cannot contain traversal segments"
        )

    # Check for invalid characters
    invalid_chars = '<>:"|?*'
    for part in pure_path.parts:
        if any(char in part for char in invalid_chars):
            raise HTTPException(
                status_code=422,
                detail="Workspace path contains invalid filename characters"
            )

    workspace = ensure_workspace(project_id)
    candidate_path = workspace / Path(*pure_path.parts)

    # Check that no part of the path is a symlink
    current_check = workspace
    for part in pure_path.parts:
        current_check = current_check / part
        if current_check.exists() and current_check.is_symlink():
            raise HTTPException(
                status_code=400,
                detail="Symbolic links are not supported in project workspaces"
            )

    # Check that the resolved path does not escape the workspace
    target_path = candidate_path.resolve()
    if workspace not in target_path.parents:
        raise HTTPException(
            status_code=400,
            detail="Workspace path escapes the project workspace"
        )

    if create_parent:
        target_path.parent.mkdir(parents=True, exist_ok=True)

    return target_path


def check_valid_text_file(target_file: Path) -> None:
    """Ensure that the file is an allowed, editable text file."""
    if target_file.name.startswith(".") and target_file.name != ".gitignore":
        raise HTTPException(
            status_code=422,
            detail="Hidden workspace files are not supported"
        )
    
    file_extension = target_file.suffix.casefold()
    if file_extension not in TEXT_EXTENSIONS and target_file.name != ".gitignore":
        raise HTTPException(
            status_code=422,
            detail="Unsupported file type for the browser editor"
        )


def list_files(project_id: int) -> list[dict]:
    """List all files and folders in the project workspace."""
    workspace = ensure_workspace(project_id)
    file_list = []

    # Sort so folders come before files, and alphabetically
    all_items = sorted(
        workspace.rglob("*"),
        key=lambda item: (not item.is_dir(), item.as_posix().casefold())
    )

    for item in all_items:
        if item.is_symlink():
            continue

        parts = item.relative_to(workspace).parts
        if any(part in {"__pycache__", "node_modules", "venv", "test-results"} or (part.startswith(".") and part != ".gitignore") for part in parts):
            continue
        if item.is_file() and item.suffix.lower() not in TEXT_EXTENSIONS and item.name != ".gitignore":
            continue
        
        relative_path_str = item.relative_to(workspace).as_posix()
        item_type = "folder" if item.is_dir() else "file"
        file_list.append({
            "path": relative_path_str,
            "name": item.name,
            "type": item_type
        })

    return file_list


def read_file(project_id: int, relative_path: str) -> dict:
    """Read and return UTF-8 text content from a file in the project workspace."""
    target_file = safe_path(project_id, relative_path)
    check_valid_text_file(target_file)

    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(
            status_code=404,
            detail="Workspace file not found"
        )

    # Verify file does not exceed maximum editor file size
    if target_file.stat().st_size > settings.ORBIT_WORKSPACE_MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Workspace file exceeds the editor size limit"
        )

    try:
        content = target_file.read_text(encoding="utf-8")
    except UnicodeDecodeError as decode_error:
        raise HTTPException(
            status_code=422,
            detail="Only UTF-8 text files are supported"
        ) from decode_error

    relative_posix = target_file.relative_to(workspace_path(project_id)).as_posix()
    return {
        "path": relative_posix,
        "content": content,
        "size": len(content.encode("utf-8"))
    }


def write_file(project_id: int, relative_path: str, content: str, *, overwrite: bool) -> dict:
    """Write text content to a file in the project workspace."""
    if not isinstance(content, str):
        raise HTTPException(
            status_code=422,
            detail="File content must be text"
        )

    content_bytes = content.encode("utf-8")
    size_in_bytes = len(content_bytes)

    if size_in_bytes > settings.ORBIT_WORKSPACE_MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Workspace file exceeds the editor size limit"
        )

    target_file = safe_path(project_id, relative_path, create_parent=True)
    check_valid_text_file(target_file)

    if target_file.exists() and not overwrite:
        raise HTTPException(
            status_code=409,
            detail="Workspace file already exists"
        )

    if target_file.exists() and target_file.is_dir():
        raise HTTPException(
            status_code=409,
            detail="A folder already uses this path"
        )

    target_file.write_text(content, encoding="utf-8", newline="\n")
    relative_posix = target_file.relative_to(workspace_path(project_id)).as_posix()
    return {
        "path": relative_posix,
        "size": size_in_bytes
    }


def create_folder(project_id: int, relative_path: str) -> dict:
    """Create a new folder in the project workspace."""
    target_folder = safe_path(project_id, relative_path)

    if target_folder.name.startswith("."):
        raise HTTPException(
            status_code=422,
            detail="Hidden workspace folders are not supported"
        )

    if target_folder.exists():
        raise HTTPException(
            status_code=409,
            detail="Workspace path already exists"
        )

    target_folder.mkdir(parents=True)
    relative_posix = target_folder.relative_to(workspace_path(project_id)).as_posix()
    return {
        "path": relative_posix,
        "type": "folder"
    }


def delete_file(project_id: int, relative_path: str) -> None:
    """Delete a file in the project workspace."""
    target_file = safe_path(project_id, relative_path)
    check_valid_text_file(target_file)

    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(
            status_code=404,
            detail="Workspace file not found"
        )

    target_file.unlink()

