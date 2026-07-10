#!/usr/bin/env python3
"""
Categorizer: Phan loai cua so thanh productive / distracting / neutral.

Dua vao app class (tu hyprctl) va title keywords.
Config doc tu config/categories.toml (neu co), fallback ve defaults.
"""

import os
import json
import re

# --- Default categories (fallback neu khong co config file) ---
DEFAULT_PRODUCTIVE_APPS = {
    "kitty", "alacritty", "foot", "wezterm", "ghostty",
    "neovim", "nvim", "vim", "code", "vscode", "codium",
    "obsidian", "zathura", "evince", "okular",
    "thunar", "nemo", "dolphin", "nautilus",
    "libreoffice", "onlyoffice",
    "gimp", "inkscape", "blender",
    "intellij-idea", "idea", "pycharm", "webstorm",
    "android-studio", "godot", "godot_macos.debug",
    "discord", "slack", "telegram-desktop",
}

DEFAULT_DISTRACTING_APPS = {
    "discord", "telegram-desktop",
    "steam", "steamwebhelper",
    "twitch",
}

DEFAULT_PRODUCTIVE_TITLE = [
    r"github", r"stackoverflow", r"stack exchange",
    r"docs\.", r"localhost", r"man ",
    r"wikipedia", r"leetcode", r"hackerrank",
    r"codewars", r"exercism",
]

# Chi tinh la distracting neu title co cac tu khoa nay
# Firefox khong bi tinh la distracting - chi tinh khi mo facebook / doc truyen
DEFAULT_DISTRACTING_TITLE = [
    r"facebook", r"messenger",
    r"youtube", r"netflix",
    r"twitter", r"x\.com",
    r"reddit", r"tiktok", r"instagram",
    r"twitch", r"9gag", r"pornhub", r"xvideos",
    # Doc truyen
    r"đọc truyện", r"truyện chữ", r"chapter", r"chương",
]


class Categorizer:
    def __init__(self, config_path=None):
        self.productive_apps = set(DEFAULT_PRODUCTIVE_APPS)
        self.distracting_apps = set(DEFAULT_DISTRACTING_APPS)
        self.productive_title = [re.compile(p, re.IGNORECASE) for p in DEFAULT_PRODUCTIVE_TITLE]
        self.distracting_title = [re.compile(p, re.IGNORECASE) for p in DEFAULT_DISTRACTING_TITLE]

        # Thu doc config ben ngoai
        if config_path and os.path.exists(config_path):
            self._load_config(config_path)

    def _load_config(self, path):
        """Doc categories.json config"""
        try:
            with open(path) as f:
                cfg = json.load(f)
            if "productive" in cfg:
                if "apps" in cfg["productive"]:
                    self.productive_apps = set(cfg["productive"]["apps"])
                if "title_keywords" in cfg["productive"]:
                    self.productive_title = [re.compile(k, re.IGNORECASE) for k in cfg["productive"]["title_keywords"]]
            if "distracting" in cfg:
                if "apps" in cfg["distracting"]:
                    self.distracting_apps = set(cfg["distracting"]["apps"])
                if "title_keywords" in cfg["distracting"]:
                    self.distracting_title = [re.compile(k, re.IGNORECASE) for k in cfg["distracting"]["title_keywords"]]
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def classify(self, app_class, title=""):
        """
        Phan loai cua so.
        Tra ve: 'productive' | 'distracting' | 'neutral'
        """
        app_lower = (app_class or "").lower().strip()
        title_lower = (title or "").lower().strip()

        # Uu tien check app truoc (nhanh hon)
        if app_lower in self.productive_apps:
            return "productive"
        if app_lower in self.distracting_apps:
            return "distracting"

        # Neu app khong nam trong danh sach, check title
        # Neu title co keyword cua productive -> productive
        for pat in self.productive_title:
            if pat.search(title_lower):
                return "productive"

        for pat in self.distracting_title:
            if pat.search(title_lower):
                return "distracting"

        # Spotify la dac biet: productive neu dang code, distracting neu khong
        if app_lower == "spotify":
            return "neutral"

        return "neutral"

    def get_state_json(self, app_class, title=""):
        """Tra ve dict JSON de ghi vao datastr"""
        category = self.classify(app_class, title)
        return {"app": app_class, "title": title, "category": category}


# Module-level instance (singleton) de main.py dung
_categorizer = None
CONFIG_RELOAD_FLAG = "/tmp/pomo_categorizer_reload"


def get_categorizer(force_reload=False):
    global _categorizer
    if force_reload or _categorizer is None or os.path.exists(CONFIG_RELOAD_FLAG):
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "config", "categories.json"
        )
        _categorizer = Categorizer(config_path=config_path)
        # Xoa flag reload neu co
        try:
            os.unlink(CONFIG_RELOAD_FLAG)
        except FileNotFoundError:
            pass
    return _categorizer
