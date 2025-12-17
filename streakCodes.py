import sys
import os
import json
from datetime import date, datetime, timedelta
from functools import partial

from PyQt5 import QtCore, QtGui, QtWidgets

DATA_FILE = "streak_data.json"
DATE_FORMAT = "%Y-%m-%d"

BASE_POINTS_PER_DAY = 10
BONUS_FOR_CONTINUATION = 5
MILESTONE_BADGES = {7: "Week Warrior", 30: "Month Master", 100: "Century Coder"}


DEFAULT_REMINDER_TIME = "00:00"


def today_str():
    return date.today().strftime(DATE_FORMAT)

def parse_date(s):
    return datetime.strptime(s, DATE_FORMAT).date()

def date_to_str(d):
    return d.strftime(DATE_FORMAT)

def load_data():
    if not os.path.exists(DATA_FILE):
        default = {
            "users": {},
            "settings": {
                "theme": "dark", 
                "reminder_enabled": True,
                "reminder_time": DEFAULT_REMINDER_TIME
            }
        }
        save_data(default)
        return default
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, DATA_FILE)

def create_user(data, username):
    if username in data["users"]:
        raise ValueError("User exists")
    data["users"][username] = {
        "dates": [],
        "points": 0,
        "best_streak": 0,
        "created": today_str()
    }
    save_data(data)
    return data["users"][username]

def get_user(data, username):
    return data["users"].get(username)

def add_coding_date(data, username, ds):
    user = get_user(data, username)
    if not user:
        raise ValueError("No such user")
    if ds in user["dates"]:
        return False
    user["dates"].append(ds)
    user["dates"] = sorted(list(set(user["dates"])))
    points_awarded = compute_points_for_date(user, ds)
    user["points"] += points_awarded
    user["best_streak"] = max(user.get("best_streak", 0), compute_current_streak(user, ds))
    save_data(data)
    return points_awarded

def remove_coding_date(data, username, ds):
    user = get_user(data, username)
    if not user:
        raise ValueError("No such user")
    if ds in user["dates"]:
        user["dates"].remove(ds)
        recalc_points_and_streaks(user)
        save_data(data)
        return True
    return False

def recalc_points_and_streaks(user):
    dates = sorted(user["dates"])
    user["points"] = 0
    best = 0
    for i, ds in enumerate(dates):
        d = parse_date(ds)
        prev_ds = date_to_str(d - timedelta(days=1))
        if i > 0 and dates[i-1] == prev_ds:
            user["points"] += BASE_POINTS_PER_DAY + BONUS_FOR_CONTINUATION
        else:
            user["points"] += BASE_POINTS_PER_DAY
        cur_streak = compute_current_streak_from_sorted_dates(dates, i)
        best = max(best, cur_streak)
    user["best_streak"] = best

def compute_points_for_date(user, ds):
    d = parse_date(ds)
    prev = date_to_str(d - timedelta(days=1))
    if prev in user["dates"]:
        return BASE_POINTS_PER_DAY + BONUS_FOR_CONTINUATION
    return BASE_POINTS_PER_DAY

def compute_current_streak(user, as_of_date_str=None):
    dates = sorted(user["dates"])
    if not dates:
        return 0
    if as_of_date_str is None:
        as_of_date_str = dates[-1]
    streak = 0
    d = parse_date(as_of_date_str)
    while True:
        ds = date_to_str(d)
        if ds in dates:
            streak += 1
            d = d - timedelta(days=1)
        else:
            break
    return streak

def compute_current_streak_from_sorted_dates(sorted_dates, index):
    streak = 1
    i = index
    while i > 0:
        cur = parse_date(sorted_dates[i])
        prev = parse_date(sorted_dates[i-1])
        if (cur - prev).days == 1:
            streak += 1
            i -= 1
        else:
            break
    return streak

def get_badges_for_user(user):
    badges = []
    for milestone, name in MILESTONE_BADGES.items():
        if user.get("best_streak", 0) >= milestone:
            badges.append(f"{name} ({milestone})")
    return badges

class AnimatedLabel(QtWidgets.QLabel):
    """A QLabel that supports simple scale animation to give feedback."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._anim = QtCore.QPropertyAnimation(self, b"geometry")
        self._anim.setDuration(220)
        self._orig_geometry = None

    def pulse(self):
        self._orig_geometry = self.geometry()
        geom = self._orig_geometry
       
        expand = 8
        bigger = QtCore.QRect(geom.x()-expand//2, geom.y()-expand//2,
                              geom.width()+expand, geom.height()+expand)
        self._anim.stop()
        self._anim.setStartValue(geom)
        self._anim.setKeyValueAt(0.6, bigger)
        self._anim.setEndValue(geom)
        self._anim.start()

class StreakApp(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Coding Streak — Advanced")
        self.resize(900, 600)

        
        self.data = load_data()
        self.current_user = None

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        self.main_layout = QtWidgets.QHBoxLayout(central)
        self.main_layout.setContentsMargins(8, 8, 8, 8)

        self.left_panel = QtWidgets.QFrame()
        self.left_panel.setMinimumWidth(220)
        self.left_layout = QtWidgets.QVBoxLayout(self.left_panel)
        self.left_layout.setContentsMargins(10, 10, 10, 10)
        self.left_layout.setSpacing(8)
        self.main_layout.addWidget(self.left_panel)

        self.profile_title = QtWidgets.QLabel("Profiles")
        self.profile_title.setStyleSheet("font: 16px 'Segoe UI'; font-weight:700;")
        self.left_layout.addWidget(self.profile_title)

        self.user_list = QtWidgets.QListWidget()
        self.user_list.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.user_list.itemSelectionChanged.connect(self.on_user_select)
        self.left_layout.addWidget(self.user_list, 1)

        btn_new = QtWidgets.QPushButton("New Profile")
        btn_new.clicked.connect(self.new_profile)
        btn_del = QtWidgets.QPushButton("Delete Profile")
        btn_del.clicked.connect(self.delete_profile)
        btns = QtWidgets.QHBoxLayout()
        btns.addWidget(btn_new)
        btns.addWidget(btn_del)
        self.left_layout.addLayout(btns)

        
        self.right_panel = QtWidgets.QFrame()
        self.right_layout = QtWidgets.QVBoxLayout(self.right_panel)
        self.right_layout.setContentsMargins(10, 10, 10, 10)
        self.right_layout.setSpacing(10)
        self.main_layout.addWidget(self.right_panel, 1)

       
        header = QtWidgets.QHBoxLayout()
        self.lbl_user = QtWidgets.QLabel("(Select or create a profile)")
        self.lbl_user.setStyleSheet("font: 18px 'Segoe UI'; font-weight:700;")
        header.addWidget(self.lbl_user)
        header.addStretch()

        self.btn_theme = QtWidgets.QPushButton("Toggle Theme")
        self.btn_theme.clicked.connect(self.toggle_theme)
        header.addWidget(self.btn_theme)

        self.btn_settings = QtWidgets.QPushButton("Settings")
        self.btn_settings.clicked.connect(self.open_settings)
        header.addWidget(self.btn_settings)

        self.right_layout.addLayout(header)

        
        cards = QtWidgets.QHBoxLayout()
        self.card_current = self.make_card("Current Streak", "0")
        self.card_best = self.make_card("Best Streak", "0")
        self.card_points = self.make_card("Points", "0")
        cards.addWidget(self.card_current, 1)
        cards.addWidget(self.card_best, 1)
        cards.addWidget(self.card_points, 1)
        self.right_layout.addLayout(cards)

       
        actions = QtWidgets.QHBoxLayout()
        btn_mark = QtWidgets.QPushButton("Mark Coded Today")
        btn_mark.clicked.connect(self.mark_today)
        btn_manual = QtWidgets.QPushButton("Add/Remove Day")
        btn_manual.clicked.connect(self.manual_add)
        btn_export = QtWidgets.QPushButton("Export Profile")
        btn_export.clicked.connect(self.export_profile)
        btn_leader = QtWidgets.QPushButton("Leaderboard")
        btn_leader.clicked.connect(self.open_leaderboard)
        actions.addWidget(btn_mark)
        actions.addWidget(btn_manual)
        actions.addWidget(btn_export)
        actions.addWidget(btn_leader)
        self.right_layout.addLayout(actions)

      
        self.history = QtWidgets.QTextEdit()
        self.history.setReadOnly(True)
        self.right_layout.addWidget(self.history, 1)

        
        self.status = self.statusBar()
        self.status.showMessage("Ready")

        
        self.tray = QtWidgets.QSystemTrayIcon(QtGui.QIcon(self.resource_icon_path()), self)
        self.tray.activated.connect(self.on_tray_activated)
        menu = QtWidgets.QMenu()
        open_action = menu.addAction("Open")
        open_action.triggered.connect(self.show)
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(QtWidgets.qApp.quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

        self.reminder_timer = QtCore.QTimer(self)
        self.reminder_timer.setInterval(60 * 1000) 
        self.reminder_timer.timeout.connect(self.check_reminder)
        self.reminder_timer.start()

        
        self.refresh_user_list()
        self.apply_theme(self.data["settings"].get("theme", "dark"))

    def resource_icon_path(self):
        return QtGui.QIcon.fromTheme("applications-development").name() or ""

    def make_card(self, title, value):
        frame = QtWidgets.QFrame()
        layout = QtWidgets.QVBoxLayout(frame)
        lbl_title = QtWidgets.QLabel(title)
        lbl_title.setStyleSheet("color: #a0aec0; font: 12px 'Segoe UI';")
        lbl_value = AnimatedLabel(value)
        lbl_value.setStyleSheet("font: 28px 'Segoe UI'; font-weight:700; color: #7c3aed;")
        layout.addWidget(lbl_title)
        layout.addWidget(lbl_value)
        frame.value_label = lbl_value
        frame.setFrameShape(QtWidgets.QFrame.StyledPanel)
        frame.setFrameShadow(QtWidgets.QFrame.Raised)
        return frame

    def refresh_user_list(self):
        self.user_list.clear()
        for u in sorted(self.data["users"].keys(), key=str.lower):
            self.user_list.addItem(u)

    def on_user_select(self):
        items = self.user_list.selectedItems()
        if not items:
            return
        uname = items[0].text()
        self.load_user(uname)

    def load_user(self, username):
        self.current_user = username
        user = get_user(self.data, username)
        if not user:
            return
        self.lbl_user.setText(username)
        cur_streak = compute_current_streak(user)
        self.card_current.value_label.setText(str(cur_streak))
        self.card_best.value_label.setText(str(user.get("best_streak", 0)))
        self.card_points.value_label.setText(str(user.get("points", 0)))
       
        txt = []
        txt.append(f"Created: {user.get('created','-')}")
        txt.append("")
        txt.append("Coding Days (most recent first):")
        for ds in sorted(user["dates"], reverse=True):
            txt.append(f"  • {ds}")
        txt.append("")
        txt.append("Badges:")
        badges = get_badges_for_user(user)
        if badges:
            for b in badges:
                txt.append(f"  • {b}")
        else:
            txt.append("  • (No badges yet — keep coding!)")
        self.history.setText("\n".join(txt))

    def new_profile(self):
        text, ok = QtWidgets.QInputDialog.getText(self, "New Profile", "Enter username (short):")
        if not ok or not text.strip():
            return
        name = text.strip()
        try:
            create_user(self.data, name)
        except ValueError:
            QtWidgets.QMessageBox.warning(self, "Error", "Profile already exists.")
            return
        self.refresh_user_list()
        
        items = self.user_list.findItems(name, QtCore.Qt.MatchExactly)
        if items:
            self.user_list.setCurrentItem(items[0])
            self.load_user(name)

    def delete_profile(self):
        items = self.user_list.selectedItems()
        if not items:
            QtWidgets.QMessageBox.information(self, "Delete", "Select a profile first.")
            return
        name = items[0].text()
        resp = QtWidgets.QMessageBox.question(self, "Confirm Delete", f"Delete '{name}'? This cannot be undone.")
        if resp == QtWidgets.QMessageBox.Yes:
            del self.data["users"][name]
            save_data(self.data)
            self.current_user = None
            self.refresh_user_list()
            self.clear_dashboard()

    def clear_dashboard(self):
        self.lbl_user.setText("(Select or create a profile)")
        self.card_current.value_label.setText("0")
        self.card_best.value_label.setText("0")
        self.card_points.value_label.setText("0")
        self.history.setText("")

    def mark_today(self):
        if not self.current_user:
            QtWidgets.QMessageBox.information(self, "No Profile", "Create or select a profile first.")
            return
        ds = today_str()
        user = get_user(self.data, self.current_user)
        if ds in user["dates"]:
            QtWidgets.QMessageBox.information(self, "Already", "You already marked coding today. Nice!")
            return
        points = add_coding_date(self.data, self.current_user, ds)
       
        self.card_points.value_label.setText(str(user["points"]))
        self.card_points.value_label.pulse()
        self.card_current.value_label.setText(str(compute_current_streak(user)))
        self.card_current.value_label.pulse()
        self.card_best.value_label.setText(str(user.get("best_streak", 0)))
        
        self.tray.showMessage("Nice work!", f"You coded on {ds} — +{points} points 🎉", QtWidgets.QSystemTrayIcon.Information, 4000)
        self.load_user(self.current_user)
        self.status.showMessage(f"Added {ds}, earned {points} points", 4000)

    def manual_add(self):
        if not self.current_user:
            QtWidgets.QMessageBox.information(self, "No Profile", "Create or select a profile first.")
            return
        text, ok = QtWidgets.QInputDialog.getText(self, "Add / Remove Day",
                                                  "Enter +YYYY-MM-DD to add or -YYYY-MM-DD to remove (e.g. +2025-12-08):")
        if not ok or not text.strip():
            return
        action = text.strip()
        if len(action) < 2:
            QtWidgets.QMessageBox.warning(self, "Invalid", "Invalid format.")
            return
        sign = action[0]
        ds = action[1:]
        try:
            _ = parse_date(ds)
        except Exception:
            QtWidgets.QMessageBox.warning(self, "Invalid", "Use format YYYY-MM-DD")
            return
        if sign == "+":
            points = add_coding_date(self.data, self.current_user, ds)
            if points is False:
                QtWidgets.QMessageBox.information(self, "No change", "That date was already recorded.")
            else:
                QtWidgets.QMessageBox.information(self, "Added", f"Added {ds}. Points +{points}")
            self.load_user(self.current_user)
        elif sign == "-":
            ok = remove_coding_date(self.data, self.current_user, ds)
            if ok:
                QtWidgets.QMessageBox.information(self, "Removed", f"Removed {ds}. Points recalculated.")
            else:
                QtWidgets.QMessageBox.information(self, "Not found", "That date was not recorded.")
            self.load_user(self.current_user)
        else:
            QtWidgets.QMessageBox.warning(self, "Invalid", "Start with + or -")

    def export_profile(self):
        if not self.current_user:
            QtWidgets.QMessageBox.information(self, "No Profile", "Select a profile first.")
            return
        user = get_user(self.data, self.current_user)
        to_save = {"username": self.current_user, "profile": user}
        fname, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export Profile", f"streak_{self.current_user}.json", "JSON files (*.json)")
        if not fname:
            return
        with open(fname, "w", encoding="utf-8") as f:
            json.dump(to_save, f, indent=2)
        QtWidgets.QMessageBox.information(self, "Exported", f"Saved to {fname}")

    def open_leaderboard(self):
        dlg = LeaderboardDialog(self, self.data)
        dlg.exec_()

    def open_settings(self):
        dlg = SettingsDialog(self, self.data)
        if dlg.exec_():
            
            save_data(self.data)
            self.apply_theme(self.data["settings"].get("theme", "dark"))

    def toggle_theme(self):
        current = self.data["settings"].get("theme", "dark")
        new = "light" if current == "dark" else "dark"
        self.data["settings"]["theme"] = new
        save_data(self.data)
        self.apply_theme(new)

    def apply_theme(self, theme):
        if theme == "dark":
          
            qss = """
            QWidget { background: #0b1220; color: #e6eef8; font-family: "Segoe UI"; }
            QFrame { background: #071029; border-radius: 8px; }
            QListWidget { background: #071029; border: 1px solid #112; }
            QPushButton { background: #7c3aed; color: white; border-radius: 6px; padding:6px; }
            QPushButton:hover { background: #9a64ff; }
            QTextEdit { background: #081124; }
            """
        else:
            qss = """
            QWidget { background: #f3f4f6; color: #0f172a; font-family: "Segoe UI"; }
            QFrame { background: #ffffff; border-radius: 6px; }
            QListWidget { background: #ffffff; border: 1px solid #ddd; }
            QPushButton { background: #2563eb; color: white; border-radius: 6px; padding:6px; }
            QPushButton:hover { background: #1d4ed8; }
            QTextEdit { background: #ffffff; }
            """
        self.setStyleSheet(qss)

    def check_reminder(self):
        s = self.data["settings"]
        if not s.get("reminder_enabled", True):
            return
      
        now = datetime.now()
        t_str = s.get("reminder_time", DEFAULT_REMINDER_TIME)
        try:
            hh, mm = map(int, t_str.split(":"))
        except Exception:
            hh, mm = map(int, DEFAULT_REMINDER_TIME.split(":"))
       
        if now.hour == hh and now.minute == mm:
           
            for uname, u in self.data["users"].items():
                if today_str() not in u["dates"]:
                    self.tray.showMessage("Reminder: code today!", f"{uname} hasn't marked coding today — keep the streak!", QtWidgets.QSystemTrayIcon.Information, 5000)
                   
                    break

    def on_tray_activated(self, reason):
        
        if reason == QtWidgets.QSystemTrayIcon.Trigger:
            self.show()
            self.raise_()
            self.activateWindow()


class LeaderboardDialog(QtWidgets.QDialog):
    def __init__(self, parent, data):
        super().__init__(parent)
        self.setWindowTitle("Leaderboard")
        self.resize(480, 360)
        layout = QtWidgets.QVBoxLayout(self)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["User", "Points", "Current Streak", "Best Streak"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        layout.addWidget(self.table)
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close, 0, QtCore.Qt.AlignRight)
        self.populate(data)

    def populate(self, data):
        users = []
        for uname, u in data["users"].items():
            pts = u.get("points", 0)
            cur = compute_current_streak(u)
            best = u.get("best_streak", 0)
            users.append((uname, pts, cur, best))
       
        users.sort(key=lambda x: (-x[1], -x[3]))
        self.table.setRowCount(len(users))
        for row, (uname, pts, cur, best) in enumerate(users):
            self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(uname))
            self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(pts)))
            self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(str(cur)))
            self.table.setItem(row, 3, QtWidgets.QTableWidgetItem(str(best)))


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, parent, data):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.data = data
        self.resize(420, 220)
        layout = QtWidgets.QFormLayout(self)

       
        theme = data["settings"].get("theme", "dark")
        self.cb_theme = QtWidgets.QComboBox()
        self.cb_theme.addItems(["dark", "light"])
        self.cb_theme.setCurrentText(theme)
        layout.addRow("Theme:", self.cb_theme)

       
        self.chk_rem = QtWidgets.QCheckBox("Enable daily reminder")
        self.chk_rem.setChecked(data["settings"].get("reminder_enabled", True))
        layout.addRow(self.chk_rem)

       
        self.le_time = QtWidgets.QLineEdit(data["settings"].get("reminder_time", DEFAULT_REMINDER_TIME))
        self.le_time.setPlaceholderText("HH:MM (24h)")
        layout.addRow("Reminder time (HH:MM):", self.le_time)

      
        btn_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.save_and_close)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def save_and_close(self):
        t = self.cb_theme.currentText()
        self.data["settings"]["theme"] = t
        self.data["settings"]["reminder_enabled"] = self.chk_rem.isChecked()
        rt = self.le_time.text().strip()
       
        try:
            hh, mm = map(int, rt.split(":"))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError()
            self.data["settings"]["reminder_time"] = f"{hh:02d}:{mm:02d}"
        except Exception:
            QtWidgets.QMessageBox.warning(self, "Invalid time", "Use HH:MM 24-hour format (e.g. 20:00)")
            return
        save_data(self.data)
        self.accept()

def main():
    app = QtWidgets.QApplication(sys.argv)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling)
    win = StreakApp()
    win.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
