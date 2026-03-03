"""
PipelineContext — shared enrichment state for the processing pipeline.

Each pre-processing stage (language detection, edge-case analysis,
engagement depth) writes to this context. The LLM call reads from it
via get_prompt_sections(), which returns all dynamic prompt sections
ordered by priority.

Priority conventions:
  10 — edge-case context (most urgent, e.g. bot detection)
  20 — language instruction (affects tone/script)
  30 — engagement tactics (conversation-stage guidance)
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class PipelineContext:
    """Carries enrichment data through the processing pipeline."""

    # Language (opt/multilingual)
    detected_language: str = "English"
    language_confidence: float = 0.0
    language_instruction: Optional[str] = None
    transliterated_message: Optional[str] = None

    # Edge cases (opt/edge-cases)
    edge_case_context: Optional[str] = None

    # Engagement (opt/engagement-depth)
    conversation_stage: Optional[str] = None
    engagement_context: Optional[str] = None

    # Message metadata
    new_message_timestamp: int = 0

    # Priority-ordered prompt sections assembled by pipeline stages
    _prompt_sections: List[Tuple[int, str, str]] = field(default_factory=list)

    def add_prompt_section(self, priority: int, label: str, content: str) -> None:
        """Add a dynamic prompt section with a priority for ordering."""
        self._prompt_sections.append((priority, label, content))

    def get_prompt_sections(self) -> str:
        """Return all prompt sections concatenated in priority order."""
        if not self._prompt_sections:
            return ""
        sorted_sections = sorted(self._prompt_sections, key=lambda x: x[0])
        return "\n".join(content for _, _, content in sorted_sections)
