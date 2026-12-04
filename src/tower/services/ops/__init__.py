"""Ops executor: runs remote commands (``ops:execute``) after verifying their security-key
signatures itself. Enable it on ONE dedicated replica only (``TOWER_SERVICES=ops``,
``TOWER_QUEUES=ops``), the only one holding ``TOWER_OPS_SIGNING_KEY`` and the privileged
database URL. See docs/ops.md."""

from __future__ import annotations

from tower.core.services.base import JobSpec, Service
from tower.services.ops.executor import execute

service = Service(
    name="ops",
    description="Remote execution of signed commands (dedicated replica)",
    jobs=(JobSpec(kind="ops.execute", handler=execute, queue="ops", timeout=240),),
)
