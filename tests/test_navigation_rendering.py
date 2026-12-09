import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from generate_projections import render_primary_navigation


class NavigationRenderingTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {
            "site_navigation": {
                "items": [
                    {
                        "id": "application-mappings",
                        "label": "Application Mappings",
                        "href": "/mappings/",
                        "current_paths": [
                            "/mappings/",
                            "/mappings/rag-pipeline/",
                            "/mappings/agentic-er-architecture/",
                        ],
                    }
                ]
            }
        }

    def test_exact_section_route_is_current_page(self):
        nav = render_primary_navigation(self.metadata, "mappings/index.html")
        self.assertIn('href="/mappings/" aria-current="page"', nav)

    def test_nested_route_marks_global_section_as_current_location(self):
        nav = render_primary_navigation(
            self.metadata, "mappings/agentic-er-architecture/index.html"
        )
        self.assertIn('href="/mappings/" aria-current="location"', nav)
        self.assertNotIn('aria-current="page"', nav)


if __name__ == "__main__":
    unittest.main()
