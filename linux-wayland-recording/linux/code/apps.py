"""How each test app is launched: fresh profile, tagged WLR_TEST=1 so the listener may read it. Nothing of the user's is opened."""
import os
H = os.environ.get("WLR_HOME", "/var/tmp/wlr-run/home"); XP = "/var/tmp/xp-apps"
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = f"{HERE}/pages/" + os.environ.get("WLR_PAGE", "actions.html")
def cmd(app):
    os.makedirs(H, exist_ok=True); doc = f"{H}/doc.txt"
    return {
      "editor": ["gnome-text-editor", "--standalone", "--ignore-session", doc],
      "files": ["nautilus", "--new-window", f"{H}/files"],
      "gtk4": ["python3", f"{HERE}/coordwin.py", "gtk4"], "gtk3": ["python3", f"{HERE}/coordwin.py", "gtk3"], "qt": ["python3", f"{HERE}/coordwin.py", "qt"],
      "qtf": ["env", "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1", "python3", f"{HERE}/coordwin.py", "qt"],
      "gtk3x": ["env", "GDK_BACKEND=x11", "python3", f"{HERE}/coordwin.py", "gtk3"],
      "writer": ["/opt/libreoffice26.8/program/soffice", "--writer", "--norestore", "--nologo", "--nolockcheck", f"-env:UserInstallation=file://{H}/lo", doc],
      "firefox": ["firefox", "--no-remote", "--new-instance", "--profile", f"{os.path.expanduser('~')}/snap/firefox/common/wlr-profile", f"file://{PAGE}"],
      "chrome": [f"{XP}/chrome/opt/google/chrome/chrome", "--no-sandbox", "--test-type", f"--user-data-dir={H}/chrome", "--no-first-run", "--no-default-browser-check", "--password-store=basic", "--hide-crash-restore-bubble", *os.environ.get("WLR_FLAGS","").split(), f"file://{PAGE}"],
      "vscode": [f"{XP}/code/VSCode-linux-x64/code", "--no-sandbox", f"--user-data-dir={H}/vscode", f"--extensions-dir={H}/vsx", "--password-store=basic", "--disable-workspace-trust", "--skip-welcome", "--wait", *os.environ.get("WLR_FLAGS","").split(), "--new-window", doc],
    }[app]
