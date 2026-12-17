"""Use the same workspace builders as the installed verification command."""
from workbench.verification_fixture import (
    build_application,
    build_workspace,
    write_json,
)

__all__ = ["build_application", "build_workspace", "write_json"]
