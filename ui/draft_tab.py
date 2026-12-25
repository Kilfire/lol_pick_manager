"""
Вкладка «Драфт».

Порядок пиков как в лиге: 1 синяя, 2 красные, 2 синие, 1 красная,
1 красная, 2 синие, 1 красная (всего 10 пиков, см. core.draft.DRAFT_ORDER).

Для каждой стороны выбирается пресет — из него берётся пул чемпионов.
Пользователь отмечает, какая сторона — союзники; для неё показываются
подсказки, каких ролей в составе ещё не хватает (Пил, АД, АП, Хил,
Энгейдж, Танк), а чемпионы пула, которые закрывают недостающее,
поднимаются в начало списка.
"""
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel,
    QComboBox, QRadioButton, QButtonGroup, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QSizePolicy,
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QPixmap, QIcon, QColor

from core.models import (
    Preset, Champion, ROLES, TIER_ORDER, role_display, damage_class_display,
)
from core.draft import (
    BLUE, RED, DRAFT_ORDER, NEEDS, NEED_TR_KEYS,
    team_coverage, missing_needs, covers_missing,
)
from core.i18n import tr, lang_manager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SIDE_COLORS = {BLUE: "#4A9EFF", RED: "#E74C3C"}
GOLD = "#C89B3C"
GOOD = "#2ECC71"
BAD = "#E74C3C"
MUTED = "#6A7A8A"

_pixmap_cache: dict[tuple[str, int], QPixmap | None] = {}


def load_pixmap(icon_path: str, size: int) -> QPixmap | None:
    """Загружает иконку (с кешем). Пути вида icons\\champions\\X.png из
    пресетов, сохранённых на Windows, приводятся к обычным слэшам."""
    if not icon_path:
        return None
    key = (icon_path, size)
    if key in _pixmap_cache:
        return _pixmap_cache[key]
    path = icon_path.replace("\\", "/")
    full = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
    pix = None
    if os.path.exists(full):
        loaded = QPixmap(full)
        if not loaded.isNull():
            pix = loaded.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
    _pixmap_cache[key] = pix
    return pix


def side_name(side: str) -> str:
    return tr("draft_side_blue_short" if side == BLUE else "draft_side_red_short")


# ── Слот пика ─────────────────────────────────────────────────────────────────

class PickSlot(QFrame):
    """Одна ячейка пика: номер хода, иконка, имя, роль/класс/тир."""

    def __init__(self, side: str, order: int, parent=None):
        super().__init__(parent)
        self._side = side
        self._champ: Champion | None = None
        self._active = False
        self.setObjectName("pickSlot")
        self.setFixedHeight(68)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(8)

        self.lblOrder = QLabel(f"#{order}")
        self.lblOrder.setObjectName("slotOrder")
        self.lblOrder.setFixedWidth(30)
        lay.addWidget(self.lblOrder)

        self.lblIcon = QLabel()
        self.lblIcon.setObjectName("slotIcon")
        self.lblIcon.setFixedSize(52, 52)
        self.lblIcon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.lblIcon)

        col = QVBoxLayout()
        col.setSpacing(2)
        self.lblName = QLabel("—")
        self.lblName.setObjectName("slotName")
        self.lblName.setWordWrap(True)
        self.lblInfo = QLabel("")
        self.lblInfo.setObjectName("slotInfo")
        col.addStretch()
        col.addWidget(self.lblName)
        col.addWidget(self.lblInfo)
        col.addStretch()
        lay.addLayout(col, 1)

        self._apply_style()

    def set_champion(self, champ: Champion | None):
        self._champ = champ
        if champ is None:
            self.lblName.setText("—")
            self.lblInfo.setText("")
            self.lblIcon.clear()
        else:
            self.lblName.setText(champ.name)
            self.lblInfo.setText(
                f"{role_display(champ.role)} · "
                f"{damage_class_display(champ.damage_class)} · {champ.tier}")
            pix = load_pixmap(champ.icon_path, 52)
            if pix:
                self.lblIcon.setPixmap(pix)
            else:
                self.lblIcon.setText("?")
        self._apply_style()

    def set_active(self, active: bool):
        if active != self._active:
            self._active = active
            self._apply_style()

    def _apply_style(self):
        side_color = SIDE_COLORS[self._side]
        if self._active:
            bg, border = "#1A2638", f"2px solid {GOLD}"
        elif self._champ is not None:
            bg, border = "#0D1626", f"1px solid {side_color}"
        else:
            bg, border = "#0A0F1C", "1px dashed #2A3A50"
        name_color = "#E8D5A3" if self._champ is not None else "#3A4A5E"
        self.setStyleSheet(f"""
            QFrame#pickSlot {{
                background-color: {bg}; border: {border}; border-radius: 6px;
            }}
            QLabel {{ background: transparent; border: none; }}
            QLabel#slotOrder {{ color: {side_color}; font-weight: bold; font-size: 14px; }}
            QLabel#slotName {{ color: {name_color}; font-weight: bold; font-size: 14px; }}
            QLabel#slotInfo {{ color: #8A9AB0; font-size: 11px; }}
            QLabel#slotIcon {{ background-color: #0A0E1A; border: 1px solid #1E2A3A; color: #3A4A5E; }}
        """)


# ── Вкладка драфта ────────────────────────────────────────────────────────────

class DraftTab(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._presets: list[Preset] = []
        self._picks: list[tuple[str, Champion]] = []   # (сторона, чемпион) по порядку
        self._pool_champs: list[Champion] = []         # чемпионы в текущем списке пула

        self._build_ui()
        self.retranslate_ui()
        lang_manager.add_listener(self.retranslate_ui)

    # ── Построение интерфейса ────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # Верхняя панель: пресеты сторон, выбор союзников, кнопки
        controls = QHBoxLayout()
        controls.setSpacing(8)

        self.lblBlue = QLabel()
        self.lblBlue.setStyleSheet(f"color: {SIDE_COLORS[BLUE]}; font-weight: bold;")
        self.comboBlue = QComboBox()
        self.comboBlue.setMinimumWidth(150)
        self.comboBlue.currentIndexChanged.connect(self._on_pool_changed)

        self.lblRed = QLabel()
        self.lblRed.setStyleSheet(f"color: {SIDE_COLORS[RED]}; font-weight: bold;")
        self.comboRed = QComboBox()
        self.comboRed.setMinimumWidth(150)
        self.comboRed.currentIndexChanged.connect(self._on_pool_changed)

        self.lblAllies = QLabel()
        self.radioBlue = QRadioButton()
        self.radioRed = QRadioButton()
        self.radioBlue.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.radioBlue)
        group.addButton(self.radioRed)
        self.radioBlue.toggled.connect(self._refresh_all)

        self.btnUndo = QPushButton()
        self.btnUndo.clicked.connect(self._undo)
        self.btnReset = QPushButton()
        self.btnReset.setObjectName("btnDanger")
        self.btnReset.clicked.connect(self._reset)

        controls.addWidget(self.lblBlue)
        controls.addWidget(self.comboBlue)
        controls.addSpacing(10)
        controls.addWidget(self.lblRed)
        controls.addWidget(self.comboRed)
        controls.addSpacing(16)
        controls.addWidget(self.lblAllies)
        controls.addWidget(self.radioBlue)
        controls.addWidget(self.radioRed)
        controls.addStretch()
        controls.addWidget(self.btnUndo)
        controls.addWidget(self.btnReset)
        root.addLayout(controls)

        # Баннер текущего хода
        self.lblBanner = QLabel()
        self.lblBanner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblBanner.setFixedHeight(34)
        root.addWidget(self.lblBanner)

        # Полоса порядка ходов
        strip = QHBoxLayout()
        strip.setSpacing(4)
        strip.addStretch()
        self._stripLabels: list[QLabel] = []
        for i, side in enumerate(DRAFT_ORDER):
            lbl = QLabel(str(i + 1))
            lbl.setFixedSize(32, 24)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._stripLabels.append(lbl)
            strip.addWidget(lbl)
            if i + 1 < len(DRAFT_ORDER) and DRAFT_ORDER[i + 1] != side:
                strip.addSpacing(12)
        strip.addStretch()
        root.addLayout(strip)

        # Основная область: синие | центр | красные
        body = QHBoxLayout()
        body.setSpacing(12)

        self._slots: dict[str, list[PickSlot]] = {BLUE: [], RED: []}
        body.addLayout(self._build_side_column(BLUE))
        body.addLayout(self._build_center(), 1)
        body.addLayout(self._build_side_column(RED))
        root.addLayout(body, 1)

    def _build_side_column(self, side: str) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(6)

        title = QLabel()
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"color: {SIDE_COLORS[side]}; font-weight: bold; font-size: 13px; "
            f"letter-spacing: 1px; border-bottom: 2px solid {SIDE_COLORS[side]}; padding-bottom: 4px;")
        if side == BLUE:
            self.lblBlueTitle = title
        else:
            self.lblRedTitle = title
        col.addWidget(title)

        orders = [i + 1 for i, s in enumerate(DRAFT_ORDER) if s == side]
        for order in orders:
            slot = PickSlot(side, order)
            slot.setMinimumWidth(250)
            self._slots[side].append(slot)
            col.addWidget(slot)
        col.addStretch()
        return col

    def _build_center(self) -> QVBoxLayout:
        center = QVBoxLayout()
        center.setSpacing(8)

        # Панель подсказок
        self.hintsFrame = QFrame()
        self.hintsFrame.setObjectName("hintsFrame")
        self.hintsFrame.setStyleSheet(
            "QFrame#hintsFrame { background-color: #0D1626; border: 1px solid #1E2A3A; border-radius: 6px; }"
            "QFrame#hintsFrame QLabel { background: transparent; border: none; }")
        hl = QVBoxLayout(self.hintsFrame)
        hl.setContentsMargins(10, 8, 10, 8)
        hl.setSpacing(6)

        self.lblHintsTitle = QLabel()
        self.lblHintsTitle.setStyleSheet(f"color: {GOLD}; font-weight: bold; font-size: 12px;")
        hl.addWidget(self.lblHintsTitle)

        grid = QGridLayout()
        grid.setSpacing(6)
        self._needChips: dict[str, QLabel] = {}
        for i, need in enumerate(NEEDS):
            chip = QLabel()
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chip.setMinimumHeight(28)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._needChips[need] = chip
            grid.addWidget(chip, i // 3, i % 3)
        hl.addLayout(grid)

        self.lblMissing = QLabel()
        self.lblMissing.setWordWrap(True)
        self.lblMissing.setStyleSheet("font-size: 12px; font-weight: bold;")
        hl.addWidget(self.lblMissing)

        self.lblPicksLeft = QLabel()
        self.lblPicksLeft.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        hl.addWidget(self.lblPicksLeft)

        self.lblWarning = QLabel()
        self.lblWarning.setWordWrap(True)
        self.lblWarning.setStyleSheet("color: #E67E22; font-size: 11px;")
        hl.addWidget(self.lblWarning)
        center.addWidget(self.hintsFrame)

        # Пул чемпионов
        self.lblPoolTitle = QLabel()
        self.lblPoolTitle.setObjectName("sectionTitle")
        center.addWidget(self.lblPoolTitle)

        filters = QHBoxLayout()
        self.editSearch = QLineEdit()
        self.editSearch.textChanged.connect(self._refresh_pool)
        self.comboPosition = QComboBox()
        self.comboPosition.setMinimumWidth(120)
        self.comboPosition.currentIndexChanged.connect(self._refresh_pool)
        filters.addWidget(self.editSearch, 1)
        filters.addWidget(self.comboPosition)
        center.addLayout(filters)

        self.listPool = QListWidget()
        self.listPool.setObjectName("presetList")
        self.listPool.setIconSize(QSize(44, 44))
        self.listPool.itemDoubleClicked.connect(self._on_pool_double_click)
        center.addWidget(self.listPool, 1)

        self.btnPick = QPushButton()
        self.btnPick.setObjectName("btnSuccess")
        self.btnPick.clicked.connect(self._pick_selected)
        center.addWidget(self.btnPick)
        return center

    # ── Перевод ──────────────────────────────────────────────────────────────

    def retranslate_ui(self):
        self.lblBlue.setText(f"🔵 {tr('draft_side_blue')}")
        self.lblRed.setText(f"🔴 {tr('draft_side_red')}")
        self.lblBlueTitle.setText(tr("draft_side_blue").upper())
        self.lblRedTitle.setText(tr("draft_side_red").upper())
        self.lblAllies.setText(tr("draft_allies_label"))
        self.radioBlue.setText(tr("draft_side_blue_short"))
        self.radioRed.setText(tr("draft_side_red_short"))
        self.btnUndo.setText(tr("btn_draft_undo"))
        self.btnReset.setText(tr("btn_draft_reset"))
        self.btnPick.setText(tr("btn_draft_pick"))
        self.editSearch.setPlaceholderText(tr("draft_search_ph"))

        # Фильтр по позиции пересобираем с сохранением выбора
        current = self.comboPosition.currentData() or ""
        self.comboPosition.blockSignals(True)
        self.comboPosition.clear()
        self.comboPosition.addItem(tr("draft_all_positions"), "")
        for role in ROLES:
            self.comboPosition.addItem(role_display(role), role)
        idx = self.comboPosition.findData(current)
        self.comboPosition.setCurrentIndex(idx if idx >= 0 else 0)
        self.comboPosition.blockSignals(False)

        self._refresh_all()

    # ── Данные ───────────────────────────────────────────────────────────────

    def set_presets(self, presets: list[Preset]):
        """Вызывается главным окном при любом изменении списка пресетов.
        Выбор сторон сохраняется по имени пресета."""
        blue_name = self.comboBlue.currentData()
        red_name = self.comboRed.currentData()
        self._presets = list(presets)
        self._fill_combo(self.comboBlue, blue_name, "Наша команда")
        self._fill_combo(self.comboRed, red_name, "Противники")
        self._refresh_all()

    def refresh(self):
        """Перечитать пулы (например, после правок чемпионов на другой вкладке)."""
        self._refresh_all()

    def _fill_combo(self, combo: QComboBox, selected: str | None, default_type: str):
        combo.blockSignals(True)
        combo.clear()
        for preset in self._presets:
            combo.addItem(preset.name, preset.name)
        idx = combo.findData(selected) if selected else -1
        if idx < 0:
            idx = next((i for i, p in enumerate(self._presets)
                        if p.team_type == default_type), 0)
        if combo.count():
            combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def _preset_by_name(self, name: str | None) -> Preset | None:
        return next((p for p in self._presets if p.name == name), None)

    def _pool_preset(self, side: str) -> Preset | None:
        combo = self.comboBlue if side == BLUE else self.comboRed
        return self._preset_by_name(combo.currentData())

    # ── Состояние драфта ─────────────────────────────────────────────────────

    def _ally_side(self) -> str:
        return BLUE if self.radioBlue.isChecked() else RED

    def _step(self) -> int:
        return len(self._picks)

    def _finished(self) -> bool:
        return self._step() >= len(DRAFT_ORDER)

    def _current_side(self) -> str | None:
        return None if self._finished() else DRAFT_ORDER[self._step()]

    def _team(self, side: str) -> list[Champion]:
        return [champ for s, champ in self._picks if s == side]

    # ── Обновление экрана ────────────────────────────────────────────────────

    def _refresh_all(self, *_):
        self._refresh_slots()
        self._refresh_strip()
        self._refresh_banner()
        self._refresh_hints()
        self._refresh_pool()
        self.btnUndo.setEnabled(bool(self._picks))
        self.btnReset.setEnabled(bool(self._picks))

    def _on_pool_changed(self, *_):
        self._refresh_pool()

    def _refresh_slots(self):
        current = self._current_side()
        for side in (BLUE, RED):
            team = self._team(side)
            for i, slot in enumerate(self._slots[side]):
                slot.set_champion(team[i] if i < len(team) else None)
                slot.set_active(current == side and i == len(team))

    def _refresh_strip(self):
        step = self._step()
        for i, lbl in enumerate(self._stripLabels):
            color = SIDE_COLORS[DRAFT_ORDER[i]]
            if i < step:
                style = f"background-color: {color}; color: #fff; border: 1px solid {color};"
            elif i == step:
                style = f"background-color: #1A2638; color: {GOLD}; border: 2px solid {GOLD};"
            else:
                style = f"background-color: #0A0F1C; color: {color}; border: 1px solid #2A3A50;"
            lbl.setStyleSheet(f"QLabel {{ {style} border-radius: 4px; font-weight: bold; font-size: 11px; }}")

    def _refresh_banner(self):
        if self._finished():
            text, color = tr("draft_finished"), GOLD
        else:
            side = DRAFT_ORDER[self._step()]
            tag = tr("draft_tag_ally" if side == self._ally_side() else "draft_tag_enemy")
            text = (f"{tr('draft_turn', n=self._step() + 1, total=len(DRAFT_ORDER))}"
                    f"  ·  {side_name(side)}  ·  {tag}")
            color = SIDE_COLORS[side]
        self.lblBanner.setText(text)
        self.lblBanner.setStyleSheet(
            f"QLabel {{ color: {color}; font-size: 15px; font-weight: bold; "
            f"background-color: #0D1626; border: 1px solid {color}; border-radius: 6px; }}")

    def _refresh_hints(self):
        ally = self._ally_side()
        team = self._team(ally)
        coverage = team_coverage(team)
        missing = missing_needs(team)

        self.lblHintsTitle.setText(tr("draft_hints_title", side=side_name(ally)))

        for need, chip in self._needChips.items():
            count = coverage[need]
            label = tr(NEED_TR_KEYS[need])
            if count:
                text = f"✔ {label}" + (f" ×{count}" if count > 1 else "")
                color = GOOD
            else:
                text, color = f"✘ {label}", BAD
            chip.setText(text)
            chip.setStyleSheet(
                f"QLabel {{ background-color: #000000; color: {color}; border: 1px solid {color}; "
                f"border-radius: 10px; font-weight: bold; font-size: 12px; padding: 2px 8px; }}")

        if missing:
            names = ", ".join(tr(NEED_TR_KEYS[n]) for n in missing)
            self.lblMissing.setText(tr("draft_missing", list=names))
            self.lblMissing.setStyleSheet(f"color: {BAD}; font-size: 12px; font-weight: bold;")
        else:
            self.lblMissing.setText(tr("draft_all_covered"))
            self.lblMissing.setStyleSheet(f"color: {GOOD}; font-size: 12px; font-weight: bold;")

        picks_left = sum(1 for s in DRAFT_ORDER[self._step():] if s == ally)
        self.lblPicksLeft.setText(tr("draft_picks_left", n=picks_left))
        warn = bool(missing) and 0 < picks_left < len(missing)
        self.lblWarning.setText(tr("draft_too_many_needs") if warn else "")
        self.lblWarning.setVisible(warn)

    def _refresh_pool(self, *_):
        self.listPool.clear()
        self._pool_champs = []
        side = self._current_side()
        preset = self._pool_preset(side) if side else None

        if side is None or preset is None:
            self.lblPoolTitle.setText(tr("draft_pool_none") if side else tr("draft_finished"))
            self.listPool.setEnabled(False)
            self.btnPick.setEnabled(False)
            return

        self.lblPoolTitle.setText(
            f"{tr('draft_pool_title', name=preset.name)}  ·  {side_name(side)}")

        picked = {c.name.lower() for _, c in self._picks}
        search = self.editSearch.text().strip().lower()
        position = self.comboPosition.currentData() or ""

        # Подсказки действуют только в ход союзников
        ally_turn = side == self._ally_side()
        missing = missing_needs(self._team(side)) if ally_turn else []

        champs = [
            c for c in preset.champions
            if c.name.lower() not in picked
            and (not search or search in c.name.lower())
            and (not position or c.role == position)
        ]
        champs.sort(key=lambda c: (
            -len(covers_missing(c, missing)),
            TIER_ORDER.get(c.tier, 99),
            c.sort_key(),
        ))

        self.listPool.setEnabled(True)
        for champ in champs:
            covered = covers_missing(champ, missing)
            lines = [
                f"{champ.name}   [{champ.tier}]",
                f"{role_display(champ.role)} · {damage_class_display(champ.damage_class)}"
                + (f" · {champ.damage_type}" if champ.damage_type else ""),
            ]
            if covered:
                names = ", ".join(tr(NEED_TR_KEYS[n]) for n in covered)
                lines.append(tr("draft_recommended", list=names))

            item = QListWidgetItem("\n".join(lines))
            pix = load_pixmap(champ.icon_path, 44)
            if pix:
                item.setIcon(QIcon(pix))
            if covered:
                item.setForeground(QColor(GOOD))
            item.setData(Qt.ItemDataRole.UserRole, len(self._pool_champs))
            self._pool_champs.append(champ)
            self.listPool.addItem(item)

        if not champs:
            empty = QListWidgetItem(tr("draft_pool_empty"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.listPool.addItem(empty)
        else:
            self.listPool.setCurrentRow(0)
        self.btnPick.setEnabled(bool(champs))

    # ── Действия ─────────────────────────────────────────────────────────────

    def _on_pool_double_click(self, item: QListWidgetItem):
        self.listPool.setCurrentItem(item)
        self._pick_selected()

    def _pick_selected(self):
        side = self._current_side()
        item = self.listPool.currentItem()
        if side is None or item is None:
            return
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None or not (0 <= index < len(self._pool_champs)):
            return
        self._picks.append((side, self._pool_champs[index]))
        self._refresh_all()

    def _undo(self):
        if self._picks:
            self._picks.pop()
            self._refresh_all()

    def _reset(self):
        if not self._picks:
            return
        reply = QMessageBox.question(
            self, tr("btn_draft_reset"), tr("draft_reset_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self._picks.clear()
            self._refresh_all()
