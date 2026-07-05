"""Workspace: schreibt von Agenten erzeugten Code als echte Dateien auf Platte."""

from .writer import CodeWorkspace, extract_files, get_workspace

__all__ = ["CodeWorkspace", "extract_files", "get_workspace"]
