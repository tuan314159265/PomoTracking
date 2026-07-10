#!/usr/bin/env python3
"""
Doc config tu settings.toml, fallback ve defaults.
Dung tomllib (Python 3.11+) hoac tomli (fallback).
"""

import os
import json

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.toml")
CATEGORIES_PATH = os.path.join(CONFIG_DIR, "categories.json")

# Defaults
DEFAULTS = {
    "tracker": {
        "poll_time": 2,
        "pulse_time": 5,
        "api_port": 5601,
        "afk_timeout": 120,
        "afk_merge_threshold": 30,
        "cursor_fail_escape": 10,
    },
    "pomodoro": {
        "default_mode": "focus",
        "grace_seconds": 60,
        "warn_cooldown_seconds": 120,
        "break_minutes": 5,
    },
    "notifications": {
        "warn_urgency": "normal",
        "stop_urgency": "critical",
        "icon_warn": "dialog-warning",
        "icon_stop": "dialog-error",
        "icon_info": "dialog-information",
        "icon_timer": "alarm-clock",
    }
}

_settings_cache = None


def load_settings():
    global _settings_cache
    # Hot-reload flag
    reload_flag = "/tmp/pomo_settings_reload"
    if _settings_cache is not None and not os.path.exists(reload_flag):
        return _settings_cache
    try:
        os.unlink(reload_flag)
    except FileNotFoundError:
        pass

    cfg = {}
    for section, vals in DEFAULTS.items():
        cfg[section] = dict(vals)

    try:
        import tomllib
        with open(SETTINGS_PATH, "rb") as f:
            data = tomllib.load(f)
        for section, vals in data.items():
            if section in cfg:
                cfg[section].update(vals)
            else:
                cfg[section] = dict(vals)
    except (ImportError, FileNotFoundError, tomllib.TOMLDecodeError):
        pass

    _settings_cache = cfg
    return cfg


def get_path(*parts):
    return os.path.join(CONFIG_DIR, *parts)


def reload_settings():
    global _settings_cache
    _settings_cache = None
    return load_settings()
