"""Default model choices. Each is justified by an ADR in docs/adr/."""

from typing import Final

DEFAULT_EMBEDDING_MODEL: Final = "minishlab/potion-base-32M"
"""English sentence embeddings (ADR 0003)."""

MULTILINGUAL_EMBEDDING_MODEL: Final = "minishlab/potion-multilingual-128M"
"""Used when the presentation language is not English (ADR 0003)."""
