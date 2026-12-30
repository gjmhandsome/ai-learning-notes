"""Offline evidence tests. No account, network, git writes or API tokens."""
from datetime import date, timedelta
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from scripts import github_verifier as check
from scripts.heatmap import render

DAY = date(2018, 1, 1)
USER = "sample"
REPO = "example"
OID = "a" * 40


def cell(day=DAY, count="1", level=2, text="on January 1st."):
    return (f'<td id="cell-{day}" data-date="{day}" data-level="{level}"></td>'
            f'<tool-tip for="cell-{day}"> {count} contributions {text} </tool-tip>')


def api_cell(day=DAY, count=1, level=2):
    return {"date": str(day), "contributionCount": count, "contributionLevel": check.LEVELS[level]}


def calendar(*days):
    return {"weeks": [{"contributionDays": list(days)}]}


def branch(oid=OID, cursor=None, head=OID):
    actor = {"user": {"login": USER}, "email": "17+sample@users.noreply.github.com"}
    node = {
        "oid": oid, "author": actor, "committer": actor.copy(),
        "authoredDate": "2017-12-31T16:00:00Z", "committedDate": "2021-01-01T00:00:00Z"
    }
    history = {"nodes": [node], "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor}}
    return {
        "viewer": {"login": USER, "databaseId": 17},
        "repository": {
            "nameWithOwner": f"{USER}/{REPO}", "isPrivate": False, "isFork": False,
            "isArchived": False, "viewerPermission": "WRITE",
            "defaultBranchRef": {"name": "main", "target": {"oid": head, "history": history}},
        }
    }


class ProfileTests(unittest.TestCase):
    def test_public_and_authenticated_counts_stay_separate(self):
        second = DAY + timedelta(days=1)
        page = cell(second, "No", 0, "on January 2nd") + cell() + cell(date(2017, 12, 31))
        api = calendar(api_cell(), api_cell(second, 4, 4), api_cell(date(2018, 1, 3)))
        rows = check.combine(page, api, 2018, second)
        self.assertEqual(list(rows), [str(DAY), str(second)])
        self.assertEqual(rows[str(second)], {"count": 0, "level": 0, "api_count": 4, "api_level": 4})

    def test_fails_closed_on_bad_cells(self):
        day = cell()
        for html in (
            "", f"<!--{day}-->", day + day, day.replace("1st", "1th"),
            day.replace("1st", "2nd"), day.replace("January", "February"),
            day.replace('level="2"', 'level="0"'), day.replace('level="2"', 'level="5"'),
            day.replace("1 contributions", "many contributions"),
            day.replace("<td", '<td data-level="1"'), day.replace("</td>", "</td><!--") + "-->",
            day + day[day.index("<tool-tip"):],
        ):
            with self.subTest(html=html), self.assertRaises(ValueError):
                check.parse_profile(html, 2018, DAY)

    def test_tooltip_ordinal_and_plural(self):
        self.assertEqual(check._count("1,234 contributions on December 11th, 2018.", "2018-12-11"), 1234)
        self.assertEqual(check._count("1 contribution on August 23rd", "2018-08-23"), 1)
        self.assertEqual(check._count("No contributions on December 13th", "2018-12-13"), 0)

    def test_graphql_incomplete_is_not_an_empty_day(self):
        for api in (calendar(), calendar(api_cell(count=0)), calendar(api_cell(), api_cell()),
                    calendar(api_cell(count=-1)), calendar(api_cell(count=True))):
            with self.assertRaises(ValueError):
                check.parse_graphql(api, 2018, DAY)

    def test_calendar_scope(self):
        self.assertEqual(len(check._dates(2020, date(2020, 12, 31))), 366)
        self.assertEqual(len(check._dates(2026, date(2026, 12, 30))), 364)
        with self.assertRaises(ValueError):
            check._dates(2020, date(2021, 1, 1))
        with self.assertRaises(ValueError):
            check.fetch_year(USER, 9999, date(9999, 12, 31))
        with self.assertRaises(ValueError):
            check.fetch_year("../name", 2018, DAY)

    @patch.object(check, "_graphql")
    @patch.object(check, "_public_html")
    def test_rejects_unexpected_viewer(self, public, api):
        api.return_value = {"viewer": {"login": "elsewhere"}}
        with self.assertRaises(ValueError):
            check.fetch_year(USER, 2018, DAY)
        public.assert_not_called()


class RemoteTests(unittest.TestCase):
    @patch.object(check, "_graphql")
    def test_remote_sha_and_timezone_on_paginated_history(self, api):
        second = "b" * 40
        api.side_effect = [branch(cursor="next"), branch(second)]
        expected = {OID: str(DAY), second: str(DAY)}
        records = check.verify_commits(USER, REPO, expected, "main", OID)
        self.assertEqual(records.keys(), expected.keys())
        self.assertEqual(records[OID]["author_date"], "2017-12-31T16:00:00Z")
        self.assertEqual(api.call_args.kwargs["after"], "next")

    @patch.object(check, "_graphql")
    def test_rejects_wrong_branch_and_missing_commit(self, api):
        api.return_value = branch()
        for target, head in (("develop", OID), ("main", "b" * 40)):
            with self.assertRaises(ValueError):
                check.verify_commits(USER, REPO, {OID: str(DAY)}, target, head)
        with self.assertRaises(ValueError):
            check.verify_commits(USER, REPO, {"c" * 40: str(DAY)})
        with self.assertRaises(ValueError):
            check.verify_commits(USER, "other/repo", {OID: str(DAY)})
        with self.assertRaises(ValueError):
            check.verify_commits(USER, REPO, {OID: "2017-12-31"})

    @patch.object(check, "_graphql")
    def test_rejects_repository_mismatch_and_concurrent_push(self, api):
        for key, value in (("isPrivate", True), ("isFork", True), ("isArchived", True),
                           ("viewerPermission", "READ"), ("nameWithOwner", "other/repo")):
            data = branch()
            data["repository"][key] = value
            api.return_value = data
            with self.assertRaises(ValueError):
                check.verify_commits(USER, REPO, {OID: str(DAY)})
        second = "b" * 40
        api.side_effect = [branch(cursor="new"), branch(second, head=second)]
        with self.assertRaises(ValueError):
            check.verify_commits(USER, REPO, {OID: str(DAY), second: str(DAY)})

    @patch.object(check, "_graphql")
    def test_both_identities_and_time_order_are_checked(self, api):
        for field, value in (
            ("author", {"email": "unrelated@example.org", "user": {"login": USER}}),
            ("committer", {"email": "17+sample@users.noreply.github.com", "user": None}),
            ("committedDate", "2017-12-30T00:00:00Z"),
            ("committedDate", "9999-01-01T00:00:00Z"),
            ("authoredDate", "2018-01-01T00:00:00"),
        ):
            data = branch()
            data["repository"]["defaultBranchRef"]["target"]["history"]["nodes"][0][field] = value
            api.return_value = data
            with self.assertRaises(ValueError):
                check.verify_commits(USER, REPO, {OID: str(DAY)})

    @patch.object(check, "_graphql")
    def test_repository_contributions_only(self, api):
        def project(name, count):
            return {"repository": {"nameWithOwner": f"{USER}/{name}"}, "contributions": {
                "nodes": [{"occurredAt": "2018-01-01T00:00:00Z", "commitCount": count, "isRestricted": False}],
                "pageInfo": {"hasNextPage": False},
            }}
        selected = project(REPO, 3)
        q1 = {"totalRepositoriesWithContributedCommits": 2,
              "commitContributionsByRepository": [project("other", 9), selected]}
        q2 = {"totalRepositoriesWithContributedCommits": 0, "commitContributionsByRepository": []}
        api.return_value = {"viewer": {"login": USER, "q1": q1, "q2": q2}}
        records = check.fetch_repo_days(USER, REPO, 2018, date(2018, 4, 1))
        self.assertEqual(len(records), 91)
        self.assertEqual(sum(records.values()), 3)
        selected["contributions"]["pageInfo"]["hasNextPage"] = True
        with self.assertRaises(ValueError):
            check.fetch_repo_days(USER, REPO, 2018, DAY)
        q1["commitContributionsByRepository"].pop()
        with self.assertRaises(ValueError):
            check.fetch_repo_days(USER, REPO, 2018, DAY)


class HeatmapTests(unittest.TestCase):
    def test_leap_year_and_safe_title(self):
        start = date(2024, 1, 1)
        days = {str(start + timedelta(days=i)): {"count": i % 5, "level": i % 5, "api_count": 987654}
                for i in range(366)}
        svg = render(2024, days, "<script> & </script>")
        self.assertNotIn("<script>", svg)
        self.assertNotIn("987654", svg)
        root = ElementTree.fromstring(svg)
        cells = root.findall('.//*[@data-date]')
        self.assertEqual(len(cells), 366)
        self.assertEqual(len({(c.attrib["x"], c.attrib["y"]) for c in cells}), 366)
        self.assertEqual(cells[59].attrib["data-date"], "2024-02-29")
        self.assertEqual(cells[0].attrib["y"], "95")  # Monday

    def test_does_not_infer_github_color_from_count(self):
        svg = render(2018, {str(DAY): {"count": 1, "level": 4}}, "Test")
        self.assertIn('data-level="4" data-count="1"', svg)
        self.assertNotIn("2018-01-02", svg)
        for data in ({}, {str(DAY): {"count": 1, "level": 0}}, {"2019-01-01": {"count": 1, "level": 4}}):
            with self.assertRaises(ValueError):
                render(2018, data, "Test")


if __name__ == "__main__":
    unittest.main()
