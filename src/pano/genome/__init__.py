"""Pano genome — evolvable agent code (agent loop, tools, prompts, compression)."""

# Evolution configuration constants — centralized for external override
SAME_FILE_READ_LIMIT: int = 3
"""Maximum number of read_file calls on the same file before blocking."""
READ_RATIO_WARN: float = 0.70
"""Threshold ratio of read_file calls vs total tool calls before warning."""

