"""What the site of the SDK and the site of a program share: text to HTML, code with its colours, and the check of links."""
import ast
import html
import json
import posixpath
import re
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor"))
from markdown_it import MarkdownIt  # noqa: E402


def clean(text):
    return html.escape(text, quote=False)


class Marks(HTMLParser):
    """The names and the links of a page, read as a browser reads them."""

    def __init__(self, text):
        super().__init__()
        self.ids, self.hrefs = [], []
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        for name, value in attributes:
            if name == "id":
                self.ids.append(value or "")
            elif name in ("href", "src"):
                self.hrefs.append(value or "")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", text).lower()).strip("-")


# Colours in code: one pass, so nothing is coloured twice.
WORDS = (r"return|if|else|for|while|switch|case|break|static|const|extern|inline|typedef|struct|enum|bool|int|void|char|float|double|"
         r"size_t|u?int(?:8|16|32|64)_t|wchar_t|long|short|unsigned|true|false|NULL|project|include|LANGUAGES")
TOKENS = re.compile(r"""(?P<c>/\*.*?\*/|//[^\n]*|(?<=\s)\#\s[^\n]*|^\#\s[^\n]*)|(?P<s>L?"(?:\\.|[^"\\\n])*"|<[a-z_/]+\.h>)|(?P<p>^\#\w+)"""
                    r"""|(?P<f>\b(?:im|impossible)_\w+)|(?P<n>\bIM_\w+|\bTIER\b|\bWINDOW\b|\bCONSOLE\b|\bSOURCES\b)|(?P<k>\b(?:""" + WORDS + r""")\b)""",
                    re.S | re.M)


def coloured(code, language):
    if language in ("text", "json", ""):
        return clean(code)
    if language == "sh":
        return re.sub(r"(\s{2,}#.*)$", r'<i class="c">\1</i>', clean(code), flags=re.M)
    out, at = [], 0
    for match in TOKENS.finditer(code):
        out += [clean(code[at:match.start()]), f'<i class="{match.lastgroup}">{clean(match[0])}</i>']
        at = match.end()
    return "".join(out) + clean(code[at:])


def code_block(code, language, name=""):
    return (f'<div class="code"><div class="code-bar"><span>{clean(name)}</span><button class="copy" type="button">Copy</button></div>'
            f'<pre tabindex="0"><code>{coloured(code.rstrip(), language)}</code></pre></div>\n')


# What a written page says about itself on its first line, and whether it still holds

DIRECTIVE = re.compile(r"<!-- page: (.*?) -->\n")
DAY = re.compile(r"\d{4}-\d\d-\d\d")


def facts_of(line):
    return dict(re.findall(r'(\w+)="?((?<=")[^"]*|[^\s"]+)"?', line))


def changed_since(git, page, sources, at=None):
    """The sources that changed after the page was read against them, up to the commit `at`, or up to the files as they are now.
    It was read in the commit that wrote its day of review, or in a later one of that day. To mend a word is no review."""
    to = [at] if at else []
    first = DIRECTIVE.match(git("show", f"{at or 'HEAD'}:{page}") + "\n")
    day = facts_of(first[1]).get("reviewed", "") if first else ""
    there = ""
    if DAY.fullmatch(day):
        read = [git("log", "-1", "--format=%H", *how, *to, "--", page) for how in (["--pickaxe-regex", "-S", f'reviewed="?{day}'], [f"--before={day}T23:59:59"])]
        there = git("log", "-1", "--topo-order", "--format=%H", *filter(None, read), "--", page) if any(read) else ""
    return [s for s in sources if git("diff", "--name-only", there, *to, "--", s)] if there else []


def options_of(source):
    """The options that a tool takes, from its code: what it hands to add_argument, and what it compares its arguments with or
    looks up in them, unless it stops with an error then. A word anywhere else is no option, however much it looks like one.
    A tool that is not Python has every one that it quotes."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set(re.findall(r"""["'](--[\w-]+)["']""", source))
    nodes = list(ast.walk(tree))
    named = lambda node: node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")  # noqa: E731
    adds, given = {"add_argument"}, {"argv"}  # what adds an option, and what holds the arguments, under every name it gets
    given |= {a.arg for n in nodes if isinstance(n, ast.arguments) for a in [*n.args, *n.kwonlyargs, *filter(None, [n.vararg])] if a.arg in ("args", "arguments")}
    of_given = lambda node: any(named(n) in given for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute)))  # noqa: E731
    before = 0
    while before != len(adds) + len(given):
        before = len(adds) + len(given)
        for node in nodes:
            into = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.For, ast.comprehension, ast.NamedExpr)) else []
            value = getattr(node, "value", getattr(node, "iter", None))
            for name in (n.id for target in into for n in ast.walk(target) if isinstance(n, ast.Name)):
                if isinstance(value, (ast.Name, ast.Attribute)) and named(value) in adds:
                    adds.add(name)
                elif not isinstance(value, ast.Call) or isinstance(value.func, ast.Name) and value.func.id in ("list", "iter", "enumerate", "next", "sorted", "set"):
                    given |= {name} if of_given(value) else set()
    words = lambda parts: {n.value for part in parts for n in ([part, *part.elts] if isinstance(part, (ast.Tuple, ast.List, ast.Set)) else [part])  # noqa: E731
                           if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"--[\w-]+", n.value)}

    held = {}  # the values that each name is given
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                held.setdefault(named(target), []).append(node.value)

    def wrong(value, seen=()):
        """Whether to leave with this is an error: any word, and any number but 0. What a function gives back may be both."""
        if isinstance(value, ast.Constant):
            return bool(value.value)
        if isinstance(value, ast.Call):  # "...".format(...) and "...".join(...) are words, and str(...) is
            return isinstance(value.func, ast.Attribute) and wrong(value.func.value, seen) or named(value.func) in ("str", "repr")
        if isinstance(value, ast.BinOp):
            return wrong(value.left, seen) or wrong(value.right, seen)
        if isinstance(value, (ast.IfExp, ast.BoolOp)):
            return all(wrong(v, seen) for v in ([value.body, value.orelse] if isinstance(value, ast.IfExp) else value.values))
        if isinstance(value, (ast.Name, ast.Attribute)):
            return named(value) not in seen and named(value) in held and all(wrong(v, (*seen, named(value))) for v in held[named(value)])
        return isinstance(value, (ast.JoinedStr, ast.Tuple, ast.List, ast.Dict, ast.UnaryOp))

    def stops(statement):
        """With an error: a word or a number other than 0, as Python reads it."""
        what = statement.exc if isinstance(statement, ast.Raise) else statement.value if isinstance(statement, (ast.Expr, ast.Return)) else None
        if isinstance(what, ast.Call):
            if named(what.func) in ("error", "fail"):
                return True
            if named(what.func) not in ("exit", "_exit", "SystemExit"):
                return isinstance(statement, ast.Raise)
            return bool(what.args) and wrong(what.args[0])
        if isinstance(statement, ast.Raise):
            return named(what) != "SystemExit"
        return isinstance(statement, ast.Return) and not (isinstance(what, ast.Constant) and what.value is True) and what is not None and wrong(what)
    refused = {id(n) for node in nodes if isinstance(node, ast.If) and any(map(stops, node.body)) for n in ast.walk(node.test)
               if isinstance(n, ast.Compare) and not any(isinstance(op, (ast.NotIn, ast.NotEq)) for op in n.ops)}
    found = set()
    for node in nodes:
        if isinstance(node, ast.Call) and (named(node.func) in adds or isinstance(node.func, ast.Attribute) and node.func.attr in ("index", "count") and of_given(node.func.value)):
            found |= words(node.args)
        elif isinstance(node, ast.Compare) and id(node) not in refused and of_given(node):
            found |= words([node.left, *node.comparators])
    return found


def wrong_commands(code, read):
    """What a terminal example says that is not so. read(path) gives the text of a file, or None."""
    wrong = []
    code = re.sub(r"[ \t]*[\\`^][ \t]*\n[ \t]*", " ", code).replace("\\", "/")  # a command may go on in the next line
    for tool, rest in re.findall(r"(?<![\w./-])(?:\./)*((?:tools|scripts)/[\w/.-]+\.py)([^\n#]*)", code):
        source = read(tool)
        if source is None:
            wrong.append(f"no such command: {tool}")
            continue
        has = options_of(source)
        wrong += [f"{tool} has no {option}" for option in re.findall(r"(?<!\S)--[\w-]+", rest) if option not in has]
    return wrong


def _leaves(data):
    if isinstance(data, dict):
        for key, value in data.items():
            yield key, value
            yield from _leaves(value)
    elif isinstance(data, list):
        for value in data:
            yield from _leaves(value)


def not_so(text, there, read, version=None, sources=()):
    """What a page says that is not so, where a machine can read it: the commands and options of terminal examples, files in code
    marks, the version of the program as (label, version), and a setting written as `name = value` that a JSON or TOML source has."""
    wrong = []
    for language, code in re.findall(r"^```(\w*)[^\n]*\n(.*?)^```", text, re.M | re.S):
        if language in ("sh", "powershell", "bash", "console"):
            wrong += wrong_commands(code, read)
    prose = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    for path in sorted(set(re.findall(r"`((?:tools|scripts|docs|src|tests|site|include|ui)/[\w./-]+\.[a-z]+)`", text))):
        if not there(path):
            wrong.append(f"names {path}, which is not there")
    if version:
        label, number = version
        wrong += [f"says {label} {said}, and app.json says {number}" for said in re.findall(rf"\b{re.escape(label)}\s+(?:version\s+)?(\d+\.\d+\.\d+)\b", prose) if said != number]
    known = {}
    for source in sources:
        try:
            data = {".json": json.loads, ".toml": tomllib.loads}[Path(source).suffix](read(source) or "")
        except (KeyError, ValueError):
            continue
        for key, value in _leaves(data):
            if not isinstance(value, (dict, list)):
                known.setdefault(key, {})[json.dumps(value).strip('"')] = source
    for name, said in re.findall(r"`\"?([A-Za-z_][\w-]*)\"?\s*[:=]\s*\"?([^`\"]+?)\"?`", prose):
        if name in known and said not in known[name]:
            value, source = next(iter(known[name].items()))
            wrong.append(f"says {name} = {said}, and {source} says {value}")
    return wrong


def found_by(name, title, body):
    """What the search of a site knows of one page: its title, and each part by its heading, with the words in code beside it."""
    plain = lambda piece: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", piece))).strip()  # noqa: E731
    parts = re.split(r'(<h[23] id="[^"]+">.*?</h[23]>)', body, flags=re.S)
    for head, text in zip(parts[1::2], parts[2::2]):
        anchor, heading = re.match(r'<h[23] id="([^"]+)">(.*?)</h', head, re.S).groups()
        entry = {"t": title, "h": plain(heading), "u": f"{name}.html#{anchor}", "x": plain(text)[:240]}
        codes = list(dict.fromkeys(html.unescape(c).strip() for c in re.findall(r"<code>([^<]+)</code>", text) if c.strip()))
        yield {**entry, "k": " ".join(codes)} if codes else entry


def render(text, where, fault, fence, target):
    """Markdown as HTML. HTML in it is shown as text. fence(token) gives the HTML of a piece of code, target(href) the
    address of a link, and fault(text) takes what is wrong."""
    tokens = MarkdownIt("commonmark", {"html": False}).enable("table")
    parsed = tokens.parse(text)
    for index, token in enumerate(parsed):
        if token.type == "code_block":
            fault(f"{where}: indented code is not checked, use a fence: {token.content.strip().splitlines()[0]}")
        if token.type == "fence":
            token.type, token.content = "html_block", fence(token)
            token.tag, token.children = "", None
        elif token.type == "heading_open":
            token.attrSet("id", slug(parsed[index + 1].content))
        elif token.type == "table_open":
            token.type, token.content = "html_block", '<div class="tw"><table>\n'
        elif token.type == "table_close":
            token.type, token.content = "html_block", "</table></div>\n"
        elif token.type == "inline":
            for child in token.children:
                if child.type == "link_open":
                    child.attrSet("href", target(child.attrGet("href")))
    out = tokens.renderer.render(parsed, tokens.options, {})
    return re.sub(r"<blockquote>\s*<p>\[!(NOTE|TIP|IMPORTANT|WARNING)\]\s*", lambda m: f'<blockquote><p><b>{m[1].capitalize()}</b> ', out)


def address_of(name):
    """The address of a file of a site: a folder is asked for by its name, and reindex.html is no folder."""
    return re.sub(r"(^|/)index\.html\Z", r"\1", name)


def check_links(files, own, fault):
    """Hands every link inside the site that leads nowhere to fault(text), and returns the addresses outside it."""
    outward = set()
    pages = {name: Marks(data) for name, data in files.items() if name.endswith(".html")}
    ids = {name: set(page.ids) for name, page in pages.items()}
    for name, page in pages.items():
        for twice in sorted({i for i in page.ids if page.ids.count(i) > 1}):
            fault(f"{name}: two things are called #{twice}")
        for href in page.hrefs:
            if href == own[:-1] or href.startswith(own):
                href = "/" + href[len(own):]
            if "://" in href or href.startswith("mailto:"):
                outward.add(href.split("#")[0])
                continue
            path, _, part = href.partition("#")
            full = path.lstrip("/") if path.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            if path.endswith("/") or full in ("", "."):
                full = posixpath.join("" if full == "." else full, "index.html").lstrip("/")
            if full not in files:
                fault(f"{name}: leads nowhere: {href}")
            elif part and full in ids and part not in ids[full]:
                fault(f"{name}: no such part: {href}")
    return outward
