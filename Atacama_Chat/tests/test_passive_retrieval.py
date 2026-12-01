from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from core.atlas.passive import build_stm_blocks, retrieve_passive


def memory(memory_id: str, content: str, summary: str = "") -> dict:
    return {
        "id": memory_id,
        "type": "semantic",
        "status": "active",
        "content": content,
        "summary": summary,
        "tags": [],
        "entities": [],
    }


def hit(item: dict, score: float) -> dict:
    return {"memory": item, "score": score}


class PassiveBlockTests(unittest.TestCase):
    def test_groups_whole_messages_and_preserves_speakers(self):
        stm = [
            {"role": "user", "user": "Лиса", "text": "Первое сообщение"},
            {"role": "assistant", "user": "", "text": "Ответ Атакамы"},
            {"role": "user", "user": "Лиса", "text": "Третье сообщение"},
        ]
        blocks = build_stm_blocks(stm, max_chars=60)
        self.assertGreaterEqual(len(blocks), 2)
        joined = "\n".join(block["text"] for block in blocks)
        self.assertIn("Лиса:", joined)
        self.assertIn("Атакама:", joined)

    def test_splits_single_oversized_message(self):
        blocks = build_stm_blocks([{"role": "user", "user": "Лиса", "text": "x" * 100}], max_chars=30)
        self.assertGreater(len(blocks), 1)
        self.assertTrue(all(len(block["text"]) <= 30 for block in blocks))


class PassiveRetrievalTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_b_deduplicate_and_keep_max_score(self):
        shared = memory("mem_shared", "Общее воспоминание", "Общее")
        only_a = memory("mem_a", "Найдено по текущему сообщению")
        only_b = memory("mem_b", "Найдено по STM")
        fake_search = AsyncMock(return_value=[
            [hit(shared, 0.82), hit(only_a, 0.70)],
            [hit(shared, 0.91)],
            [hit(only_b, 0.68)],
        ])
        stm = [
            {"role": "user", "user": "Лиса", "text": "Контекст первый"},
            {"role": "assistant", "text": "Контекст второй"},
        ]
        with patch("core.atlas.passive.search_many_index", fake_search):
            result = await retrieve_passive(
                123, "текущий вопрос", stm,
                stm_block_chars=30,
                message_min_score=0.4,
                stm_min_score=0.4,
                token_budget=1000,
            )
        self.assertEqual(fake_search.await_count, 1)
        self.assertEqual(len(fake_search.await_args.args[1]), 3)
        by_id = {item["memory"]["id"]: item for item in result["merged_hits"]}
        self.assertEqual(len(by_id), 3)
        self.assertAlmostEqual(by_id["mem_shared"]["score"], 0.91)
        self.assertEqual({source["kind"] for source in by_id["mem_shared"]["sources"]}, {"A", "B"})

    async def test_stm_search_can_be_disabled(self):
        item = memory("mem_a", "Найдено по текущему сообщению")
        fake_search = AsyncMock(return_value=[[hit(item, 0.8)]])
        with patch("core.atlas.passive.search_many_index", fake_search):
            result = await retrieve_passive(
                123, "вопрос", [{"role": "user", "text": "история"}],
                message_top_k=2, stm_top_k=0, message_min_score=0.4,
            )
        self.assertEqual(len(fake_search.await_args.args[1]), 1)
        self.assertEqual(result["stats"]["stm_queries"], 0)
        self.assertEqual(len(result["selected_memories"]), 1)


if __name__ == "__main__":
    unittest.main()
