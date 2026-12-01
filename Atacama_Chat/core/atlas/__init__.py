"""Public Atlas package API; preserves `from core import atlas` usage."""
from . import ATLAS as _impl

# Mirrored runtime settings keep older tests/tools that monkeypatch
# `atlas.ATLAS_ENABLED` (rather than `atlas.ATLAS.ATLAS_ENABLED`) compatible.
ATLAS_ENABLED = _impl.ATLAS_ENABLED
ATLAS_CHAT_IDS = _impl.ATLAS_CHAT_IDS
ATLAS_DATA_PATH = _impl.ATLAS_DATA_PATH
MEMORY_TYPES = _impl.MEMORY_TYPES
MEMORY_STATUSES = _impl.MEMORY_STATUSES


def _sync_settings():
    _impl.ATLAS_ENABLED = ATLAS_ENABLED
    _impl.ATLAS_CHAT_IDS = ATLAS_CHAT_IDS
    _impl.ATLAS_DATA_PATH = ATLAS_DATA_PATH


def is_enabled_for_chat(*args, **kwargs):
    _sync_settings(); return _impl.is_enabled_for_chat(*args, **kwargs)

def create_memory(*args, **kwargs):
    _sync_settings(); return _impl.create_memory(*args, **kwargs)

def create_memories(*args, **kwargs):
    _sync_settings(); return _impl.create_memories(*args, **kwargs)

def list_memories(*args, **kwargs):
    _sync_settings(); return _impl.list_memories(*args, **kwargs)

def get_memory(*args, **kwargs):
    _sync_settings(); return _impl.get_memory(*args, **kwargs)

def update_memory(*args, **kwargs):
    _sync_settings(); return _impl.update_memory(*args, **kwargs)

def delete_memory(*args, **kwargs):
    _sync_settings(); return _impl.delete_memory(*args, **kwargs)

def get_store_path(*args, **kwargs):
    _sync_settings(); return _impl.get_store_path(*args, **kwargs)

AtlasError = _impl.AtlasError
AtlasDisabledError = _impl.AtlasDisabledError
AtlasAccessError = _impl.AtlasAccessError
AtlasDataError = _impl.AtlasDataError
MemoryNotFoundError = _impl.MemoryNotFoundError

__all__ = ["AtlasError", "AtlasDisabledError", "AtlasAccessError", "AtlasDataError", "MemoryNotFoundError",
           "is_enabled_for_chat", "create_memory", "create_memories", "list_memories", "get_memory",
           "update_memory", "delete_memory", "get_store_path", "MEMORY_TYPES", "MEMORY_STATUSES"]
