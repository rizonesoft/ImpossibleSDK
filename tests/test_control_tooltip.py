import os
import pathlib
import sys
import tempfile
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(_ROOT / "tools"), str(_ROOT / "tests")]
import private_desktop
from native_fixture import linked


class TestControlTooltip(unittest.TestCase):
    def test_tooltip_activation_implemented(self):
        root = _ROOT
        driver = (
            '#include "ui/controls/tooltip.h"\n'
            '#include <string.h>\n'
            'int main(void) {\n'
            '    im_palette pal; memset(&pal, 0, sizeof(pal)); pal.theme = IM_LIGHT;\n'
            '    im_tooltip tt; im_tooltip_init(&tt, &pal, NULL);\n'
            '    im_tooltip_set_text(&tt, NULL, "Tip", 3);\n'
            '    int r = im_tooltip_activate(&tt);\n'
            '    im_tooltip_destroy(&tt);\n'
            '    return (r == 1) ? 0 : 1;\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as td:
            drv = pathlib.Path(td) / "driver.c"
            exe = pathlib.Path(td) / ("driver.exe" if os.name == "nt" else "driver")
            drv.write_text(driver, encoding="utf-8")
            linked([drv], exe)
            run = private_desktop.run([str(exe)], timeout=30)
            self.assertEqual(run.returncode, 0, "tooltip activation did not open tooltip")

    def test_tooltip_template_in_registry(self):
        root = _ROOT
        driver = (
            '#include <string.h>\n'
            '#include "ui/controls/tooltip.h"\n'
            '#include "ui/template_data.h"\n'
            'int main(void) {\n'
            '    const char *tpl = im_template_tooltip();\n'
            '    if (!tpl || strcmp(tpl, IM_TOOLTIP_TEMPLATE_KEY) != 0) return 2;\n'
            '    for (int i = 0; i < IM_TEMPLATE_COUNT; i++) {\n'
            '        if (im_templates[i].key && strcmp(tpl, im_templates[i].key) == 0) return 0;\n'
            '    }\n'
            '    return 1;\n'
            '}\n'
        )
        with tempfile.TemporaryDirectory() as td:
            drv = pathlib.Path(td) / "tpl_driver.c"
            exe = pathlib.Path(td) / ("tpl_driver.exe" if os.name == "nt" else "tpl_driver")
            drv.write_text(driver, encoding="utf-8")
            linked([drv], exe)
            run = private_desktop.run([str(exe)], timeout=30)
            self.assertEqual(run.returncode, 0, "im_template_tooltip() returned a template outside im_templates[]")


if __name__ == "__main__":
    unittest.main()
