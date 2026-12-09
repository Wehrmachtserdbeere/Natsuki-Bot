"""Single source of truth for the running build version (core_suggestions.md).

Every place that needs to report "which build is this?" imports ``__version__``
from here instead of hard-coding a string, so bumping versions means editing
exactly one line.
"""

# Bump this when releasing a new build (ROADMAP Phase 8 tags v3.0.0).
__version__ = "3.0.0-dev"