"""Start here:  python main.py"""
import os
import tkinter as tk

from launcher import LauncherApp
from models import DataManager


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    root = tk.Tk()
    LauncherApp(root, DataManager(base_dir))
    root.mainloop()


if __name__ == "__main__":
    main()
