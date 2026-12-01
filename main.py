import tkinter as tk
from tkinter import messagebox
from ui.main_window import MainWindow


def main():
    try:
        app = MainWindow()
        app.run()
    except Exception as e:
        print(f"Erro ao iniciar aplicação: {e}")
        root = tk._default_root
        try:
            if root is not None and root.winfo_exists():
                messagebox.showerror(
                    "Erro",
                    f"Erro ao iniciar FortiCore Sentinel:\n{e}",
                    parent=root,
                )
            else:
                messagebox.showerror(
                    "Erro", f"Erro ao iniciar FortiCore Sentinel:\n{e}"
                )
        finally:
            if root is not None and root.winfo_exists():
                root.destroy()


if __name__ == "__main__":
    main()
