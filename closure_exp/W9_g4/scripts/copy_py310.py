# -*- coding: utf-8 -*-
"""Copy CPython 3.10 tree to an ASCII path (robocopy/cmd mangle the GBK source)."""
import os, shutil, sys

src = r"D:\新建文件夹 (3)"
dst = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\py310"
SKIP_DIRS = {"Doc", "tcl", "Tools", "include", "libs", "share", "idlelib",
             "test", "pydoc_data", "tkinter", "turtledemo", "__pycache__"}
SKIP_FILES = {"NEWS.txt", "LICENSE.txt"}

def ignore(dirpath, names):
    return [n for n in names if n in SKIP_DIRS or n in SKIP_FILES]

os.makedirs(dst, exist_ok=True)
shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
print("copy done", dst)
for n in os.listdir(dst):
    print(" ", n)
