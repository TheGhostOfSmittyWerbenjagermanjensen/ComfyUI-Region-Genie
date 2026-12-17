"""Show saved files in the computer's file manager, selected (round 104): File Explorer, Finder, or the one a Linux
desktop uses. Save Image (Region Genie) has a button for it.

The way of doing it is the owner's own, from Datasetup (github.com/TheGhostOfSmittyWerbenjagermanjensen/Datasetup,
`datasetup_server.py`: _explorer_window, _windows_to_front, _reveal_windows, reveal), brought over with one
addition: several files of one folder can be selected together (a batch).

Only this server can start a file manager, and it opens on the computer the server runs on. So the route answers only
a browser on this computer, and only for files inside ComfyUI's output folder.

RG_TEST_REVEAL=<file> (the tests): the paths are written to that file and nothing is opened.
"""
import asyncio
import logging
import os
import shutil
import subprocess
import sys
import time
import unicodedata
from urllib.parse import quote

LOG = "[Region Genie]"
LOCAL = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def explorer_window(found, names):
    """Which of Explorer's windows [(window, title)] shows the folder called one of `names` (its path and its own
    name, in small letters). A title is the folder's name or path, alone or followed by more: " - File Explorer",
    "and 2 more tabs", in whatever language and with whatever dash. Marks that cannot be seen are passed over. The
    closer fit wins; the only window there is will do when no title fits."""
    def plain(text):
        return "".join(c for c in text if unicodedata.category(c) != "Cf").strip().lower()
    titles = [(window, plain(title)) for window, title in found]
    for fits in (lambda t, n: t == n,                                                  # the name alone
                 lambda t, n: t.startswith(n) and t[len(n):].lstrip()[:1] in "-\u2013\u2014|:",  # the name, a dash, the program
                 lambda t, n: t.startswith(n + " ")):                                  # the name and more words
        hit = next((window for window, t in titles if any(fits(t, n) for n in names if len(t) > len(n) or t == n)), None)
        if hit is not None:
            return hit
    return found[0][0] if len(found) == 1 else None


def _windows_to_front(folder):
    """Bring the Explorer window that shows `folder` in front of the browser. Windows lets only the program in
    front do that, so a window asked for by this server merely flashes in the taskbar. Joining this thread's input
    to that of the window in front, for the one call, is the accepted way round it. Whatever fails here is left
    alone: the files are shown either way."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        each_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes, user32.EnumWindows.restype = [each_type, wintypes.LPARAM], wintypes.BOOL
        user32.IsWindowVisible.argtypes, user32.IsWindowVisible.restype = [wintypes.HWND], wintypes.BOOL
        user32.IsIconic.argtypes, user32.IsIconic.restype = [wintypes.HWND], wintypes.BOOL
        user32.GetClassNameW.argtypes, user32.GetClassNameW.restype = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int
        user32.GetWindowTextW.argtypes, user32.GetWindowTextW.restype = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int
        user32.ShowWindow.argtypes, user32.ShowWindow.restype = [wintypes.HWND, ctypes.c_int], wintypes.BOOL
        user32.GetForegroundWindow.argtypes, user32.GetForegroundWindow.restype = [], wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.AttachThreadInput.argtypes, user32.AttachThreadInput.restype = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL], wintypes.BOOL
        user32.BringWindowToTop.argtypes, user32.BringWindowToTop.restype = [wintypes.HWND], wintypes.BOOL
        user32.SetForegroundWindow.argtypes, user32.SetForegroundWindow.restype = [wintypes.HWND], wintypes.BOOL
        kernel32.GetCurrentThreadId.argtypes, kernel32.GetCurrentThreadId.restype = [], wintypes.DWORD
        folder = folder.rstrip("\\/")
        names = {folder.lower(), os.path.basename(folder).lower()}      # Explorer's title is the folder's name, or its path

        def explorers():                                                # Explorer's folder windows, the one in front first
            found = []

            def each(window, _):
                if user32.IsWindowVisible(window):
                    kind = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(window, kind, 64)
                    if kind.value == "CabinetWClass":
                        title = ctypes.create_unicode_buffer(600)
                        user32.GetWindowTextW(window, title, 600)
                        found.append((window, title.value))
                return True
            user32.EnumWindows(each_type(each), 0)
            return found
        window, found = None, []
        for _ in range(15):                                             # a new window takes a moment to appear
            found = explorers()
            window = explorer_window(found, names)
            if window is not None:
                break
            time.sleep(0.1)
        if window is None:                                              # said in ComfyUI's window, to tell what to match
            logging.info(f"{LOG} show file: no Explorer window is titled like the folder; its windows: "
                         + "; ".join(repr(title) for _, title in found))
            return
        if user32.IsIconic(window):
            user32.ShowWindow(window, 9)                                # SW_RESTORE: it was minimised
        front, me = user32.GetForegroundWindow(), kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(front, None) if front else 0
        joined = bool(other and other != me and user32.AttachThreadInput(me, other, True))
        try:
            user32.BringWindowToTop(window)
            user32.SetForegroundWindow(window)
        finally:
            if joined:
                user32.AttachThreadInput(me, other, False)
    except (OSError, AttributeError, ImportError, ValueError, TypeError):
        pass


def _reveal_windows(paths):
    """Ask the Windows shell to show the files: SHOpenFolderAndSelectItems, which uses a window that already shows
    the folder and scrolls to the file, where `explorer /select` opens a new window each time and leaves the file
    out of sight. One file: its own id list, as Datasetup does. Several: the folder's id list and, for each file,
    the last part of its own (the shell's form for "these items of that folder").
    -> False when the shell could not be asked, and the caller falls back on the command."""
    try:
        import ctypes
        from ctypes import wintypes
        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        ole32.CoInitialize.argtypes, ole32.CoInitialize.restype = [ctypes.c_void_p], ctypes.c_long
        shell32.ILCreateFromPathW.argtypes, shell32.ILCreateFromPathW.restype = [wintypes.LPCWSTR], ctypes.c_void_p
        shell32.ILFindLastID.argtypes, shell32.ILFindLastID.restype = [ctypes.c_void_p], ctypes.c_void_p
        shell32.ILFree.argtypes, shell32.ILFree.restype = [ctypes.c_void_p], None
        shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, wintypes.DWORD]
        shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long
        began = ole32.CoInitialize(None)              # below 0, COM is already set up another way on this thread
        made = []
        try:
            shown = False
            if len(paths) > 1:
                folder = shell32.ILCreateFromPathW(os.path.dirname(paths[0]))
                made.append(folder)
                items = [shell32.ILCreateFromPathW(p) for p in paths]
                made += items
                if folder and all(items):
                    last = (ctypes.c_void_p * len(items))(*[shell32.ILFindLastID(i) for i in items])
                    shown = shell32.SHOpenFolderAndSelectItems(folder, len(items), last, 0) == 0
            if not shown:                             # one file, or the shell refused the list: the first file alone
                item = shell32.ILCreateFromPathW(paths[0])
                made.append(item)
                if not item:
                    return False
                shown = shell32.SHOpenFolderAndSelectItems(item, 0, None, 0) == 0     # with no list, the path itself is selected
            if shown:
                _windows_to_front(os.path.dirname(paths[0]))
            return shown
        finally:
            for one in made:
                if one:
                    shell32.ILFree(one)
            if began >= 0:
                ole32.CoUninitialize()
    except (OSError, AttributeError, ImportError, ValueError, TypeError):
        return False


def reveal(paths):
    """Show the files `paths` (full paths, all in one folder) in this computer's file manager, selected where the
    file manager can be told to. -> {"selected": bool}; ValueError when none of them is there (any more) or no file
    manager could be started."""
    paths = [p for p in paths if os.path.isfile(p)]
    if not paths:
        raise ValueError("That file is not there any more.")
    test = os.environ.get("RG_TEST_REVEAL")                 # for the automated checks: a file that is told instead
    if test:
        with open(test, "a", encoding="utf-8") as f:
            f.write("\t".join(paths) + "\n")
        return {"selected": True}
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if sys.platform == "win32":
            if not _reveal_windows(paths):
                subprocess.Popen('explorer /select,"' + paths[0] + '"')  # Explorer's own spelling; a Windows path holds no quote
            return {"selected": True}
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", *paths], **quiet)
            return {"selected": True}
        uris = ["file://" + quote(p) for p in paths]                # the desktop's shared way to ask for files to be shown
        asks = (["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path",
                 "/org/freedesktop/FileManager1", "--method", "org.freedesktop.FileManager1.ShowItems",
                 "[" + ", ".join("'" + u.replace("'", "%27") + "'" for u in uris) + "]", ""],
                ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1", "--type=method_call",
                 "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                 "array:string:" + ",".join(u.replace(",", "%2C") for u in uris), "string:"])
        for cmd in asks:
            if shutil.which(cmd[0]):
                try:
                    if subprocess.run(cmd, timeout=10, **quiet).returncode == 0:
                        return {"selected": True}
                except subprocess.SubprocessError:
                    pass
        if shutil.which("xdg-open"):                                # no such file manager: its folder, at least
            subprocess.Popen(["xdg-open", os.path.dirname(paths[0])], **quiet)
            return {"selected": False}
    except OSError as err:
        raise ValueError(f"The file manager could not be started ({err}).")
    raise ValueError("No file manager could be started on this computer.")


def output_paths(files, out_dir):
    """The full paths of saved files [{"filename", "subfolder"}] inside ComfyUI's output folder `out_dir`, all of the
    first one's folder. Nothing outside the output folder is ever named: a path that leaves it (.., an absolute
    path) raises ValueError. Links are followed as ComfyUI follows them when it saves: an output folder, or a
    folder inside it, that is a link to another drive is how many people keep their pictures."""
    root = os.path.abspath(out_dir)
    out, folder = [], None
    for f in (files or [])[:200]:
        if not isinstance(f, dict):
            continue
        name, sub = str(f.get("filename") or ""), str(f.get("subfolder") or "")
        if not name or os.path.basename(name) != name or name in (".", ".."):
            raise ValueError("Not a file of the output folder.")
        full = os.path.abspath(os.path.join(root, sub, name))
        if os.path.commonpath([root, full]) != root or full == root:
            raise ValueError("Not a file of the output folder.")
        if folder is None:
            folder = os.path.dirname(full)
        if os.path.dirname(full) == folder:
            out.append(full)
    if not out:
        raise ValueError("No file was named.")
    return out


def _register_routes():
    try:
        from aiohttp import web
        from server import PromptServer
        import folder_paths
    except Exception:
        return
    if getattr(PromptServer, "instance", None) is None:
        return
    routes = PromptServer.instance.routes
    local = lambda request: (request.remote or "") in LOCAL           # the browser is on this computer

    @routes.get("/region_genie/reveal_info")
    async def _info(request):
        test = os.environ.get("RG_TEST_REVEAL")                       # (the tests read what was "shown" from that file)
        return web.json_response({"local": local(request), "os": sys.platform, **({"test": test} if test else {})})

    @routes.post("/region_genie/reveal")
    async def _reveal(request):
        if not local(request):
            return web.json_response({"error": "The file explorer opens on the computer ComfyUI runs on, so this works "
                                               "only from that computer."}, status=403)
        try:
            body = await request.json()
            paths = output_paths(body.get("files") if isinstance(body, dict) else None, folder_paths.get_output_directory())
            # (off the server's own thread: finding the window and a Linux desktop's answer can take a moment)
            return web.json_response(await asyncio.get_running_loop().run_in_executor(None, reveal, paths))
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        except Exception as e:
            logging.exception(f"{LOG} show file failed")
            return web.json_response({"error": str(e)}, status=500)


_register_routes()
