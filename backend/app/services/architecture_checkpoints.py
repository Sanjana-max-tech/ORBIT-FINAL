"""Validated generation outputs kept separately from reviewable architecture versions."""
import hashlib
import json
from copy import deepcopy


SECTION_NAMES = ("core", "application", "data", "api", "security", "deployment", "operations")


class ArchitectureCheckpoints:
    def __init__(self, saved, provider_key, persist):
        saved = saved or {}
        self.provider_key = provider_key
        self.records = dict(saved.get("checkpoints", {}))
        self.sections = {}
        self.persist = persist

    def fingerprint(self, payload):
        encoded = json.dumps([self.provider_key, payload], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode()).hexdigest()

    def reusable(self, slot, key):
        item = self.records.get(slot) or {}
        return item.get("value") if item.get("fingerprint") == key else None

    def update(self, name, report, *, slot=None, key=None, value=None):
        if slot and value is not None:
            self.records[slot] = {"fingerprint": key, "value": value}
        elif slot:
            self.records.pop(slot, None)
        self.sections[name] = deepcopy(report)
        self.persist({"checkpoints": self.records, "sections": self.sections}, name)
