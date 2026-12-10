from __future__ import annotations

import runpy
import unittest


MODULE = runpy.run_path("scripts/generate_projections.py")


class TestReceptionCardPublicationYear(unittest.TestCase):
    def test_year_only_publication_metadata_is_rendered_without_inventing_a_date(self):
        entry = {
            "id": "dblp-arxiv-commit-boundary-bibliographic-record",
            "title": "arXiv:2610.37407 — DBLP bibliographic record",
            "url": "https://dblp.org/rec/journals/corr/abs-2610-37407.html",
            "platform": "DBLP",
            "authors": [{"name": "Daniel Beranek", "kind": "named-author"}],
            "publication": {"year": 2026},
            "target_work_ids": [],
        }

        rendered = MODULE["render_reception_card"](entry, {})

        self.assertIn("DBLP · Daniel Beranek · 2026", rendered)
        self.assertNotIn("Date not clearly pinned", rendered)
        self.assertNotIn("1 January 2026", rendered)


if __name__ == "__main__":
    unittest.main()
