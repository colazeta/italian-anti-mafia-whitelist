"""Private comparison of two archived HTML captures. No fetching or publication.

Visible text means body text outside explicitly hidden elements and metadata.
No JavaScript or stylesheet is executed. All ordinary body anchors, including
hidden navigation, contribute to the link and applicant-hint checks.
"""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from html.parser import HTMLParser
from io import StringIO
import re
from unicodedata import normalize
from urllib.parse import unquote, urldefrag, urljoin, urlsplit
import warnings


_HOST = "https://prefettura.interno.gov.it"
# The four pending review pages and their exact reviewed document targets.
# Only Nuoro has an admitted pair of archived HTML byte identities here.
_SOURCES = {
    "nuoro": ("nuoro/white-list-elenco-imprese-iscritte",
              "68/2026-12/07.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf"),
    "isernia": ("isernia/elenco-imprese-iscritte",
                "11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf"),
    "rimini": ("rimini/evidenza/white-list", "73/2026-05/white-list-elenco-aprile-2026_0.pdf"),
    "vercelli": ("vercelli/evidenza/white-list", "15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf"),
}
_LANDING = _HOST + "/it/prefetture/"
_FILES = _HOST + "/sites/default/files/"
_URL = _LANDING + _SOURCES["nuoro"][0]
PINS = (
    dict(url=_URL, byte_size=75364, sha256="059fc4c3d63bef876e5fab97fdea64cea8837eb01cbdabf4715b6805b80e3e20"),
    dict(url=_URL, byte_size=75364, sha256="b92314e1b757645053894cee5b5525210056d711b0ac4d7828fdca14f9f556a6"),
)
_PAIRS = {"nuoro": PINS}
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_OMIT = frozenset("head title script style noscript template textarea".split())
_HIDDEN = re.compile(r"(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)")
_CUE = re.compile(
    r"\b(?:richiedent[ei]|prim[ae] iscrizion[ei]|domand[ae] (?:di |d )?iscrizion[ei]|"
    r"istanz[ae] (?:di |d )?iscrizion[ei]|richiest[ae] (?:di |d )?iscrizion[ei]|"
    r"(?:richiesto|chiesto) (?:la |l )?iscrizione|in attesa di (?:prima )?iscrizione)\b")


def _require(ok):
    if not ok:
        raise ValueError()


def _clean(text):
    return " ".join(normalize("NFC", text or "").split())


def _hidden(attrs):
    style = "".join(attrs.get("style", "").casefold().split())
    return ("hidden" in attrs or attrs.get("aria-hidden", "").casefold() == "true"
            or bool(_HIDDEN.search(style)))


def _anchor(url, attrs, hidden):
    href = attrs["href"].strip()
    target = urljoin(url, href)
    return (target, _clean(attrs.get("title")), _clean(attrs.get("aria-label")), bool(hidden))


def _projection(text, headings, links):
    return (_clean(" ".join(text)), tuple(_clean(" ".join(h)) for h in headings),
            tuple((*meta, _clean(" ".join(label))) for meta, label in links))


class _Stream(HTMLParser):
    """Streaming parse. Track nesting, text and heading and anchor spans."""
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.stack = []
        self.text, self.headings, self.links = [], [], []
        self.bodies = 0

    def handle_starttag(self, tag, attrs):
        if tag == "base":
            raise ValueError()
        if tag in _VOID:
            return
        _require(len(self.stack) < 160)
        attrs = {k: v or "" for k, v in attrs}
        if tag == "body":
            self.bodies += 1
        _, body, omit, hidden, h1, link = self.stack[-1] if self.stack else ("", False, False, False, None, None)
        body |= tag == "body"
        omit |= tag in _OMIT
        hidden |= _hidden(attrs)
        if body and not omit:
            if tag == "h1" and not hidden:
                h1 = []
                self.headings.append(h1)
            if tag == "a" and "href" in attrs:
                link = []
                self.links.append((_anchor(self.url, attrs, hidden), link))
        self.stack.append((tag, body, omit, hidden, h1, link))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, text):
        if not self.stack:
            return
        _, body, omit, hidden, h1, link = self.stack[-1]
        if body and not omit and not hidden:
            self.text.append(text)
            if h1 is not None:
                h1.append(text)
            if link is not None:
                link.append(text)


def _stream(text, url):
    reader = _Stream(url)
    reader.feed(text)
    reader.close()
    _require(reader.bodies == 1)
    return _projection(reader.text, reader.headings, reader.links)


def _tree(text, url):
    """Independent libxml2 tree parse. Keep text tails of excluded nodes."""
    from lxml import html

    tree = html.document_fromstring(text, parser=html.HTMLParser(no_network=True, huge_tree=False))
    _require(not tree.xpath("//base"))
    body, = tree.xpath("//body")
    values, headings, links = [], [], []

    def walk(node, hidden=False, h1=None, link=None):
        if not isinstance(node.tag, str) or node.tag in _OMIT:
            return
        hidden = hidden or _hidden(node.attrib)
        if node.tag == "h1" and not hidden:
            h1 = []
            headings.append(h1)
        if node.tag == "a" and "href" in node.attrib:
            link = []
            links.append((_anchor(url, node.attrib, hidden), link))

        def emit(value):
            if not hidden and value:
                values.append(value)
                if h1 is not None:
                    h1.append(value)
                if link is not None:
                    link.append(value)

        emit(node.text)
        for child in node:
            walk(child, hidden, h1, link)
            emit(child.tail)

    walk(body)
    return _projection(values, headings, links)


def _hints(value):
    return len(_CUE.findall(re.sub(r"[\W_]+", " ", unquote(value).casefold())))


def _metrics(doc, target):
    text, _, links = doc
    pdfs = {urldefrag(url).url for url, *_ in links if urlsplit(url).path.lower().endswith(".pdf")}
    return dict(links=len(links), expected_pdf=sum(url == target for url, *_ in links),
                pdf_targets=len(pdfs), applicant_hints=_hints(text),
                applicant_links=sum(bool(_hints(" ".join((url, title, alt, label))))
                                    for url, title, alt, _, label in links))


def _compare(key, docs):
    page, file = _SOURCES[key]
    url, target = _LANDING + page, _FILES + file
    pins = _PAIRS[key]
    _require(len(docs) == len(pins) == 2 and pins[0]["sha256"] != pins[1]["sha256"])
    for raw, pin in zip(docs, pins, strict=True):
        _require(pin["url"] == url and type(raw) is bytes and b"\x00" not in raw
                 and 0 < len(raw) == pin["byte_size"] <= 2_500_000
                 and sha256(raw).hexdigest() == pin["sha256"])
    pairs = []
    result = {}
    for raw, suffix in zip(docs, ("before", "after"), strict=True):
        text = raw.decode("utf-8-sig")
        a, b = _stream(text, url), _tree(text, url)
        pairs.append((a, b))
        one, two = _metrics(a, target), _metrics(b, target)
        result.update({k + "_" + suffix: max(v, two[k]) for k, v in one.items()})
    agree = all(a == b for a, b in pairs)
    (old, _), (new, _) = pairs
    result.update(parsers_agree=int(agree),
                  visible_text_equal=int(agree and bool(old[0]) and old[0] == new[0]),
                  h1_equal=int(agree and len(old[1]) == 1 and bool(old[1][0]) and old[1] == new[1]),
                  links_equal=int(agree and bool(old[2]) and old[2] == new[2]))
    _require(all(type(v) is int and 0 <= v <= 10000 for v in result.values()))
    return result


def diagnostics(*docs: bytes) -> dict:
    """Compare only the ordered Nuoro pair. No publication or status decision."""
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return _compare("nuoro", docs)
    except Exception:
        raise ValueError("Nuoro page comparison failed") from None
