"""Module registry: auto-discovery and explicit registration.

Modules are identified by a short snake_case name (e.g. "workforce", "agents").
Auto-discovery happens when a module calls register_module() at import time.
The registry is process-local; it is populated during application startup as
routers are imported.  No hardcoded list of future modules is maintained here.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ModuleInfo:
    name: str
    display_name: str
    description: str = ""
    registered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)


class ModuleRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._modules: dict[str, ModuleInfo] = {}

    def register(self, name: str, *, display_name: str | None = None,
                 description: str = "", metadata: dict | None = None) -> ModuleInfo:
        with self._lock:
            if name not in self._modules:
                info = ModuleInfo(
                    name=name,
                    display_name=display_name or name.replace("_", " ").title(),
                    description=description,
                    metadata=metadata or {},
                )
                self._modules[name] = info
            return self._modules[name]

    def get(self, name: str) -> ModuleInfo | None:
        return self._modules.get(name)

    def all(self) -> list[ModuleInfo]:
        with self._lock:
            return list(self._modules.values())

    def names(self) -> list[str]:
        with self._lock:
            return list(self._modules.keys())


module_registry = ModuleRegistry()

# Register core ORBIT modules at import time so they appear in the dashboard
# even before any request has been processed.
_CORE_MODULES = [
    ("projects", "Projects", "Project lifecycle management"),
    ("requirements", "Requirements", "Requirement engineering and traceability"),
    ("analyses", "Analyses", "AI-driven project analysis"),
    ("architecture", "Architecture", "Architecture generation and review"),
    ("planning", "Planning", "Implementation planning"),
    ("allocation", "Allocation", "Resource allocation decisions"),
    ("workforce", "Workforce", "Human workforce scheduling"),
    ("agents", "Agents", "Autonomous agent executions"),
    ("jobs", "Background Jobs", "Durable background job execution"),
    ("mcp", "MCP", "Model Context Protocol integrations"),
    ("chat", "Project Chat", "AI-assisted project chat"),
    ("evaluations", "Evaluations", "LLM evaluation runs"),
    ("governance", "Governance", "Authorization and governance"),
    ("intake", "Intake", "Project intake processing"),
    ("observability", "Observability", "Telemetry and log management"),
]

for _name, _display, _desc in _CORE_MODULES:
    module_registry.register(_name, display_name=_display, description=_desc)
