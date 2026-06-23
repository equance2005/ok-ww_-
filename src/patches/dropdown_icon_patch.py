"""
Monkey-patch for ok-script framework: add icon support to drop_down config_type.

Apply this patch before creating the OK instance in main.py:

    from src.patches.dropdown_icon_patch import apply_patch
    apply_patch()

After patching, config_type drop_down supports an optional 'option_icons' field:

    self.config_type = {
        'Which Tacet to Farm': {
            'type': 'drop_down',
            'options': ['凝素领域·雷', '凝素领域·火', '凝素领域·冰'],
            'option_icons': ['assets/images/1.png', None, 'assets/images/3.png'],
        },
    }

- option_icons is a list parallel to options.
- Use None for entries without an icon.
- Icon paths are resolved relative to the executable / working directory.
"""

import logging

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFontMetrics, QIcon, QPixmap
from qfluentwidgets import ComboBox

from ok import og

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Store originals for potential rollback
# ---------------------------------------------------------------------------
_original_LabelAndDropDown = None
_original_config_widget = None


# ---------------------------------------------------------------------------
# Patched LabelAndDropDown
# ---------------------------------------------------------------------------

# Import the base class at module level for proper inheritance
from ok.gui.tasks.ConfigLabelAndWidget import ConfigLabelAndWidget
from ok.util.collection import find_index_in_list


class PatchedLabelAndDropDown(ConfigLabelAndWidget):
    """
    Drop-in replacement for ok.gui.tasks.LabelAndDropDown.LabelAndDropDown
    that supports optional icons per option.

    When option_icons is provided (list of str paths or None, same length as options),
    each item is added with addItem(QIcon(path), text). Entries set to None skip the icon.
    """

    # Icon display size in the dropdown menu popup (pixels)
    DROPDOWN_ICON_SIZE = 48

    def __init__(self, config_desc, options, config, key: str, option_icons=None, icon_size=None):
        super().__init__(config_desc, config, key)

        self.key = key
        self.tr_dict = {}
        self.tr_options = []
        self.option_icons = option_icons  # list[str | None] or None

        self.combo_box = ComboBox()

        for i, option in enumerate(options):
            tr = og.app.tr(option)
            self.tr_options.append(tr)
            self.tr_dict[tr] = option

            icon = None
            if self.option_icons and i < len(self.option_icons):
                icon_path = self.option_icons[i]
                if icon_path:
                    pixmap = QPixmap(icon_path)
                    if not pixmap.isNull():
                        # QSS + setIconSize controls display size, source just needs enough resolution
                        icon = QIcon(pixmap.scaledToHeight(128))
                    else:
                        logger.warning(f"dropdown_icon_patch: failed to load icon {icon_path}")

            if icon:
                # qfluentwidgets.ComboBox.addItem(text, icon, userData)
                # (参数顺序与标准 QComboBox.addItem(icon, text) 不同!)
                self.combo_box.addItem(tr, icon)
            else:
                self.combo_box.addItem(tr)

        self.combo_box.setCurrentIndex(find_index_in_list(options, self.config.get(self.key), -1))

        # Monkey-patch _showComboMenu to set icon size on the popup menu
        # (qfluentwidgets ComboBox is a QPushButton; icons are only shown in the RoundMenu popup)
        if self.option_icons:
            my_icon_size = icon_size if icon_size is not None else self.DROPDOWN_ICON_SIZE
            _original_show_menu = self.combo_box._showComboMenu

            def _patched_show_menu():
                _original_show_menu()
                menu = self.combo_box.dropMenu
                if menu is not None:
                    menu.view.setIconSize(QSize(my_icon_size, my_icon_size))

            self.combo_box._showComboMenu = _patched_show_menu

        # Auto-width calculation
        fm = QFontMetrics(self.combo_box.font())
        max_width = 0
        for option_text in self.tr_options:
            max_width = max(max_width, fm.horizontalAdvance(option_text))
        # Add extra space if icons are present (icon width + padding)
        if self.option_icons:
            my_icon_size = icon_size if icon_size is not None else self.DROPDOWN_ICON_SIZE
            max_width += my_icon_size + 16
        self.combo_box.setFixedWidth(max_width + 50)

        self.combo_box.currentTextChanged.connect(self.text_changed)
        self.add_widget(self.combo_box, stretch=0)

    def text_changed(self, text):
        option = self.tr_dict.get(text)
        self.update_config(option)

    def update_value(self):
        tr = og.app.tr(self.config.get(self.key))
        self.combo_box.setText(tr)
        self.combo_box.setCurrentIndex(find_index_in_list(self.tr_options, tr, -1))


# ---------------------------------------------------------------------------
# Patched config_widget factory
# ---------------------------------------------------------------------------
def _patched_config_widget(config_type, config_desc, config, key, value, task):
    """
    Wraps the original ok.gui.tasks.ConfigItemFactory.config_widget,
    adding support for `option_icons` in drop_down config_type entries.
    """
    the_type = config_type.get(key) if config_type is not None else None
    resolved_type = _resolve_type(the_type, value)

    if resolved_type == 'drop_down' and isinstance(the_type, dict) and 'option_icons' in the_type:
        return PatchedLabelAndDropDown(
            config_desc,
            the_type['options'],
            config, key,
            option_icons=the_type['option_icons'],
            icon_size=the_type.get('icon_size'),
        )

    # Fall back to original factory function
    return _original_config_widget(config_type, config_desc, config, key, value, task)


def _resolve_type(the_type, default_value):
    """Local copy of the type resolution logic (must match ok-script's)."""
    if not isinstance(the_type, dict):
        return None
    resolved_type = the_type.get('type')
    if resolved_type:
        return resolved_type
    if 'buttons' in the_type or 'callback' in the_type:
        return 'button'
    if 'options' in the_type:
        if isinstance(default_value, list):
            return 'multi_selection'
        return 'drop_down'
    return None


# ---------------------------------------------------------------------------
# Apply / Rollback
# ---------------------------------------------------------------------------
def apply_patch():
    """
    Apply the dropdown icon patch. Call once before creating the OK instance.
    """
    global _original_LabelAndDropDown, _original_config_widget

    import ok.gui.tasks.ConfigItemFactory as factory
    import ok.gui.tasks.LabelAndDropDown as label_dropdown

    if _original_config_widget is not None:
        logger.info("dropdown_icon_patch already applied, skipping")
        return

    # Save originals
    _original_LabelAndDropDown = label_dropdown.LabelAndDropDown
    _original_config_widget = factory.config_widget

    # Replace
    label_dropdown.LabelAndDropDown = PatchedLabelAndDropDown
    factory.config_widget = _patched_config_widget

    logger.info("dropdown_icon_patch applied successfully")


def rollback_patch():
    """Roll back the dropdown icon patch. Call at shutdown if needed."""
    global _original_LabelAndDropDown, _original_config_widget

    if _original_config_widget is None:
        return

    import ok.gui.tasks.ConfigItemFactory as factory
    import ok.gui.tasks.LabelAndDropDown as label_dropdown

    label_dropdown.LabelAndDropDown = _original_LabelAndDropDown
    factory.config_widget = _original_config_widget

    _original_LabelAndDropDown = None
    _original_config_widget = None
    logger.info("dropdown_icon_patch rolled back")
