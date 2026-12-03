"""Importing browsers' exported bookmarks files and finding the bookmarks again."""
from app import bookmark_file

CHROME = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<!-- This is an automatically generated file. -->
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3 ADD_DATE="1600000000" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks bar</H3>
    <DL><p>
        <DT><A HREF="https://example.com/" ADD_DATE="1650000000" ICON="data:image/png;base64,AAAA">Example &amp; Co</A>
        <DT><H3 ADD_DATE="1600000000">Recipes</H3>
        <DL><p>
            <DT><A HREF="https://food.example.com/pie" ADD_DATE="1660000000">Apple pie</A>
            <DT><A HREF="javascript:alert(1)">A bookmarklet</A>
        </DL><p>
    </DL><p>
    <DT><H3>Other bookmarks</H3>
    <DL><p>
        <DT><A HREF="chrome://settings/">Settings</A>
        <DT><A HREF="HTTPS://Example.com" ADD_DATE="1640000000">Example again</A>
    </DL><p>
    <DT><A HREF="https://top.example.com/" ADD_DATE="1670000000">Loose at the top</A>
</DL><p>
"""

FIREFOX = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<H1>Bookmarks Menu</H1>
<DL><p>
    <DT><H3 ADD_DATE="1700000000000000">Toolbar</H3>
    <DL><p>
        <DT><A HREF="https://food.example.com/pie" ADD_DATE="1700000000" TAGS="baking,dessert">Pie!</A>
        <DT><A HREF="place:sort=8&maxResults=10">Most visited</A>
        <DT><A HREF="https://new.example.com/" ADD_DATE="1710000000">Only in Firefox</A>
    </DL><p>
</DL>
"""


def test_the_file_is_read_with_folders_dates_and_only_web_links():
    parsed = bookmark_file.parse(CHROME)
    got = [(link.url, link.title, link.folder) for link in parsed.links]
    assert got == [
        ("https://example.com/", "Example & Co", "Bookmarks bar"),
        ("https://food.example.com/pie", "Apple pie", "Bookmarks bar / Recipes"),
        ("HTTPS://Example.com", "Example again", "Other bookmarks"),
        ("https://top.example.com/", "Loose at the top", ""),
    ]
    assert parsed.skipped == 2  # the bookmarklet and chrome://settings
    assert parsed.links[0].added_at.year == 2022


def test_firefox_tags_and_microsecond_dates_are_read():
    parsed = bookmark_file.parse(FIREFOX)
    assert parsed.links[0].tags == ["baking", "dessert"] and parsed.skipped == 1
    assert bookmark_file._when("1700000000000000").year == 2023 and bookmark_file._when("1700000000000").year == 2023
    assert bookmark_file._when("nonsense") is None and bookmark_file._when("0") is None


def test_the_same_address_written_two_ways_is_one_bookmark():
    assert bookmark_file.url_key("HTTPS://Example.com") == bookmark_file.url_key("https://example.com/")
    assert bookmark_file.url_key("https://example.com/A") != bookmark_file.url_key("https://example.com/a")  # paths keep their case


def test_importing_keeps_each_address_once_with_every_place_it_was_found(client):
    got = client.post("/api/import", json={"profile": "Personal", "html": CHROME}).json()
    assert got == {"profile": "Personal", "links_in_file": 4, "new_bookmarks": 3, "already_had": 0, "new_places": 4, "skipped": 2}
    page = client.get("/api/bookmarks").json()
    assert page["total"] == 3
    example = next(b for b in page["items"] if b["url"] == "https://example.com/")
    assert example["title"] == "Example & Co" and example["added_at"].startswith("2021-12")  # the earliest date of the two
    assert [(p["profile"], p["folder"]) for p in example["places"]] == [("Personal", "Bookmarks bar"), ("Personal", "Other bookmarks")]


def test_importing_again_changes_nothing_and_another_profile_adds_its_places(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    again = client.post("/api/import", json={"profile": "Personal", "html": CHROME}).json()
    assert (again["new_bookmarks"], again["new_places"], again["already_had"]) == (0, 0, 3)
    work = client.post("/api/import", json={"profile": "  Work  ", "html": FIREFOX}).json()
    assert (work["profile"], work["new_bookmarks"], work["already_had"], work["new_places"]) == ("Work", 1, 1, 2)
    assert client.get("/api/bookmarks").json()["total"] == 4
    pie = client.get("/api/bookmarks", params={"q": "pie"}).json()["items"][0]
    assert pie["title"] == "Apple pie"  # the first title is kept
    assert sorted(p["profile"] for p in pie["places"]) == ["Personal", "Work"]


def test_search_matches_every_word_in_title_address_or_folder(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    titles = lambda **params: sorted(b["title"] for b in client.get("/api/bookmarks", params=params).json()["items"])  # noqa: E731
    assert titles(q="apple") == ["Apple pie"]
    assert titles(q="RECIPES") == ["Apple pie"]  # a folder name, any case
    assert titles(q="food.example") == ["Apple pie"]  # the address
    assert titles(q="example &") == ["Example & Co"]  # every word must match
    assert titles(q="100%") == []  # a % is a letter, not a wildcard


def test_filters_narrow_by_profile_and_folder_including_folders_inside(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    client.post("/api/import", json={"profile": "Work", "html": FIREFOX})
    titles = lambda **params: sorted(b["title"] for b in client.get("/api/bookmarks", params=params).json()["items"])  # noqa: E731
    assert titles(profile="Work") == ["Apple pie", "Only in Firefox"]
    assert titles(profile="Personal", folder="Bookmarks bar") == ["Apple pie", "Example & Co"]  # Recipes is inside it
    assert titles(profile="Personal", folder="Bookmarks bar / Recipes") == ["Apple pie"]
    assert titles(profile="Personal", folder="") == ["Loose at the top"]
    facets = client.get("/api/facets").json()
    assert facets["total"] == 4
    assert facets["profiles"] == [{"name": "Personal", "count": 3}, {"name": "Work", "count": 2}]
    assert [(f["folder"], f["count"]) for f in facets["folders"] if f["profile"] == "Personal"] == [
        ("", 1), ("Bookmarks bar", 2), ("Bookmarks bar / Recipes", 1), ("Other bookmarks", 1),  # Bookmarks bar counts what is inside Recipes too
    ]
    assert [(f["folder"], f["count"]) for f in facets["folders"] if f["profile"] == "Work"] == [("Toolbar", 2)]


def test_a_folder_with_only_folders_inside_is_still_offered(client):
    nested = '<!DOCTYPE NETSCAPE-Bookmark-file-1><DL><p><DT><H3>Work</H3><DL><p><DT><H3>Docs</H3><DL><p>' \
        '<DT><A HREF="https://a.example.com/">A</A></DL><p><DT><H3>Tools</H3><DL><p><DT><A HREF="https://b.example.com/">B</A>' \
        '<DT><A HREF="https://a.example.com/">A again</A></DL><p></DL><p></DL>'
    client.post("/api/import", json={"profile": "Work laptop", "html": nested})
    folders = {f["folder"]: f["count"] for f in client.get("/api/facets").json()["folders"]}
    assert folders == {"Work": 2, "Work / Docs": 1, "Work / Tools": 2}  # A is in both, and counted once in Work
    page = client.get("/api/bookmarks", params={"profile": "Work laptop", "folder": "Work"}).json()
    assert page["total"] == 2


def test_sorting_and_pages(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    newest = [b["title"] for b in client.get("/api/bookmarks").json()["items"]]
    assert newest == ["Loose at the top", "Apple pie", "Example & Co"]
    assert [b["title"] for b in client.get("/api/bookmarks", params={"sort": "oldest"}).json()["items"]] == newest[::-1]
    assert [b["title"] for b in client.get("/api/bookmarks", params={"sort": "title"}).json()["items"]] == ["Apple pie", "Example & Co", "Loose at the top"]
    page = client.get("/api/bookmarks", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 3 and [b["title"] for b in page["items"]] == ["Example & Co"]
    assert client.get("/api/bookmarks", params={"sort": "random"}).status_code == 422


def test_a_file_that_is_not_bookmarks_or_has_no_links_is_refused(client):
    assert client.post("/api/import", json={"profile": "Personal", "html": "hello"}).status_code == 400
    assert client.post("/api/import", json={"profile": "Personal", "html": "<DL><p><DT><A HREF=\"chrome://x\">x</A></DL>"}).status_code == 400
    assert client.post("/api/import", json={"profile": "   ", "html": CHROME}).status_code == 422
    assert client.post("/api/import", json={"profile": "x" * 61, "html": CHROME}).status_code == 422
    assert client.get("/api/bookmarks").json()["total"] == 0


def test_a_new_bookmark_is_undecided_and_not_a_favorite(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    assert {(b["verdict"], b["favorite"]) for b in client.get("/api/bookmarks").json()["items"]} == {("", False)}
    assert client.get("/api/facets").json()["verdicts"] == {"undecided": 3, "keep": 0, "discard": 0, "favorite": 0}


def test_keep_discard_and_favorite_and_a_favorite_is_always_kept(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    ids = {b["title"]: b["id"] for b in client.get("/api/bookmarks").json()["items"]}
    pie, example, top = ids["Apple pie"], ids["Example & Co"], ids["Loose at the top"]
    patch = lambda i, **body: client.patch(f"/api/bookmarks/{i}", json=body)  # noqa: E731

    got = patch(pie, favorite=True).json()
    assert (got["verdict"], got["favorite"]) == ("keep", True)  # starring keeps it
    got = patch(example, verdict="keep").json()
    assert (got["verdict"], got["favorite"]) == ("keep", False)
    got = patch(top, verdict="discard").json()
    assert (got["verdict"], got["favorite"]) == ("discard", False)
    assert client.get("/api/facets").json()["verdicts"] == {"undecided": 0, "keep": 2, "discard": 1, "favorite": 1}

    titles = lambda **params: sorted(b["title"] for b in client.get("/api/bookmarks", params=params).json()["items"])  # noqa: E731
    assert titles(show="keep") == ["Apple pie", "Example & Co"]
    assert titles(show="favorite") == ["Apple pie"]
    assert titles(show="discard") == ["Loose at the top"]
    assert titles(show="undecided") == []
    assert titles(show="all") == titles() == ["Apple pie", "Example & Co", "Loose at the top"]
    assert titles(show="keep", q="apple") == ["Apple pie"]  # combines with search

    got = patch(pie, verdict="discard").json()
    assert (got["verdict"], got["favorite"]) == ("discard", False)  # a discarded one loses its star
    patch(pie, favorite=True)
    got = patch(pie, verdict="").json()
    assert (got["verdict"], got["favorite"]) == ("", False)  # and so does one put back to undecided
    patch(example, favorite=True)
    got = patch(example, favorite=False).json()
    assert (got["verdict"], got["favorite"]) == ("keep", False)  # un-starring leaves it kept


def test_importing_again_keeps_what_you_decided(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    pie = client.get("/api/bookmarks", params={"q": "pie"}).json()["items"][0]["id"]
    client.patch(f"/api/bookmarks/{pie}", json={"favorite": True})
    client.post("/api/import", json={"profile": "Work", "html": FIREFOX})
    got = client.get("/api/bookmarks", params={"q": "pie"}).json()["items"][0]
    assert (got["verdict"], got["favorite"]) == ("keep", True)


def test_bad_changes_are_refused(client):
    client.post("/api/import", json={"profile": "Personal", "html": CHROME})
    some = client.get("/api/bookmarks").json()["items"][0]["id"]
    assert client.patch(f"/api/bookmarks/{some}", json={"verdict": "maybe"}).status_code == 422
    assert client.patch("/api/bookmarks/999999", json={"verdict": "keep"}).status_code == 404
    assert client.get("/api/bookmarks", params={"show": "starred"}).status_code == 422
