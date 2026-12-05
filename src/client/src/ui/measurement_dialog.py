from typing import Dict, List, Optional, Tuple
from PySide6.QtCore import Signal
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from src.core.models import (
    MeasurementConfig,
    MeasurementDefinition,
    ParameterSpec,
    ParamValue,
)

INVALID_STYLE = (
    "border: 1.5px solid #dc3545; background-color: #fff5f5; border-radius: 3px;"
)


class ValidatedSpinBox(QSpinBox):
  """QSpinBox that preserves out-of-range text instead of silently reverting it."""

  raw_input_changed = Signal()

  def __init__(self, allowed_min: int, allowed_max: int, parent: QWidget | None = None):
    super().__init__(parent)
    self.allowed_min = allowed_min
    self.allowed_max = allowed_max
    self.setRange(-1_000_000_000, 1_000_000_000)
    self.lineEdit().textChanged.connect(lambda _: self.raw_input_changed.emit())

  def stepBy(self, steps: int):
    raw = self.lineEdit().text().strip()
    try:
      current = int(raw)
    except ValueError:
      current = self.allowed_min
    new_val = max(self.allowed_min, min(self.allowed_max, current + steps * self.singleStep()))
    self.setValue(new_val)

  def fixup(self, input_str: str) -> str:
    # Do not overwrite user input on focus-out / Enter; explicit validation handles it.
    return input_str

  def validate_input(self) -> Tuple[bool, Optional[int], str]:
    raw = self.lineEdit().text().strip()
    if not raw:
      return False, None, f"value is empty (allowed: {self.allowed_min} – {self.allowed_max})."
    try:
      val = int(raw)
    except ValueError:
      return (
          False,
          None,
          f"'{raw}' is not a valid integer (allowed: {self.allowed_min} – {self.allowed_max}).",
      )
    if not (self.allowed_min <= val <= self.allowed_max):
      return (
          False,
          None,
          f"value {val} is out of range [{self.allowed_min} – {self.allowed_max}].",
      )
    return True, val, ""


class ValidatedDoubleSpinBox(QDoubleSpinBox):
  """QDoubleSpinBox that preserves out-of-range text instead of silently reverting it."""

  raw_input_changed = Signal()

  def __init__(
      self,
      allowed_min: float,
      allowed_max: float,
      decimals: int = 3,
      parent: QWidget | None = None,
  ):
    super().__init__(parent)
    self.allowed_min = allowed_min
    self.allowed_max = allowed_max
    self.setDecimals(decimals)
    self.setRange(-1e9, 1e9)
    self.lineEdit().textChanged.connect(lambda _: self.raw_input_changed.emit())

  def validate(self, input_str: str, pos: int):
    # Allow both '.' and ',' while typing so decimal input isn't blocked or mangled.
    stripped = input_str.strip()
    if stripped in ("", "-", "+", ".", ",", "-.", "-,", "+.", "+,"):
      return QValidator.State.Intermediate, input_str, pos
    normalized = stripped.replace(",", ".")
    try:
      float(normalized)
      return QValidator.State.Acceptable, input_str, pos
    except ValueError:
      return QValidator.State.Invalid, input_str, pos

  def stepBy(self, steps: int):
    raw = self.lineEdit().text().strip().replace(",", ".")
    try:
      current = float(raw)
    except ValueError:
      current = self.allowed_min
    new_val = max(self.allowed_min, min(self.allowed_max, current + steps * self.singleStep()))
    self.setValue(new_val)

  def fixup(self, input_str: str) -> str:
    # Do not overwrite user input on focus-out / Enter; explicit validation handles it.
    return input_str

  def validate_input(self) -> Tuple[bool, Optional[float], str]:
    raw = self.lineEdit().text().strip()
    if not raw:
      return False, None, f"value is empty (allowed: {self.allowed_min} – {self.allowed_max})."
    normalized = raw.replace(",", ".")
    try:
      val = float(normalized)
    except ValueError:
      return (
          False,
          None,
          f"'{raw}' is not a valid number (allowed: {self.allowed_min} – {self.allowed_max}).",
      )
    if not (self.allowed_min <= val <= self.allowed_max):
      return (
          False,
          None,
          f"value {val} is out of range [{self.allowed_min} – {self.allowed_max}].",
      )
    return True, round(val, self.decimals()), ""


class MeasurementDialog(QDialog):
  """Modal dialog to select a measurement script and validated parameter values."""

  def __init__(
      self,
      waypoint_id: int,
      definitions: List[MeasurementDefinition],
      current: Optional[MeasurementConfig] = None,
      parent: QWidget | None = None,
  ):
    super().__init__(parent)
    self.setWindowTitle(f"Waypoint #{waypoint_id} — Measurement")
    self.setMinimumWidth(380)

    self._definitions = definitions
    self._current = current
    self._param_widgets: Dict[str, ValidatedSpinBox | ValidatedDoubleSpinBox] = {}
    self._validated_params: Dict[str, ParamValue] = {}

    self._setup_ui()

  @staticmethod
  def _infer_decimals(spec: ParameterSpec) -> int:
    decimals = 3
    for v in (spec.min_val, spec.default_val, spec.max_val):
      s = f"{float(v):.6f}".rstrip("0").rstrip(".")
      if "." in s:
        decimals = max(decimals, len(s.split(".")[1]))
    return min(decimals, 6)

  def _setup_ui(self):
    layout = QVBoxLayout(self)
    layout.setSpacing(12)

    layout.addWidget(QLabel("Select measurement to execute at this waypoint:"))

    self.combo = QComboBox()
    self.combo.addItem("None (Wait only)", None)
    selected_idx = 0
    for idx, defn in enumerate(self._definitions, start=1):
      self.combo.addItem(f"{defn.name} ({defn.id})", defn)
      if self._current is not None and defn.id == self._current.id:
        selected_idx = idx
    layout.addWidget(self.combo)

    self.params_group = QGroupBox("Parameters")
    self.params_layout = QFormLayout(self.params_group)
    layout.addWidget(self.params_group)

    self.validation_label = QLabel("")
    self.validation_label.setWordWrap(True)
    self.validation_label.setStyleSheet("color: #dc3545; font-size: 12px; font-weight: 500;")
    self.validation_label.setVisible(False)
    layout.addWidget(self.validation_label)

    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(self._on_accept)
    buttons.rejected.connect(self.reject)
    layout.addWidget(buttons)

    self.combo.currentIndexChanged.connect(self._rebuild_parameters)
    self.combo.setCurrentIndex(selected_idx)
    self._rebuild_parameters()

  def _rebuild_parameters(self):
    while self.params_layout.rowCount() > 0:
      self.params_layout.removeRow(0)
    self._param_widgets.clear()
    self._validated_params.clear()
    self.validation_label.setVisible(False)
    self.validation_label.setText("")

    defn: Optional[MeasurementDefinition] = self.combo.currentData()
    if defn is None or not defn.parameters:
      self.params_group.setVisible(False)
      self.adjustSize()
      return

    self.params_group.setVisible(True)
    saved_params = (
        self._current.parameters
        if self._current is not None and self._current.id == defn.id
        else {}
    )

    for p_name, spec in defn.parameters.items():
      initial_val = saved_params.get(p_name, spec.default_val)
      if spec.is_int:
        widget = ValidatedSpinBox(int(spec.min_val), int(spec.max_val))
        widget.setValue(int(initial_val))
      else:
        decimals = self._infer_decimals(spec)
        widget = ValidatedDoubleSpinBox(
            float(spec.min_val), float(spec.max_val), decimals=decimals
        )
        widget.setValue(float(initial_val))

      widget.raw_input_changed.connect(self._on_live_validate)
      label = f"{p_name} [{spec.min_val}–{spec.max_val}]:"
      self.params_layout.addRow(label, widget)
      self._param_widgets[p_name] = widget

    self._on_live_validate()
    self.adjustSize()

  def _on_live_validate(self):
    errors: List[str] = []
    for p_name, widget in self._param_widgets.items():
      ok, _, err_msg = widget.validate_input()
      if ok:
        widget.setStyleSheet("")
      else:
        widget.setStyleSheet(INVALID_STYLE)
        errors.append(f"• {p_name}: {err_msg}")

    if errors:
      self.validation_label.setText("\n".join(errors))
      self.validation_label.setVisible(True)
    else:
      self.validation_label.setText("")
      self.validation_label.setVisible(False)

  def _on_accept(self):
    defn: Optional[MeasurementDefinition] = self.combo.currentData()
    if defn is None:
      self._validated_params = {}
      self.accept()
      return

    parsed: Dict[str, ParamValue] = {}
    errors: List[str] = []
    first_invalid_widget: Optional[ValidatedSpinBox | ValidatedDoubleSpinBox] = None

    for p_name, widget in self._param_widgets.items():
      ok, val, err_msg = widget.validate_input()
      if ok and val is not None:
        widget.setStyleSheet("")
        parsed[p_name] = val
      else:
        widget.setStyleSheet(INVALID_STYLE)
        errors.append(f"• {p_name}: {err_msg}")
        if first_invalid_widget is None:
          first_invalid_widget = widget

    if errors:
      msg = "\n".join(errors)
      self.validation_label.setText(msg)
      self.validation_label.setVisible(True)
      if first_invalid_widget is not None:
        first_invalid_widget.setFocus()
        first_invalid_widget.lineEdit().selectAll()
      QMessageBox.warning(
          self,
          "Invalid Parameter Value",
          f"Cannot save measurement parameters:\n\n{msg}",
      )
      return

    self._validated_params = parsed
    self.accept()

  def get_measurement(self) -> Optional[MeasurementConfig]:
    defn: Optional[MeasurementDefinition] = self.combo.currentData()
    if defn is None:
      return None

    return MeasurementConfig(
        id=defn.id,
        name=defn.name,
        parameters=dict(self._validated_params),
    )