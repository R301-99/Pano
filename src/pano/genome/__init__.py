"""Pano genome — evolvable agent code (agent loop, tools, prompts, compression)."""

from collections.abc import Sequence

# Evolution configuration constants — centralized for external override
# Limits read_file tool calls on the same file within a single session to prevent infinite loops or inefficient re-reading.
SAME_FILE_READ_LIMIT: int = 5
"""Maximum number of read_file calls on the same file before blocking."""
READ_RATIO_WARN: float = 0.70
"""Threshold ratio of read_file calls vs total tool calls before warning."""
DEFAULT_TOOL_BUDGET: int = 40
"""Default tool call budget per session if not specified in config."""
READ_WITHOUT_EDIT_THRESHOLD: int = 8
"""Number of consecutive read_file calls without edit before warning."""
TOOL_BUDGET_MILESTONES: Sequence[float] = (0.50, 0.75, 0.90)
"""Budget percentage milestones for warnings during execution."""

