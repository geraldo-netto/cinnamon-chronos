"""T1268: user-visible settings text goes through gettext."""

import ast
from pathlib import Path
import unittest


APPLET_DIR = Path(__file__).resolve().parents[1] / "files" / "chronos@geraldo-netto"
TEXT_KEYWORDS = {"label", "title", "text", "tooltip_text", "secondary_text", "placeholder_text"}
TEXT_METHODS = {"set_text", "set_title", "set_label", "set_tooltip_text", "set_placeholder_text",
                "format_secondary_text", "add_buttons", "set_markup", "set_name"}


def has_words(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and \
        any(character.isalpha() for character in node.value)


def literal_text(node):
    """Literal words, including both branches of a conditional expression."""
    if isinstance(node, ast.IfExp):
        return literal_text(node.body) + literal_text(node.orelse)
    if isinstance(node, ast.JoinedStr):
        return [node] if any(map(has_words, node.values)) else []
    return [node] if has_words(node) else []


def text_arguments(call):
    name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
    arguments = list(call.args) if name in TEXT_METHODS else []
    return arguments + [keyword.value for keyword in call.keywords if keyword.arg in TEXT_KEYWORDS]


def untranslated_text(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    return [f"{path.name}:{text.lineno}: {ast.unparse(text)[:80]}"
            for call in calls for argument in text_arguments(call) for text in literal_text(argument)]


class SettingsGettextTests(unittest.TestCase):
    def test_t1268_settings_ui_text_is_never_a_bare_literal(self):
        modules = sorted(APPLET_DIR.glob("chronos_settings_*.py")) + sorted((APPLET_DIR / "6.0").glob("settings_*.py"))
        self.assertTrue(modules)
        found = [entry for path in modules for entry in untranslated_text(path)]
        self.assertEqual(found, [], "wrap user-visible settings text in _() so catalogs can translate it")

    def test_t1268_the_scanner_sees_conditional_and_formatted_text(self):
        source = ('label.set_text("Plain words")\nGtk.Dialog(title="Add" if adding else "Edit")\n'
                  'label.set_text(f"{name} stays")\nlabel.set_text(_("Translated"))\nlabel.set_text("")\n')
        path = Path(self.id().replace(".", "_") + ".py")
        tree_path = Path("/tmp") / path
        tree_path.write_text(source, encoding="utf-8")
        self.addCleanup(tree_path.unlink)
        self.assertEqual(len(untranslated_text(tree_path)), 4)
