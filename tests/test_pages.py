"""Every page keeps the shared look: the v2 layout (sidebar, theme button, logo, Dashboard link, apps list, Send feedback) and the
shared colour tokens, so the app looks like the others in both light and dark."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_every_page_opts_into_the_shared_look():
    pages = list((ROOT / "templates").glob("*.html"))
    assert pages
    for page in pages:
        html = page.read_text()
        assert 'data-ui="v2"' in html, f"{page.name}: <html> needs data-ui=\"v2\""
        assert '{% include "shared_head.html" %}' in html, f"{page.name}: include the shared head"
        assert 'class="app-header"' in html, f"{page.name}: needs the .app-header"
        assert html.index('id="app-nav-mount"') < html.index("<main"), f"{page.name}: the nav mount goes right after the header, before <main>"


def test_styles_use_the_shared_colour_tokens_not_hex_codes():
    css = re.sub(r"/\*.*?\*/", "", (ROOT / "static" / "style.css").read_text(), flags=re.S)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", css), "use var(--accent), var(--success-bg), ... so dark mode follows (see shared-assets README)"
