import json
import tempfile
import unittest
from pathlib import Path

from core import atlas


class AtlasFoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = atlas.ATLAS_DATA_PATH
        self.old_enabled = atlas.ATLAS_ENABLED
        self.old_ids = atlas.ATLAS_CHAT_IDS
        atlas.ATLAS_DATA_PATH = self.temp.name
        atlas.ATLAS_ENABLED = True
        atlas.ATLAS_CHAT_IDS = [-1001, -1002]

    def tearDown(self):
        atlas.ATLAS_DATA_PATH = self.old_path
        atlas.ATLAS_ENABLED = self.old_enabled
        atlas.ATLAS_CHAT_IDS = self.old_ids
        self.temp.cleanup()

    def test_create_read_update_delete(self):
        item = atlas.create_memory(
            -1001, "Автомобиль пользователя — Nissan Laurel HC34.",
            memory_type="semantic", summary="Nissan Laurel HC34",
            tags=["автомобиль"], entities=["Nissan Laurel HC34"],
        )
        self.assertTrue(item["id"].startswith("mem_"))
        self.assertEqual(atlas.get_memory(-1001, item["id"])["content"], item["content"])
        updated = atlas.update_memory(-1001, item["id"], summary="Laurel HC34")
        self.assertEqual(updated["summary"], "Laurel HC34")
        self.assertEqual(len(atlas.list_memories(-1001)), 1)
        self.assertTrue(atlas.delete_memory(-1001, item["id"]))
        self.assertEqual(atlas.list_memories(-1001), [])

    def test_chat_isolation(self):
        item = atlas.create_memory(-1001, "Только для первого чата")
        self.assertEqual(atlas.list_memories(-1002), [])
        with self.assertRaises(atlas.MemoryNotFoundError):
            atlas.get_memory(-1002, item["id"])

    def test_allowlist_and_global_switch(self):
        with self.assertRaises(atlas.AtlasAccessError):
            atlas.list_memories(-999)
        atlas.ATLAS_ENABLED = False
        with self.assertRaises(atlas.AtlasDisabledError):
            atlas.list_memories(-1001)

    def test_corrupt_json_is_not_overwritten(self):
        path = Path(self.temp.name) / "chat_-1001.json"
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(atlas.AtlasDataError):
            atlas.create_memory(-1001, "Не перезаписывать повреждённый файл")
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")

    def test_store_schema_and_atomic_file_presence(self):
        atlas.create_memory(-1001, "Проверка структуры")
        path = Path(self.temp.name) / "chat_-1001.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 2)
        self.assertEqual(data["chat_id"], -1001)
        self.assertEqual(len(data["memories"]), 1)
        self.assertFalse(list(Path(self.temp.name).glob("*.tmp")))


    def test_batch_is_atomic_and_exact_duplicates_are_skipped(self):
        rows = [
            {"content": "Один факт", "type": "semantic", "summary": "Факт", "tags": [], "entities": [], "confidence": 0.9},
            {"content": "Один факт", "type": "semantic", "summary": "Факт", "tags": [], "entities": [], "confidence": 0.9},
            {"content": "Другой факт", "type": "unknown", "summary": "", "tags": [], "entities": [], "confidence": 0.5, "status": "candidate"},
        ]
        result = atlas.create_memories(-1001, rows, source_kind="import", source_reference="notes.txt")
        self.assertEqual(result["created_count"], 2)
        self.assertEqual(result["skipped_exact_duplicates"], 1)
        self.assertEqual(len(atlas.list_memories(-1001)), 2)
        self.assertEqual(len(atlas.list_memories(-1001, status="candidate")), 1)
        again = atlas.create_memories(-1001, rows, source_kind="import", source_reference="notes.txt")
        self.assertEqual(again["created_count"], 0)
        self.assertEqual(again["skipped_exact_duplicates"], 3)

    def test_schema_v1_is_upgraded_in_memory(self):
        path = Path(self.temp.name) / "chat_-1001.json"
        path.write_text(json.dumps({"schema_version": 1, "chat_id": -1001, "memories": []}), encoding="utf-8")
        self.assertEqual(atlas.list_memories(-1001), [])
        atlas.create_memory(-1001, "После миграции")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 2)


if __name__ == "__main__":
    unittest.main()
