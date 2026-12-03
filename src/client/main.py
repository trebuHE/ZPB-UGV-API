import sys
from PySide6.QtWidgets import QApplication
from src.services.config import load_config
from src.ui.main_window import MainWindow

def main():
  app = QApplication(sys.argv)
  window = MainWindow(load_config())
  window.show()
  sys.exit(app.exec())


if __name__ == "__main__":
  main()