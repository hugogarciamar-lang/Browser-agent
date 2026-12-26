from dataclasses import dataclass

@dataclass(frozen = True)
class ElementRef:
    backend_node_id: int
    role: str
    name: str

@dataclass(frozen = True)
class Observation:
    step: int
    url: str
    title: str
    loader_id: str
    ax_text: str
    elements: dict[int, ElementRef]
    screenshot_png: bytes
    taken_at: float
