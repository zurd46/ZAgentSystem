"""Code-Workspace: extrahiert Datei-Blöcke aus Agenten-Ausgaben und schreibt sie.

Agenten geben Code im Format aus::

    ===FILE: relativer/pfad/datei.py===
    ```python
    <vollständiger Dateiinhalt>
    ```

Diese Datei-Blöcke werden geparst und – pfadsicher – unter
``<generated_code_dir>/<workflow_id>/`` auf die Platte geschrieben.
"""

from __future__ import annotations

import re
from pathlib import Path

from loguru import logger

from app.config import settings

# Anweisung, die Code-Agenten in ihren System-Prompt aufnehmen, damit ihre
# Ausgabe maschinell in echte Dateien geschrieben werden kann.
CODE_FILE_INSTRUCTIONS = """

## PFLICHT: Code als echte Dateien ausgeben
Erzeuge VOLLSTÄNDIGEN, lauffähigen Code – keine Platzhalter, kein „...", keine
Auslassungen. Gib JEDE Datei GENAU in diesem Format aus (Marker + Code-Fence):

===FILE: relativer/pfad/zur/datei.ext===
```sprache
<kompletter Dateiinhalt>
```

Regeln:
- Ein Marker pro Datei, relativer Pfad (z. B. `backend/app/main.py`, `Dockerfile`).
- Realistische, konsistente Projektstruktur; nutze die Architektur/den Kontext der anderen Agenten.
- Jede Datei muss für sich vollständig und syntaktisch korrekt sein.
- Kurze Erläuterungen sind erlaubt, aber der Code MUSS in den ===FILE:===-Blöcken stehen.
"""

# ===FILE: pfad===  gefolgt von einem Code-Fence ```...```
_FILE_RE = re.compile(
    r"===\s*FILE:\s*(?P<path>[^\n=]+?)\s*===[ \t]*\r?\n"
    r"```[^\n]*\r?\n"
    r"(?P<code>.*?)"
    r"\r?\n```",
    re.DOTALL,
)


def _safe_rel_path(raw: str) -> str | None:
    """Normalisiert einen relativen Pfad und blockt Ausbrüche (.., absolut)."""
    p = raw.strip().strip('"').strip("'").replace("\\", "/")
    # führende Slashes / Laufwerksbuchstaben entfernen -> immer relativ
    p = re.sub(r"^[a-zA-Z]:/", "", p).lstrip("/")
    parts = [seg for seg in p.split("/") if seg not in ("", ".", "..")]
    if not parts:
        return None
    # Dateiname muss eine Endung ODER ein sinnvoller Name sein (z. B. Dockerfile)
    return "/".join(parts)


def extract_files(text: str) -> list[tuple[str, str]]:
    """Extrahiert (relativer_pfad, inhalt)-Paare aus einem Agenten-Text."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for m in _FILE_RE.finditer(text or ""):
        rel = _safe_rel_path(m.group("path"))
        if not rel or rel in seen:
            continue
        seen.add(rel)
        out.append((rel, m.group("code")))
    return out


class CodeWorkspace:
    """Schreibt erzeugten Code je Workflow in ein eigenes Verzeichnis."""

    def __init__(self, base_dir: str | None = None) -> None:
        self.base = Path(base_dir or getattr(settings, "generated_code_dir", "generated")).resolve()

    def workflow_dir(self, workflow_id: str) -> Path:
        # workflow_id ist ein sicherer uuid-Slug; trotzdem defensiv säubern.
        safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", workflow_id)
        return self.base / safe

    def write_files(self, workflow_id: str, files: list[tuple[str, str]]) -> list[str]:
        """Schreibt Dateien pfadsicher; gibt die geschriebenen relativen Pfade zurück.

        Härtung (gegen fehlerhafte/bösartige LLM-Ausgaben, z. B. via Prompt-
        Injection): Pfad-Confinement, Endungs-Blocklist (keine Binaries/Exe),
        max. Dateigröße und max. Dateizahl je Workflow.
        """
        root = self.workflow_dir(workflow_id)
        written: list[str] = []
        max_files = int(getattr(settings, "max_generated_files", 500))
        max_bytes = int(getattr(settings, "max_generated_file_bytes", 1_000_000))
        blocked = tuple(e.lower() for e in (getattr(settings, "blocked_file_extensions", []) or []))
        existing = len(self.list_files(workflow_id))

        for rel, content in files:
            if existing + len(written) >= max_files:
                logger.warning(
                    f"[workspace] Max. Dateizahl ({max_files}) erreicht – Rest verworfen"
                )
                break
            target = (root / rel).resolve()
            # Sicherheits-Check: Ziel muss innerhalb des Workflow-Verzeichnisses liegen.
            try:
                target.relative_to(root)
            except ValueError:
                logger.warning(f"[workspace] Pfad außerhalb des Workspace verworfen: {rel}")
                continue
            if blocked and target.suffix.lower() in blocked:
                logger.warning(f"[workspace] Blockierte Datei-Endung verworfen: {rel}")
                continue
            data = content.encode("utf-8")
            if len(data) > max_bytes:
                logger.warning(
                    f"[workspace] Datei zu groß ({len(data)} > {max_bytes} B) verworfen: {rel}"
                )
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written.append(rel)
        if written:
            logger.info(f"  ✓ {len(written)} Datei(en) geschrieben nach {root}")
        return written

    def extract_and_write(self, workflow_id: str, text: str) -> list[str]:
        """Bequemlichkeit: Datei-Blöcke aus Text extrahieren und schreiben."""
        files = extract_files(text)
        if not files:
            return []
        return self.write_files(workflow_id, files)

    def list_files(self, workflow_id: str) -> list[dict]:
        """Alle erzeugten Dateien eines Workflows (relativer Pfad + Größe)."""
        root = self.workflow_dir(workflow_id)
        if not root.exists():
            return []
        out: list[dict] = []
        for p in sorted(root.rglob("*")):
            if p.is_file():
                out.append({"path": p.relative_to(root).as_posix(), "size": p.stat().st_size})
        return out

    def read_file(self, workflow_id: str, rel: str) -> str | None:
        """Inhalt einer erzeugten Datei lesen (pfadsicher)."""
        root = self.workflow_dir(workflow_id)
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return None
        if not target.is_file():
            return None
        return target.read_text(encoding="utf-8", errors="replace")


_workspace: CodeWorkspace | None = None


def get_workspace() -> CodeWorkspace:
    global _workspace
    if _workspace is None:
        _workspace = CodeWorkspace()
    return _workspace
