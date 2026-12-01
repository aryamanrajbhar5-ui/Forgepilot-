import unittest

import skills_manager


class SkillCatalogTests(unittest.TestCase):
    def test_catalog_exposes_playbooks_and_all_local_guides_without_bodies(self):
        catalog = skills_manager.list_skills(include_content=False)
        playbooks = [s for s in catalog if s.get("source") != "local_library"]
        guides = [s for s in catalog if s.get("source") == "local_library"]

        self.assertEqual(len(playbooks), 13)
        self.assertEqual(len(guides), 70)
        self.assertNotIn("roblox-game", {guide["id"] for guide in guides})
        self.assertTrue(all(not s.get("content") for s in catalog))
        self.assertTrue(all(s["category"] == "Local Guides" for s in guides))

    def test_local_guide_content_is_loaded_on_demand_and_read_only(self):
        guide = next(s for s in skills_manager.list_skills(False) if s.get("source") == "local_library")
        full = skills_manager.get_skill(guide["id"])

        self.assertTrue(full["content"])
        self.assertEqual(full["source"], "local_library")
        self.assertFalse(skills_manager.toggle_skill(guide["id"], enabled=False)[0])
        self.assertFalse(skills_manager.delete_skill(guide["id"])[0])
        self.assertFalse(skills_manager.save_skill({
            "id": guide["id"], "name": guide["name"], "content": "attempted overwrite"
        })[0])

    def test_status_summary_keeps_local_guides_out_of_prompt_payload(self):
        summary = skills_manager.list_summary()
        self.assertEqual(len(summary), 13)
        self.assertTrue(all(s.get("source") != "local_library" for s in summary))


if __name__ == "__main__":
    unittest.main()
