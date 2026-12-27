"""Offline regression tests for the Attacks & Spellcasting section (issue #12).

The real PyQt5 widgets are exercised with Qt's ``offscreen`` platform plugin,
so no display is needed. Run from the repository root with::

    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from unittest import mock

# Must be set before a QApplication is created. Respect an explicit setting
# from the caller so the tests can also be run on a real display.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from PyQt5 import QtCore, QtWidgets  # noqa: E402

import dnd_roller_gui as roller  # noqa: E402


def flush_deferred_deletes(app):
    """Deliver deleteLater() requests made by Window.remove_attack."""
    app.processEvents()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


class AttacksSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.window = roller.Window()
        self.app.processEvents()
        self.addCleanup(self._close_window)

    def _close_window(self):
        self.window.close()
        self.window.deleteLater()
        flush_deferred_deletes(self.app)

    def add_attacks(self, count):
        for _ in range(count):
            self.window.add_attack_btn.click()
        self.app.processEvents()

    def fill_attack(self, index, name, attack_bonus="5", damage="1d8+3"):
        row = self.window.attack_widget_list[index]
        row[0].setText(name)
        row[1].setText(attack_bonus)
        row[2].setText(damage)
        row[3].setText("slashing")
        self.window.save_attack(index)

    def test_add_button_stays_available_past_the_old_nine_attack_limit(self):
        for expected in range(1, 21):
            self.assertTrue(
                self.window.add_attack_btn.isVisible(),
                "the + button was hidden before attack #{} could be added".format(expected),
            )
            self.assertTrue(self.window.add_attack_btn.isEnabled())
            self.window.add_attack_btn.click()
            self.app.processEvents()
            self.assertEqual(self.window.num_attacks, expected)
            self.assertEqual(len(self.window.attack_widget_list), expected)
            self.assertEqual(len(self.window.attack_list), expected)
            self.assertTrue(self.window.add_attack_btn.isVisible())

        # Every row, including the ones past the old cap, has real widgets.
        for index, row in enumerate(self.window.attack_widget_list):
            self.assertEqual(len(row), 6, "row {} should have 4 inputs and 2 buttons".format(index))
            self.assertTrue(all(widget.isVisible() for widget in row))

    def test_attacks_grid_is_inside_a_scroll_area_that_scrolls_vertically(self):
        scroll = self.window.attacks_scroll
        self.assertIsInstance(scroll, QtWidgets.QScrollArea)
        self.assertTrue(scroll.widgetResizable())
        content = scroll.widget()
        self.assertIsNotNone(content)
        self.assertIs(content.layout(), self.window.attacks_layout)

        self.add_attacks(30)
        self.app.processEvents()

        for row in self.window.attack_widget_list:
            for widget in row:
                self.assertTrue(content.isAncestorOf(widget))

        viewport_height = scroll.viewport().height()
        self.assertGreater(viewport_height, 0)
        self.assertGreater(content.height(), viewport_height)

        bar = scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "30 attack rows should overflow the viewport")
        self.assertEqual(bar.value(), 0)

        # Scrolling down brings the last row completely into the viewport.
        bar.setValue(bar.maximum())
        self.app.processEvents()
        last_input = self.window.attack_widget_list[-1][0]
        top = last_input.mapTo(scroll.viewport(), QtCore.QPoint(0, 0)).y()
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(top + last_input.height(), viewport_height)

        # The + button lives in the same scrollable grid and is still there.
        self.assertTrue(self.window.add_attack_btn.isVisible())
        self.assertTrue(content.isAncestorOf(self.window.add_attack_btn))

    def test_removing_an_attack_past_the_old_limit_keeps_remaining_rows_working(self):
        self.add_attacks(12)
        for index in range(12):
            self.fill_attack(index, "Attack {}".format(index))
        self.assertEqual(
            [attack[0] for attack in self.window.attack_list],
            ["Attack {}".format(i) for i in range(12)],
        )

        # Click the "-" button of attack index 4.
        self.window.attack_widget_list[4][5].click()
        flush_deferred_deletes(self.app)

        self.assertEqual(self.window.num_attacks, 11)
        self.assertEqual(len(self.window.attack_widget_list), 11)
        self.assertEqual(
            [attack[0] for attack in self.window.attack_list],
            ["Attack {}".format(i) for i in range(12) if i != 4],
        )
        self.assertTrue(self.window.add_attack_btn.isVisible())

        # The rows that moved up still show their own data and roll as themselves.
        for new_index, old_index in enumerate([0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11]):
            row = self.window.attack_widget_list[new_index]
            self.assertEqual(row[0].text(), "Attack {}".format(old_index))
            self.assertEqual(row[1].text(), "5")
            self.assertEqual(row[2].text(), "1d8+3")

        with mock.patch.object(roller, "d", return_value=10):
            self.window.attack_widget_list[4][4].click()
        self.app.processEvents()
        log = self.window.roll_log.toPlainText()
        self.assertIn("Attack 5 attack roll", log)
        self.assertIn("15 : 15", log)
        self.assertIn("Attack 5 damage roll", log)
        self.assertIn("Damage: 13", log)
        self.assertNotIn("Attack 6 attack roll", log)

        # Adding another attack after the removal works and lands at the end.
        self.window.add_attack_btn.click()
        self.app.processEvents()
        self.assertEqual(self.window.num_attacks, 12)
        self.assertEqual(len(self.window.attack_widget_list), 12)
        self.assertEqual(self.window.attack_list[-1], ["", "", "", ""])
        self.assertTrue(self.window.add_attack_btn.isVisible())

    def test_removing_below_the_old_limit_and_growing_again(self):
        self.add_attacks(9)
        self.assertEqual(self.window.num_attacks, 9)
        self.window.attack_widget_list[8][5].click()
        flush_deferred_deletes(self.app)
        self.assertEqual(self.window.num_attacks, 8)
        self.assertTrue(self.window.add_attack_btn.isVisible())

        for expected in (9, 10, 11):
            self.window.add_attack_btn.click()
            self.app.processEvents()
            self.assertEqual(self.window.num_attacks, expected)
            self.assertTrue(self.window.add_attack_btn.isVisible())


if __name__ == "__main__":
    unittest.main()
