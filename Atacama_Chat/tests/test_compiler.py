import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core.atlas import ATLAS
from core.atlas import compiler
from core.atlas.importer import split_document
from core.atlas import importer
from core.atlas import embeddings


class AtlasCompilerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = ATLAS.ATLAS_DATA_PATH
        self.old_enabled = ATLAS.ATLAS_ENABLED
        self.old_ids = ATLAS.ATLAS_CHAT_IDS
        ATLAS.ATLAS_DATA_PATH = self.temp.name
        ATLAS.ATLAS_ENABLED = True
        ATLAS.ATLAS_CHAT_IDS = [-1001]

    async def asyncTearDown(self):
        ATLAS.ATLAS_DATA_PATH = self.old_path
        ATLAS.ATLAS_ENABLED = self.old_enabled
        ATLAS.ATLAS_CHAT_IDS = self.old_ids
        self.temp.cleanup()

    async def test_successful_compile_commits_batch_and_reports_index(self):
        response = {"memories": [{"type": "semantic", "content": "Пользователь любит ремонтировать вещи.",
                    "summary": "Предпочитает ремонтировать вещи", "tags": ["предпочтения"],
                    "entities": [], "confidence": 0.95}], "scratchpad": "Ремонт вместо замены."}
        with patch.object(compiler, "complete_json", new=AsyncMock(return_value=json.dumps(response))), \
             patch.object(compiler, "sync_memories", new=AsyncMock(return_value={"updated": True, "indexed": 1})):
            result = await compiler.compile_text(-1001, "Небольшой исходный текст")
        self.assertTrue(result["json_committed"])
        self.assertEqual(result["created_count"], 1)
        saved = ATLAS.list_memories(-1001)
        self.assertEqual(saved[0]["source"]["kind"], "manual")
        self.assertEqual(saved[0]["status"], "active")

    async def test_llm_failure_does_not_write_anything(self):
        with patch.object(compiler, "complete_json", new=AsyncMock(side_effect=RuntimeError("offline"))), \
             patch.object(compiler, "ATLAS_COMPILER_MAX_RETRIES", 1):
            with self.assertRaises(compiler.AtlasCompilerError):
                await compiler.compile_text(-1001, "Текст")
        self.assertEqual(ATLAS.list_memories(-1001), [])

    async def test_embedding_failure_does_not_rollback_json(self):
        response = {"memories": [{"type": "unknown", "content": "Неопределённый факт.",
                    "summary": "Факт", "tags": [], "entities": [], "confidence": 0.4}], "scratchpad": ""}
        with patch.object(compiler, "complete_json", new=AsyncMock(return_value=json.dumps(response))), \
             patch.object(compiler, "sync_memories", new=AsyncMock(side_effect=RuntimeError("embedding offline"))):
            result = await compiler.compile_text(-1001, "Текст")
        self.assertTrue(result["json_committed"])
        self.assertIn("embedding offline", result["index_error"])
        self.assertEqual(len(ATLAS.list_memories(-1001)), 1)

    async def test_multichunk_passes_carry_scratchpad_and_accumulated_objects(self):
        first = {"memories": [{"type": "episodic", "content": "Событие произошло в 2024 году.",
                 "summary": "Событие 2024 года", "tags": [], "entities": [], "confidence": 0.9}],
                 "scratchpad": "Событие X; ждём уточнение даты."}
        second = {"memories": [{"type": "episodic", "content": "Событие X произошло в 2024 году в июне.",
                  "summary": "Событие X в июне 2024", "tags": ["событие"], "entities": ["X"], "confidence": 0.95}],
                  "scratchpad": "Событие X: июнь 2024."}
        prompts = []
        async def fake_llm(system, prompt):
            prompts.append(prompt)
            return json.dumps(first if len(prompts) == 1 else second, ensure_ascii=False)
        long_text = ("Абзац с данными.\n\n" * 30)
        with patch.object(compiler, "complete_json", new=AsyncMock(side_effect=fake_llm)), \
             patch.object(importer, "ATLAS_SINGLE_REQUEST_CHARS", 100), \
             patch.object(importer, "ATLAS_DOCUMENT_PART_CHARS", 100), \
             patch.object(compiler, "sync_memories", new=AsyncMock(return_value={"updated": True})):
            result = await compiler.compile_text(-1001, long_text)
        self.assertGreater(result["parts_processed"], 1)
        self.assertIn("Событие X; ждём уточнение даты.", prompts[1])
        self.assertIn("Событие произошло в 2024 году.", prompts[1])
        self.assertEqual(result["created_count"], 1)
        self.assertEqual(ATLAS.list_memories(-1001)[0]["content"], "Событие X произошло в 2024 году в июне.")

    async def test_failure_on_later_part_rolls_back_whole_import(self):
        good = {"memories": [{"type": "semantic", "content": "Первый факт", "summary": "Факт",
                 "tags": [], "entities": [], "confidence": 0.9}], "scratchpad": "Первый факт."}
        calls = 0
        async def fake_llm(system, prompt):
            nonlocal calls
            calls += 1
            if calls == 1: return json.dumps(good)
            raise RuntimeError("second part failed")
        with patch.object(compiler, "complete_json", new=AsyncMock(side_effect=fake_llm)), \
             patch.object(importer, "ATLAS_SINGLE_REQUEST_CHARS", 50), \
             patch.object(importer, "ATLAS_DOCUMENT_PART_CHARS", 50), \
             patch.object(compiler, "ATLAS_COMPILER_MAX_RETRIES", 0):
            with self.assertRaises(compiler.AtlasCompilerError):
                await compiler.compile_text(-1001, "0123456789 " * 100)
        self.assertEqual(ATLAS.list_memories(-1001), [])

    async def test_invalid_llm_schema_fails_without_commit(self):
        bad = {"memories": [{"type": "nonsense", "content": "x", "summary": "x", "tags": [], "entities": [], "confidence": 1}], "scratchpad": ""}
        with patch.object(compiler, "complete_json", new=AsyncMock(return_value=json.dumps(bad))), \
             patch.object(compiler, "ATLAS_COMPILER_MAX_RETRIES", 0):
            with self.assertRaises(compiler.AtlasCompilerError):
                await compiler.compile_text(-1001, "Текст")
        self.assertEqual(ATLAS.list_memories(-1001), [])


class EmbeddingIndexTests(unittest.IsolatedAsyncioTestCase):
    async def test_index_is_model_stamped_and_searchable(self):
        with tempfile.TemporaryDirectory() as temp:
            old_path = ATLAS.ATLAS_DATA_PATH
            old_enabled = ATLAS.ATLAS_ENABLED
            old_ids = ATLAS.ATLAS_CHAT_IDS
            old_index_path = embeddings.ATLAS_EMBEDDING_INDEX_PATH
            try:
                ATLAS.ATLAS_DATA_PATH = temp
                ATLAS.ATLAS_ENABLED = True
                ATLAS.ATLAS_CHAT_IDS = [-2001]
                embeddings.ATLAS_EMBEDDING_INDEX_PATH = str(Path(temp) / "index")
                ATLAS.create_memory(-2001, "Nissan Laurel HC34 — автомобиль пользователя.", summary="Автомобиль Nissan Laurel HC34")
                with patch.object(embeddings, "embed_texts", new=AsyncMock(return_value=[[1.0, 0.0, 0.0]])):
                    result = await embeddings.sync_memories(-2001)
                self.assertTrue(result["updated"])
                index_path = Path(temp) / "index" / "chat_-2001.json"
                index = json.loads(index_path.read_text(encoding="utf-8"))
                self.assertEqual(index["model"], embeddings.ATLAS_EMBEDDING_MODEL)
                self.assertEqual(index["dimension"], 3)
                with patch.object(embeddings, "embed_texts", new=AsyncMock(return_value=[[1.0, 0.0, 0.0]])):
                    found = await embeddings.search_index(-2001, "машина")
                self.assertEqual(len(found), 1)
                self.assertGreater(found[0]["score"], 0.99)
            finally:
                ATLAS.ATLAS_DATA_PATH = old_path
                ATLAS.ATLAS_ENABLED = old_enabled
                ATLAS.ATLAS_CHAT_IDS = old_ids
                embeddings.ATLAS_EMBEDDING_INDEX_PATH = old_index_path


class ImporterTests(unittest.TestCase):
    def test_short_text_is_single_part(self):
        self.assertEqual(split_document("abc", single_limit=10, part_size=4), ["abc"])

    def test_long_text_splits_near_paragraphs(self):
        text = ("A" * 900 + "\n\n") * 5
        parts = split_document(text, single_limit=100, part_size=1000)
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), text.strip())


if __name__ == "__main__":
    unittest.main()
