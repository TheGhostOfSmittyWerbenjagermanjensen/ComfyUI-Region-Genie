"""Round 104: Save Image's "Show in File Explorer" (reveal.py). What can be checked without a desktop: which files
the route may name (only ones inside the output folder), which Explorer window is taken for a folder (by its title),
and that the test switch RG_TEST_REVEAL tells the paths instead of opening anything."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
from stubs import check, fails  # noqa: E402,F401

from rgpack import reveal as rv  # noqa: E402

root = os.path.abspath(tempfile.mkdtemp(prefix="rg_reveal_"))
out = os.path.join(root, "output")
os.makedirs(os.path.join(out, "sub", "deep"))
os.makedirs(os.path.join(root, "elsewhere"))
for rel in ("a_00001_.png", "a_00002_.png", "sub/b_00001_.webp", "sub/b_00002_.webp", "sub/deep/c.png", "../elsewhere/secret.txt"):
    with open(os.path.join(out, rel), "w") as f:
        f.write("x")


def bad(files):
    try:
        rv.output_paths(files, out)
    except ValueError:
        return True
    return False


# ---------------------------------------------------------------- which files may be named
check("a file of the output folder", rv.output_paths([{"filename": "a_00001_.png", "subfolder": ""}], out) == [os.path.join(out, "a_00001_.png")])
check("a batch in a subfolder: every file, in order",
      rv.output_paths([{"filename": "b_00001_.webp", "subfolder": "sub"}, {"filename": "b_00002_.webp", "subfolder": "sub"}], out)
      == [os.path.join(out, "sub", "b_00001_.webp"), os.path.join(out, "sub", "b_00002_.webp")])
check("files of another folder than the first one's are left out (one folder is shown)",
      rv.output_paths([{"filename": "a_00001_.png", "subfolder": ""}, {"filename": "b_00001_.webp", "subfolder": "sub"}], out) == [os.path.join(out, "a_00001_.png")])
check("a subfolder that leaves the output folder is refused", bad([{"filename": "secret.txt", "subfolder": "../elsewhere"}]))
check("a file name with a folder in it is refused", bad([{"filename": "../elsewhere/secret.txt", "subfolder": ""}]) and bad([{"filename": "sub/b_00001_.webp", "subfolder": ""}]))
check("an absolute path is refused", bad([{"filename": "secret.txt", "subfolder": os.path.join(root, "elsewhere")}]))
check("the output folder itself, an empty name, no list: refused", bad([{"filename": "..", "subfolder": "sub"}]) and bad([{"filename": "", "subfolder": ""}]) and bad([]) and bad(None))
if hasattr(os, "symlink"):
    try:
        os.symlink(os.path.join(root, "elsewhere"), os.path.join(out, "link"))
        check("a folder inside the output folder that is a link to another place is allowed (pictures kept on another drive)",
              rv.output_paths([{"filename": "secret.txt", "subfolder": "link"}], out) == [os.path.join(out, "link", "secret.txt")])
    except OSError:
        pass

# ---------------------------------------------------------------- the test switch, and files that are gone
hook = os.path.join(root, "told.txt")
os.environ["RG_TEST_REVEAL"] = hook
paths = rv.output_paths([{"filename": "b_00001_.webp", "subfolder": "sub"}, {"filename": "b_00002_.webp", "subfolder": "sub"}], out)
check("with RG_TEST_REVEAL set nothing is opened: the paths are told, on one line", rv.reveal(paths) == {"selected": True}
      and open(hook).read() == "\t".join(paths) + "\n")
gone = os.path.join(out, "sub", "gone.png")
check("a file that is gone is left out; the others are shown", rv.reveal([gone, paths[0]]) == {"selected": True} and open(hook).read().splitlines()[-1] == paths[0])
try:
    rv.reveal([gone])
    said = ""
except ValueError as e:
    said = str(e)
check(f"only files that are gone: said so ({said})", said == "That file is not there any more.")
del os.environ["RG_TEST_REVEAL"]

# ---------------------------------------------------------------- which Explorer window shows the folder (by its title)
W = rv.explorer_window
names = {r"c:\comfyui\output\regiongenie", "regiongenie"}
check("the folder's name alone", W([(1, "Downloads"), (2, "RegionGenie")], names) == 2)
check("the name, a dash and the program, in any language and with any dash", W([(1, "Pictures - File Explorer"), (2, "RegionGenie – Explorador de archivos")], names) == 2)
check("the folder's path as the title", W([(1, "Other"), (2, r"C:\ComfyUI\output\RegionGenie")], names) == 2)
check("the name and more tabs", W([(1, "Other"), (2, "RegionGenie and 2 more tabs - File Explorer")], names) == 2)
check("marks that cannot be seen in a title are passed over", W([(1, "Other"), (2, "\u200eRegionGenie\u200f - File Explorer")], names) == 2)
check("the exact name wins over a longer title that starts like it", W([(1, "RegionGenie old - File Explorer"), (2, "RegionGenie")], names) == 2)
check("a folder whose name only starts the same is not taken", W([(1, "RegionGenie2"), (3, "Other")], names) is None)
check("no title fits: the only window there is will do; of several, none", W([(7, "Something")], names) == 7 and W([(7, "Something"), (8, "Else")], names) is None)
check("no window at all", W([], names) is None)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
