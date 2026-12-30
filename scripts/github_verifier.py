"""Compare the public GitHub profile calendar with authenticated GraphQL data.

Counts on a profile include other repositories and activities. Keep the API
fields local to the audit directory. Only count/level are public page data.
Python 3.9+, curl and GitHub CLI. This module performs read operations only.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import re
import subprocess
import time

LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
MONTHS = "January February March April May June July August September October November December".split()
SHANGHAI = timezone(timedelta(hours=8))  # fixed throughout the 2018–26 archive
_LOGIN = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?")
_LABEL = re.compile(
    r"(No|0|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*) contributions?"
    r"(?: on ([A-Za-z]+) (\d{1,2})(st|nd|rd|th)?(?:,? (\d{4}))?)?\.?"
)


def _dates(year, until):
    if type(until) is not date or until.year != year:
        raise ValueError("The cutoff must be a date within the requested year")
    first = date(year, 1, 1)
    return [(first + timedelta(days=i)).isoformat() for i in range((until - first).days + 1)]


def _count(label, key):
    m = _LABEL.fullmatch(" ".join(label.split()))
    if not m:
        raise ValueError(f"Unrecognized contribution count for {key}")
    number, month, day, suffix, year = m.groups()
    if month:
        actual = date.fromisoformat(key)
        ordinal = "th" if 11 <= actual.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(actual.day % 10, "th")
        if (month != MONTHS[actual.month - 1] or int(day) != actual.day
                or suffix and suffix != ordinal or year and int(year) != actual.year):
            raise ValueError(f"Tooltip date does not match {key}")
    return 0 if number == "No" else int(number.replace(",", ""))


class _Profile(HTMLParser):
    """Join cells to English tooltips by element id, independent of DOM order."""

    def __init__(self, wanted):
        super().__init__()
        self.wanted = set(wanted)
        self.cells = {}
        self.ids = set()
        self.labels = {}
        self.tip_id = None

    def handle_starttag(self, tag, attributes):
        if tag not in ("td", "tool-tip"):
            return
        attrs = dict(attributes)
        if len(attrs) != len(attributes):
            raise ValueError(f"Ambiguous {tag} attributes")
        if tag == "tool-tip":
            if self.tip_id is not None:
                raise ValueError("Nested tooltips")
            self.tip_id = attrs.get("for")
            self.text = []
            return
        key = attrs.get("data-date")
        if key not in self.wanted:
            return
        cell_id, level = attrs.get("id"), attrs.get("data-level")
        if not cell_id or not re.fullmatch("[0-4]", level or ""):
            raise ValueError(f"Invalid public calendar cell on {key}")
        if key in self.cells or cell_id in self.ids:
            raise ValueError(f"Duplicate public calendar cell on {key}")
        self.cells[key] = (cell_id, int(level))
        self.ids.add(cell_id)

    def handle_data(self, data):
        if self.tip_id:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tip_id:
            self.labels.setdefault(self.tip_id, []).append("".join(self.text))
            self.tip_id = None


def parse_profile(html, year, until):
    """Extract every in-scope date, refusing missing cells or ambiguous counts."""
    expected = _dates(year, until)
    parser = _Profile(expected)
    parser.feed(html)
    parser.close()
    days = {}
    for key in expected:
        if key not in parser.cells:
            raise ValueError(f"Missing public date {key}")
        cell_id, level = parser.cells[key]
        tips = parser.labels.get(cell_id, [])
        if len(tips) != 1:
            raise ValueError(f"Expected one public tooltip for {key}, got {len(tips)}")
        count = _count(tips[0], key)
        if bool(count) != bool(level):
            raise ValueError(f"Invalid public contribution level for {key}")
        days[key] = {"count": count, "level": level}
    return days


def parse_graphql(calendar, year, until):
    """Parse contributionCalendar, excluding the padding in first/last weeks."""
    expected = _dates(year, until)
    wanted = set(expected)
    days = {}
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            key = day["date"]
            if key not in wanted:
                continue
            count = day["contributionCount"]
            level = LEVELS.index(day["contributionLevel"])
            if key in days or type(count) is not int or count < 0 or bool(count) != bool(level):
                raise ValueError(f"Invalid or duplicate GraphQL cell for {key}")
            days[key] = {"api_count": count, "api_level": level}
    if wanted != days.keys():
        raise ValueError(f"Missing GraphQL date {min(wanted - days.keys())}")
    return {k: days[k] for k in expected}


def combine(html, calendar, year, until):
    public = parse_profile(html, year, until)
    api = parse_graphql(calendar, year, until)
    return {key: {**values, **api[key]} for key, values in public.items()}


def _request(args, source):
    """Do not propagate a full command, user credentials or a private response."""
    for attempt in range(3):
        try:
            result = subprocess.run(args, capture_output=True, timeout=50, check=False)
        except subprocess.TimeoutExpired:
            pass
        else:
            if result.returncode == 0:
                return result.stdout.decode("utf-8")
            # Fail closed on explicit permission/rate errors rather than retrying.
            if any(code in result.stderr for code in (b"401", b"403", b"404", b"429", b"rate limit")):
                break
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"{source} request failed, check the connection and GitHub CLI access")


def _graphql(query, **variables):
    args = ["gh", "api", "--hostname", "github.com", "graphql", "-f", "query=" + query]
    for key, value in variables.items():
        if value is not None:
            args.extend(["-f", key + "=" + value])
    response = json.loads(_request(args, "GitHub GraphQL"))
    if response.get("errors") or not response.get("data"):
        raise ValueError("Incomplete GitHub GraphQL response")
    return response["data"]


def _check_login(username):
    if not _LOGIN.fullmatch(username):
        raise ValueError("Invalid GitHub username")


def _repo_name(username, repository):
    _check_login(username)
    owner, sep, name = repository.rpartition("/")
    if (sep and owner.lower() != username.lower()) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", name):
        raise ValueError("Expected a repository owned by the selected GitHub account")
    return name


def _check_window(year, until):
    _dates(year, until)
    if until > datetime.now(SHANGHAI).date():
        raise ValueError("Future date in requested contribution window")


def profile_url(username, year):
    _check_login(username)
    return f"https://github.com/users/{username}/contributions?from={year:04d}-01-01&to={year:04d}-12-31"


def _public_html(username, year):
    # This is the native unauthenticated profile fragment. Explicitly disable
    # .curlrc, never pass a session cookie, and do not follow redirects.
    return _request([
        "curl", "--disable", "--silent", "--show-error", "--fail", "--proto", "=https",
        "--max-time", "40", "--header", "Accept-Language: en", "--header", "Cache-Control: no-cache",
        profile_url(username, year)
    ], "GitHub public profile")


def fetch_years(username, cutoffs):
    """One multi-year GraphQL query, plus one public HTML request per year.

    Use full year windows even for the pilot so GitHub's relative levels can
    be compared with the same view a visitor sees. Strip future dates locally.
    """
    _check_login(username)
    if not cutoffs:
        raise ValueError("At least one year is required")
    fields = []
    for year, until in sorted(cutoffs.items()):
        _check_window(year, until)
        fields.append(
            f'y{year}:contributionsCollection(from:"{year:04d}-01-01T00:00:00Z",'
            f'to:"{year:04d}-12-31T23:59:59Z")'
            '{ contributionCalendar { weeks { contributionDays {date contributionCount contributionLevel} } } }'
        )
    viewer = _graphql("query { viewer { login " + " ".join(fields) + " } }")["viewer"]
    if viewer["login"].lower() != username.lower():
        raise ValueError("The active GitHub account differs from the selected user")
    def one(item):
        year, until = item
        html = _public_html(username, year)
        return year, combine(html, viewer[f"y{year}"]["contributionCalendar"], year, until)

    windows = sorted(cutoffs.items())
    if len(windows) == 1:
        return dict([one(windows[0])])
    # Bounded concurrency for independent, read-only public calendar requests.
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(one, windows))


def fetch_year(username, year, until):
    """Return ISO dates mapped to public count/level plus local api_count/api_level."""
    return fetch_years(username, {year: until})[year]


_HISTORY = """
query($owner:String!,$name:String!,$after:String) {
  viewer { login databaseId }
  repository(owner:$owner,name:$name) {
    nameWithOwner isPrivate isFork isArchived viewerPermission
    defaultBranchRef {
      name target { ... on Commit {
        oid
        history(first:100,after:$after) {
          pageInfo {hasNextPage endCursor}
          nodes {
            oid authoredDate committedDate
            author {email user {login}}
            committer {email user {login}}
          }
        }
      } }
    }
  }
}
"""


def _instant(raw):
    value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Missing time zone on GitHub commit")
    return value


def verify_commits(username, repository, expected, branch="main", head=None):
    """Check SHA -> Shanghai topic day against GitHub's default-branch history.

    Validate both actors, the GitHub-provided ID + login noreply address, dates
    and branch identity. A moving branch invalidates a multi-page observation.
    """
    name = _repo_name(username, repository)
    if not expected:
        raise ValueError("At least one expected commit is required")
    for sha, day in expected.items():
        if not re.fullmatch("[a-f0-9]{40}", sha) or date.fromisoformat(day).isoformat() != day:
            raise ValueError("Expected full Git commit IDs and ISO dates")
    cursor, cursors, checked = None, set(), {}
    while len(checked) < len(expected):
        data = _graphql(_HISTORY, owner=username, name=name, after=cursor)
        repo, viewer = data["repository"], data["viewer"]
        full = f"{username}/{name}"
        if (not repo or viewer["login"].lower() != username.lower()
                or repo["nameWithOwner"].lower() != full.lower()
                or repo["isPrivate"] or repo["isFork"] or repo["isArchived"]
                or repo["viewerPermission"] not in ("WRITE", "MAINTAIN", "ADMIN")
                or not repo["defaultBranchRef"] or repo["defaultBranchRef"]["name"] != branch):
            raise ValueError("Unexpected GitHub repository, account, branch or write permission")
        target = repo["defaultBranchRef"]["target"]
        if head is not None and head != target["oid"]:
            raise ValueError("The remote default branch differs from the expected head")
        head = target["oid"]
        noreply = f"{viewer['databaseId']}+{username}@users.noreply.github.com".lower()
        history = target["history"]
        for commit in history["nodes"]:
            oid = commit["oid"]
            if oid not in expected:
                continue
            if oid in checked:
                raise ValueError(f"Repeated remote commit {oid}")
            for role in ("author", "committer"):
                actor = commit[role]
                if (not actor or not actor["user"] or actor["user"]["login"].lower() != username.lower()
                        or (actor["email"] or "").lower() != noreply):
                    raise ValueError(f"Unexpected remote {role} attribution on {oid}")
            author, committer = _instant(commit["authoredDate"]), _instant(commit["committedDate"])
            if (author.astimezone(SHANGHAI).date().isoformat() != expected[oid]
                    or author > committer or committer > datetime.now(timezone.utc)):
                raise ValueError(f"Unexpected remote commit date on {oid}")
            checked[oid] = {"author_date": commit["authoredDate"], "committer_date": commit["committedDate"]}
        if not history["pageInfo"]["hasNextPage"]:
            break
        cursor = history["pageInfo"]["endCursor"]
        if not cursor or cursor in cursors:
            raise ValueError("Invalid GitHub pagination cursor")
        cursors.add(cursor)
    if checked.keys() != expected.keys():
        raise ValueError(f"{len(expected) - len(checked)} expected commits are missing on the remote branch")
    return checked


def fetch_repo_days(username, repository, year, until):
    """Count commits actually credited to this repo, independent of totals.

    Group quarters into a single GraphQL request. A quarter has at most 92
    daily entries, fewer than GitHub's maximum page size of 100. Reject any
    evidence of truncation. Do not persist metadata for unrelated projects.
    """
    name = _repo_name(username, repository)
    _check_window(year, until)
    expected = f"{username}/{name}".lower()
    days = dict.fromkeys(_dates(year, until), 0)
    fields, windows = [], {}
    for quarter in range(4):
        start = date(year, 1 + 3 * quarter, 1)
        if start > until:
            break
        stop = min(until, (date(year, start.month + 3, 1) - timedelta(days=1)) if quarter < 3 else date(year, 12, 31))
        alias = "q" + str(quarter + 1)
        windows[alias] = (start, stop)
        fields.append(
            f'{alias}:contributionsCollection(from:"{start}T00:00:00Z",to:"{stop}T23:59:59Z")'
            """{
                totalRepositoriesWithContributedCommits
                commitContributionsByRepository(maxRepositories: 25) {
                    repository { nameWithOwner }
                    contributions(first: 100) {
                        nodes { occurredAt commitCount isRestricted }
                        pageInfo { hasNextPage }
                    }
                }
            }"""
        )
    viewer = _graphql("query { viewer { login " + " ".join(fields) + " } }")["viewer"]
    if viewer["login"].lower() != username.lower():
        raise ValueError("Unexpected GitHub account")
    for alias, (start, stop) in windows.items():
        result = viewer[alias]
        groups = result["commitContributionsByRepository"]
        matches = [g["contributions"] for g in groups if g["repository"]["nameWithOwner"].lower() == expected]
        if not matches:
            if result["totalRepositoriesWithContributedCommits"] > len(groups):
                raise ValueError("GitHub returned a truncated repository list")
            continue
        if len(matches) != 1 or matches[0]["pageInfo"]["hasNextPage"]:
            raise ValueError("GitHub returned ambiguous or truncated repository contributions")
        for item in matches[0]["nodes"]:
            day = _instant(item["occurredAt"]).astimezone(SHANGHAI).date()
            key, count = day.isoformat(), item["commitCount"]
            if (not start <= day <= stop or days[key] or type(count) is not int
                    or count < 1 or item["isRestricted"]):
                raise ValueError(f"Invalid daily repository attribution on {key}")
            days[key] = count
    return days
