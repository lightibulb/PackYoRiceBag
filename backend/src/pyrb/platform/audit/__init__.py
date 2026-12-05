"""Centralized audit capability (P1.4).

Platform-owned, not a business module. Records significant security, administrative,
and (later) business activity. Operational logs in platform/log.py remain separate:
they are diagnostics, not a durable business audit trail (P0.2 D10).
"""
