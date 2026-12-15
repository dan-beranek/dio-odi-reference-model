import unittest
from datetime import datetime, timezone

from scripts import scf_query_rotation as rotation


class QueryRotationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        self.queries = (
            [{"id": f"identity-{i}", "query": f"identity {i}", "group": "identity"} for i in range(2)]
            + [{"id": f"ref-{i}", "query": f"reference {i}", "group": "reference-url-discovery"} for i in range(12)]
            + [{"id": f"doi-{i}", "query": f"doi {i}", "group": "work-identifier"} for i in range(9)]
            + [{"id": "mcp-1", "query": "mcp", "group": "mcp-directory-discovery"}]
        )

    def test_initial_inventory_is_batched_not_treated_as_all_new(self):
        state = rotation.empty_state()
        selected = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        self.assertEqual(len([q for q in selected if q["group"] == "reference-url-discovery"]), 5)
        self.assertEqual(len([q for q in selected if q["group"] == "work-identifier"]), 8)

    def test_provider_state_is_independent(self):
        state = rotation.empty_state()
        attempted = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        state = rotation.record_provider_result(
            state, "Tavily", attempted, success=True, now=self.now,
            inventory_queries=self.queries,
        )
        brave = rotation.select_due_queries(self.queries, state, "Brave", now=self.now)
        self.assertTrue(brave)
        self.assertEqual(len(brave), len(attempted))

    def test_failure_does_not_advance_last_success_or_cursor(self):
        state = rotation.empty_state()
        attempted = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        state = rotation.record_provider_result(
            state, "Tavily", attempted, success=True, now=self.now,
            inventory_queries=self.queries,
        )
        before = state
        failed = rotation.select_due_queries(
            self.queries, state, "Tavily",
            now=datetime(2026, 12, 22, 12, tzinfo=timezone.utc),
        )
        after_failure = rotation.record_provider_result(
            state, "Tavily", failed, success=False,
            now=datetime(2026, 12, 22, 12, tzinfo=timezone.utc),
            inventory_queries=self.queries,
        )
        self.assertEqual(after_failure, before)

    def test_new_query_is_prioritised_without_waiting_for_group_interval(self):
        state = rotation.empty_state()
        first = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        state = rotation.record_provider_result(
            state, "Tavily", first, success=True, now=self.now,
            inventory_queries=self.queries,
        )
        later = datetime(2026, 12, 15, 13, tzinfo=timezone.utc)
        self.assertEqual(
            rotation.select_due_queries(self.queries, state, "Tavily", now=later),
            [],
        )
        changed_inventory = self.queries + [
            {"id": "ref-new", "query": "new canonical target", "group": "reference-url-discovery"}
        ]
        self.assertEqual(
            rotation.select_due_queries(changed_inventory, state, "Tavily", now=later),
            [changed_inventory[-1]],
        )

    def test_reference_url_cursor_advances_to_next_batch(self):
        state = rotation.empty_state()
        selected = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        state = rotation.set_inventory_sizes(state, "Tavily", self.queries)
        state = rotation.record_provider_result(
            state, "Tavily", selected, success=True, now=self.now,
            inventory_queries=self.queries,
        )
        next_day = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
        next_batch = rotation.select_due_queries(
            self.queries, state, "Tavily", now=next_day
        )
        reference_ids = [q["id"] for q in next_batch if q["group"] == "reference-url-discovery"]
        self.assertEqual(reference_ids, [f"ref-{i}" for i in range(5, 10)])

    def test_periodic_full_sweep_becomes_due_after_21_days(self):
        state = rotation.empty_state()
        selected = rotation.select_due_queries(self.queries, state, "Tavily", now=self.now)
        state = rotation.set_inventory_sizes(state, "Tavily", self.queries)
        state = rotation.record_provider_result(
            state, "Tavily", selected, success=True, now=self.now,
            inventory_queries=self.queries,
        )
        self.assertFalse(rotation.full_sweep_due(
            state, "Tavily",
            now=datetime(2027, 1, 4, 12, tzinfo=timezone.utc),
        ))
        self.assertTrue(rotation.full_sweep_due(
            state, "Tavily",
            now=datetime(2027, 1, 5, 12, tzinfo=timezone.utc),
        ))

    def test_bing_target_pages_are_weekly_and_new_targets_are_immediate(self):
        bing_targets = [
            {"id": f"bing-{i}", "query": f"https://danielberanek.cz/page-{i}", "group": "bing-target-pages"}
            for i in range(3)
        ]
        state = rotation.empty_state()
        first = rotation.select_due_queries(
            bing_targets, state, "Bing Webmaster API", now=self.now
        )
        self.assertEqual(len(first), 3)
        state = rotation.record_provider_result(
            state, "Bing Webmaster API", first, success=True,
            now=self.now, inventory_queries=bing_targets,
        )
        six_days = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
        self.assertEqual(
            rotation.select_due_queries(
                bing_targets, state, "Bing Webmaster API", now=six_days
            ),
            [],
        )
        added = bing_targets + [{
            "id": "bing-new",
            "query": "https://method.danielberanek.cz/new-page",
            "group": "bing-target-pages",
        }]
        self.assertEqual(
            rotation.select_due_queries(
                added, state, "Bing Webmaster API", now=six_days
            ),
            [added[-1]],
        )

    def test_full_sweep_overrides_group_intervals_and_batches(self):
        state = rotation.empty_state()
        selected = rotation.select_due_queries(
            self.queries, state, "Tavily", now=self.now, force_full_sweep=True
        )
        self.assertEqual(len(selected), len(self.queries))


if __name__ == "__main__":
    unittest.main()
