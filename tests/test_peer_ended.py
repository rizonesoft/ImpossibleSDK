"""A listener that ends a control while its peer is made (D05 T02 s26): tests/fixtures/peer_ended.c over every control of the kit."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import kit_objects
import private_desktop
from test_control_scroll_view import built

# Calls that need less than both fields: the function they stand in, and why.
KEEPS_NO_ID = {"im_listview_create_row_peer": "a row's peer is found through the list's, and goes with it"}
BELOW_ITS_OWN = {
    "create_parts": "the buttons of a scroll bar", "im_menu_create_peer": "the rows of a menu, below its root", "sync_children": "the texts of a title bar",
    "im_content_dialog_create_peer": "the buttons of a dialog", "im_popup_mgr_open": "the manager keeps the tree of all its pop-ups",
    "put_peer": "the items of a calendar and the parts of a navigation view",
}


BOTH = [(r"^ *desc\.owner_tree = .*\n", ""), (r"^ *desc\.owner_id = .*\n", "")]
INLINE = [(r"^ *\.owner_tree = &\w+->peer_tree, \.owner_id = &\w+->peer_id,?[^\n]*\n", "")]
KEEP = r"(= im_peer_create\(tree, parent, &desc, &id\);\n)"
FAULTS = {  # the control, its file, and what is put back or left out
    "button": ("controls/button.c", [*BOTH, (KEEP, r"\1    if (r == IM_PEER_OK) btn->peer_tree = tree, btn->peer_id = id;\n")]),
    "toggle": ("controls/toggle.c", [*BOTH, (KEEP, r"\1    if (r == IM_PEER_OK) t->peer_tree = tree, t->peer_id = id;\n")]),
    "listview": ("controls/listview.c", [*BOTH, (KEEP, r"\1    if (r == IM_PEER_OK) lv->peer_tree = tree, lv->peer_id = id;\n")]),
    "tooltip": ("controls/tooltip.c", [*BOTH, (r"( = im_peer_create\(tree, parent, &desc, &id\);\n)", r"\1    if (r == IM_PEER_OK) tt->peer_tree = tree, tt->peer_id = id;\n")]),
    "scroll_view": ("controls/scroll_view.c", [*BOTH, (KEEP, r"\1    if (r == IM_PEER_OK) ctl->peer_tree = tree, ctl->peer_id = id;\n")]),
    "text_box": ("controls/text_box.c", [*INLINE, (KEEP, r"\1    if (result == IM_PEER_OK) tb->peer_tree = tree, tb->peer_id = id;\n")]),
    "number_box": ("controls/number_box.c", [*INLINE, (KEEP, r"\1    if (result == IM_PEER_OK) nb->peer_tree = tree, nb->peer_id = id;\n")]),
    "scroll_bar": ("controls/scroll_bar.c", [(r"^ *\.owner_tree = &ctl->peer_tree, \.owner_id = &ctl->peer_id [^\n]*\n", ""), (KEEP, r"\1    if (r == IM_PEER_OK && !t.ended) ctl->peer_tree = tree, ctl->peer_id = id;\n")]),
    "menu": ("controls/menu.c", [(r",\n *\.owner_tree=&m->tree,\.owner_id=&m->peer\};", "};"), (r"(im_peer_create\(tree,parent,&desc,&root\);\n)", r"\1    if (result == IM_PEER_OK) m->tree = tree, m->peer = root;\n")]),
    "title_bar": ("controls/title_bar.c", [*BOTH, (KEEP, r"\1    if (result == IM_PEER_OK) bar->tree = tree, bar->peer = id;\n")]),
    "content_dialog": ("controls/content_dialog.c", [(r"\.owner_id=&d->actions\[i\],", ""), (r"(        char encoded\[4\];)", r"        d->actions[i]=child;\n\1")]),
    "calendar_view": ("controls/calendar_view.c", [(r"(\.on_removed = im_calendar_view_peer_removed,) \.owner_tree = [^\n]*", r"\1"), (r"( : im_peer_create\(tree, parent, &desc, &id\);\n)", r"\1    if (r == IM_PEER_OK) ctl->peer_tree = tree, ctl->peer_id = id;\n")]),
    "navigation_view": ("controls/navigation_view.c", [(r"^ *\.owner_tree = &ctl->peer_tree, [^\n]*\n", ""), (r"( : im_peer_create\(tree, parent, &desc, &id\);\n)", r"\1    if (r == IM_PEER_OK) ctl->peer_tree = tree, ctl->peer_id = id;\n")]),
    "info_badge": ("controls/info_badge.c", [(r"^ *\.owner_tree = &badge->tree, [^\n]*\n", ""), (r"^    return im_peer_create\(tree, owner, &desc, out_id\);\n", "    const im_peer_result r = im_peer_create(tree, owner, &desc, out_id);\n    if (r == IM_PEER_OK) badge->tree = tree, badge->peer = *out_id;\n    return r;\n")]),
    "popup": ("popup.c", [(r"^ *if \(cur >= 0\) pd\.owner_id = .*\n", ""), (r"( *if \(desc->move_focus_in\) \{\n)", r"        cur = popup_find_index(mgr, id);\n        if (cur >= 0) mgr->stack[cur].peer_id = pid;\n\1")]),
}
MORE = {  # the control, its file, and a fault that is not about the two fields
    "the tree is not kept": ("toggle", "controls/toggle.c", [(r"^ *desc\.owner_tree = .*\n", "")]),
    "the old peer answers for a list that is gone": ("listview", "controls/listview.c", [(r"^ *lv_answer_for\(old_tree, old_id, IM_PAT_NONE, NULL\);\n", "")]),
    "a refused peer takes the old one along": ("number_box", "controls/number_box.c", [(r"^ *if \(stays && held\.tree\) put_back.*\n", "")]),
    "the help of the owner before is lost": ("tooltip", "controls/tooltip.c", [(r"(&tt->help\.own\);\n) *tt_help_give_back\(before\);\n", r"\1    im_peer_str_free(before.alloc, &(im_peer_str){before.own.data, before.own.len});\n")]),
    "the tip is read after its owner's help is back": ("tooltip", "controls/tooltip.c", [(r"^( *)tt_help_give_back\(before\); /\* last:.*\n", r"\1tt_help_give_back(before);\n\1tt->help.owner = IM_PEER_NONE;\n")]),
    "a button of a number box is left out": ("number_box", "controls/number_box.c", [(r"^ *if \(result == IM_PEER_OK\) result = tell_buttons\(nb\);\n", "        if (result == IM_PEER_OK) (void)tell_buttons(nb);\n")]),
    "the parts of a refused number box do not come back": ("number_box", "controls/number_box.c", [(r"i = 0; i < 4; i\+\+\) \{\n( *if \(im_peer_unmute)", r"i = 0; i < 1; i++) {\n\1")]),
    "a title bar ended by its own focus": ("title_bar", "controls/title_bar.c", [(r"^ *if \(!im_peer_is_alive\(tree, id\)\) return IM_PEER_ERR_REMOVED; /\* whoever heard of the focus.*\n", "")]),
    "a pop-up whose peer went with the focus": ("popup", "popup.c", [(r"^ *if \(popup_find_index\(mgr, id\) >= 0 && !im_peer_is_alive.*\n", "")]),
    "a dialog whose button went with the focus": ("content_dialog", "controls/content_dialog.c", [(r"^    return stands_whole\(d,tree\);\n", "    return true;\n")]),
    "a dialog without a button that was told of before": ("content_dialog", "controls/content_dialog.c", [(r"!im_peer_is_alive\(tree,d->actions\[i\]\)", "(int)i == (int)d->focus && !im_peer_is_alive(tree,d->actions[i])")]),
    "a pop-up closed as it takes the focus": ("popup", "popup.c", [(r"^ *if \(popup_find_index\(mgr, id\) < 0\) return false;\n", "")]),
    "a menu read after it closed": ("menu", "controls/menu.c", [(r"result==IM_PEER_OK && im_peer_is_alive\(tree,root\) && i<", "result==IM_PEER_OK && i<")]),
}


def functions(text):
    """Every function of a C file in this kit's style: its name and its text."""
    for m in re.finditer(r"^(?!typedef|struct|enum|#)[A-Za-z_][^\n;=]*?\b(\w+)\([^;{]*\)\s*\{\n.*?^\}", text, re.M | re.S):
        yield m.group(1), m.group(0)


def unowned(name, text):
    """The calls of im_peer_create whose owner would hear of its peer too late."""
    wrong = []
    for function, body in functions(text):
        for call in re.finditer(r"\bim_peer_create\(", body):
            if function == "im_peer_create" or function in KEEPS_NO_ID:
                continue
            handed = re.match(r"im_peer_create\([^,]+, ?([^,]+), ?&(\w+)", body[call.start():])
            root = handed.group(1) == "parent"
            about = body[:call.start()]
            about = about[[m.start() for m in re.finditer(rf"\bim_peer_desc {handed.group(2)}\b", about)][-1]:]  # what is said of this peer, not of another
            if not re.search(r"owner_id ?=", about) or (root and function != "put_peer" or function not in BELOW_ITS_OWN) and not re.search(r"owner_tree ?=", about):
                wrong.append(f"{name}: {function}")
    return wrong


class PeerEnded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(unittest.mock.patch.dict(os.environ))
        cls.folder = pathlib.Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        probe = cls.folder / "probe.c"
        probe.write_text("int main(void) { return 0; }\n", encoding="utf-8")
        ours = ["-fsanitize=address", "-g"]
        exe = cls.folder / ("probe.exe" if os.name == "nt" else "probe")
        made = subprocess.run([cls.cc, *ours, str(probe), "-o", str(exe)], capture_output=True)
        cls.flags = ours if not made.returncode and not private_desktop.run([str(exe)], capture_output=True, timeout=300).returncode else []
        os.environ.setdefault("IMPOSSIBLE_TEST_OBJECTS", str(cls.folder))
        cls.exe = built("peer_ended", cls.folder, flags=cls.flags)

    def ran(self, exe, *only):
        return private_desktop.run([str(exe), str(ROOT / "fonts" / "selawk.ttf"), *only], capture_output=True, text=True, timeout=300)

    def test_nothing_of_an_ended_control_is_left(self):
        done = self.ran(self.exe)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "PEER_ENDED_OK"), done.stderr[:6000])

    def test_no_control_waits_for_the_id_of_its_peer(self):
        wrong = [w for path in sorted((ROOT / "ui").rglob("*.c")) for w in unowned(path.name, path.read_text(encoding="utf-8"))]
        self.assertEqual(wrong, [])
        toggle = (ROOT / "ui/controls/toggle.c").read_text(encoding="utf-8")
        for field in ("tree", "id"):
            self.assertEqual(unowned("toggle.c", re.sub(rf"desc\.owner_{field} = [^;]*;", "", toggle)), ["toggle.c: im_toggle_create_peer"])
        menu = (ROOT / "ui/controls/menu.c").read_text(encoding="utf-8")
        self.assertEqual(unowned("menu.c", menu.replace(",.owner_id=&m->rows[i].peer", "")), ["menu.c: im_menu_create_peer"], "a row, whose menu does have both")

    def test_each_control_is_held(self):
        if not self.flags:
            self.skipTest("the faults show where the compiler watches the addresses")
        kit = [pathlib.Path(p) for p in kit_objects.kit(ROOT)]
        watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined", *self.flags]
        own = ROOT / "tests/fixtures/peer_ended.c"
        objects = dict(zip([*kit, own], kit_objects.compiled(self.cc, ROOT, [*kit, own], self.folder, watch)))
        faults = [(only, only, *fault) for only, fault in FAULTS.items()] + [(name, *fault) for name, fault in MORE.items()]
        for name, only, file, changes in faults:
            with self.subTest(fault=name):
                source = ROOT / "ui" / file
                text = source.read_text(encoding="utf-8")
                for old, new in changes:
                    text, times = re.subn(old, new, text, flags=re.M)
                    self.assertEqual(times, 1, old)
                bad = self.folder / f"bad_{source.name}"
                bad.write_text(text, encoding="utf-8")
                made = subprocess.run([self.cc, *watch, "-I", str(source.parent), *kit_objects.includes(ROOT), "-c", str(bad), "-o", str(bad.with_suffix(".o"))],
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(made.returncode, 0, made.stderr[-3000:])
                exe = self.folder / ("bad.exe" if os.name == "nt" else "bad")
                linked = subprocess.run([self.cc, *watch, *(str(bad.with_suffix(".o")) if path == source else o for path, o in objects.items()), "-o", str(exe)],
                                        capture_output=True, text=True, timeout=300)
                self.assertEqual(linked.returncode, 0, linked.stderr[-3000:])
                self.assertNotEqual(self.ran(exe, only).returncode, 0)


if __name__ == "__main__":
    unittest.main()
