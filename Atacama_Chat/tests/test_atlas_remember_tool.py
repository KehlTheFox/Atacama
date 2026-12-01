import unittest
from unittest.mock import AsyncMock, patch

from core.tools import registry


class AtlasRememberToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_execute_tool_injects_chat_id_and_returns_success(self):
        compiler_result = {
            "json_committed": True,
            "index": {"updated": True, "indexed": 4},
            "index_error": None,
            "extracted_count": 2,
            "created_count": 2,
            "skipped_exact_duplicates": 0,
            "memories": [
                {"id": "mem_1", "type": "semantic", "summary": "Рыжий кот пользователя"},
                {"id": "mem_2", "type": "semantic", "summary": "Кот любит спать на ноутбуке"},
            ],
        }

        with patch(
            "core.tools.registry.compile_atlas_remember",
            new=AsyncMock(return_value=compiler_result),
        ) as compiler:
            result = await registry.execute_tool(
                "atlas_remember",
                {"text": "У пользователя есть рыжий кот, который любит спать на ноутбуке."},
                context={"chat_id": -100123},
            )

        compiler.assert_awaited_once_with(
            chat_id=-100123,
            content="У пользователя есть рыжий кот, который любит спать на ноутбуке.",
        )
        self.assertEqual(result["status"], "success")
        self.assertTrue(result["json_committed"])
        self.assertTrue(result["index_updated"])
        self.assertEqual(result["created_count"], 2)

    async def test_partial_success_when_indexing_fails(self):
        compiler_result = {
            "json_committed": True,
            "index": {"updated": False},
            "index_error": "LM Studio недоступна",
            "extracted_count": 1,
            "created_count": 1,
            "skipped_exact_duplicates": 0,
            "memories": [],
        }

        with patch(
            "core.tools.registry.compile_atlas_remember",
            new=AsyncMock(return_value=compiler_result),
        ):
            result = await registry.atlas_remember("Факт для памяти", -100123)

        self.assertEqual(result["status"], "partial_success")
        self.assertTrue(result["json_committed"])
        self.assertFalse(result["index_updated"])
        self.assertEqual(result["index_error"], "LM Studio недоступна")

    async def test_compiler_exception_returns_error_result(self):
        with patch(
            "core.tools.registry.compile_atlas_remember",
            new=AsyncMock(side_effect=RuntimeError("Compiler failed")),
        ):
            result = await registry.atlas_remember("Факт для памяти", -100123)

        self.assertEqual(result["status"], "error")
        self.assertFalse(result["json_committed"])
        self.assertIn("Compiler failed", result["error"])

    async def test_empty_text_is_rejected_without_calling_compiler(self):
        with patch(
            "core.tools.registry.compile_atlas_remember",
            new=AsyncMock(),
        ) as compiler:
            result = await registry.atlas_remember("   ", -100123)

        compiler.assert_not_awaited()
        self.assertEqual(result["status"], "error")

    def test_tool_is_visible_only_in_atlas_enabled_chats(self):
        with patch.dict(registry.TOOLS_ENABLED, {"atlas_remember": True}):
            with patch("core.tools.registry.atlas_is_enabled_for_chat", return_value=True):
                allowed_names = {
                    item["function"]["name"]
                    for item in registry.get_tool_definitions(chat_id=-100123)
                }
            with patch("core.tools.registry.atlas_is_enabled_for_chat", return_value=False):
                denied_names = {
                    item["function"]["name"]
                    for item in registry.get_tool_definitions(chat_id=-100456)
                }

        self.assertIn("atlas_remember", allowed_names)
        self.assertNotIn("atlas_remember", denied_names)


if __name__ == "__main__":
    unittest.main()
