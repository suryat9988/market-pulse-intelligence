"""Static frontend contract: IDs and navigation agree with the JavaScript."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

WEB=Path(__file__).resolve().parents[1]/"mpi"/"web"

class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.views=[]
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if "id" in attrs:self.ids.append(attrs["id"])
        if "data-view" in attrs:self.views.append(attrs["data-view"])

class WebContractTests(unittest.TestCase):
    def test_unique_ids_and_referenced_elements(self):
        page=Structure()
        page.feed((WEB/"index.html").read_text())
        self.assertEqual(len(page.ids),len(set(page.ids)))
        js=(WEB/"app.js").read_text()
        refs=set(re.findall(r'\$\("([a-z0-9-]+)"\)',js))
        self.assertFalse(refs-set(page.ids))
        self.assertFalse(set(page.views)-set(page.ids))
