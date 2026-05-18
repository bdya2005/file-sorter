# -*- coding: utf-8 -*-
"""Configuration management — load, merge, and save JSON config with multi-profile support.

Priority (low to high):
    1. Hardcoded defaults (BUILTIN_DEFAULTS)
    2. config.default.json (alongside main.py)
    3. User config (~/.config/file-sorter/config.json)
    4. CLI argument overrides (apply_cli_overrides)
"""

from io import open

import os
import json
import copy

from i18n import CONFIG_LOADED, CONFIG_DEFAULT, CONFIG_INVALID

# Built-in defaults
BUILTIN_DEFAULTS = {
    'scanner': {
        'max_depth': 0,
        'min_size': 0,
        'max_size': 0,
        'exclude_patterns': ['.*', '*.tmp', '__pycache__', '*.pyc'],
        'follow_symlinks': False,
        'skip_hidden': True,
    },
    'archiver': {
        'mode': 'move',
        'target_root': '~/归档',
        'conflict': 'rename',
        'keep_structure': False,
    },
    'rules': [],
}

# Standard paths
CONFIG_DIR = os.path.expanduser('~/.config/file-sorter')
CONFIG_PATH = os.path.join(CONFIG_DIR, 'config.json')
STATE_PATH = os.path.join(CONFIG_DIR, 'gui-state.json')
PLUGIN_DIR = os.path.join(CONFIG_DIR, 'plugins')


def _get_config_paths():
    """Return user config search paths."""
    return [CONFIG_PATH]


def deep_merge(base, override):
    """Recursively merge two dicts. Lists are replaced, not merged."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_json_config(filepath):
    """Load a JSON config file. Returns dict or None on failure."""
    if not os.path.isfile(filepath):
        return None
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (ValueError, IOError) as e:
        print(CONFIG_INVALID % filepath)
        print('  ' + str(e))
        return None


def _get_default_config_path():
    """Path to config.default.json alongside main.py."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(script_dir, 'config.default.json')


def load_config(user_config_path=None, project_config_path=None):
    """Load full config by merging all sources.

    Args:
        user_config_path: Override user config path.
        project_config_path: Project-level .filesorter.json.

    Returns:
        Merged config dict.
    """
    config = copy.deepcopy(BUILTIN_DEFAULTS)

    default_cfg_path = _get_default_config_path()
    if os.path.isfile(default_cfg_path):
        default_cfg = load_json_config(default_cfg_path)
        if default_cfg:
            config = deep_merge(config, default_cfg)

    if user_config_path is None:
        for p in _get_config_paths():
            if os.path.isfile(p):
                user_config_path = p
                break

    if user_config_path:
        user_cfg = load_json_config(user_config_path)
        if user_cfg:
            config = deep_merge(config, user_cfg)
            print(CONFIG_LOADED % user_config_path)

    if project_config_path:
        proj_cfg = load_json_config(project_config_path)
        if proj_cfg:
            config = deep_merge(config, proj_cfg)
            print(CONFIG_LOADED % project_config_path)

    return config


def apply_cli_overrides(config, args):
    """Apply CLI argument overrides to config dict."""
    if getattr(args, 'target', None):
        config['archiver']['target_root'] = args.target
    if getattr(args, 'mode', None):
        config['archiver']['mode'] = args.mode
    if getattr(args, 'conflict', None):
        config['archiver']['conflict'] = args.conflict
    if getattr(args, 'max_depth', None) is not None and args.max_depth >= 0:
        config['scanner']['max_depth'] = args.max_depth
    return config


# ── Multi-profile support ──────────────────────────────

def normalize_target_key(target_root):
    """Normalize archive root to a profile key (absolute forward-slash path)."""
    return os.path.abspath(os.path.expanduser(target_root)).replace('\\', '/')


def get_profile(config, target_root):
    """Get or create a profile for the given archive root.

    Auto-migrates old flat-format configs on first access.

    Args:
        config: Full config dict.
        target_root: Archive root path.

    Returns:
        (profile_dict, is_new) — profile is a reference into config.
    """
    key = normalize_target_key(target_root)

    if 'profiles' not in config:
        old_rules = config.get('rules', [])
        old_archiver = config.get('archiver', {})
        config['profiles'] = {}
        if old_rules or old_archiver.get('target_root'):
            old_key = normalize_target_key(old_archiver.get('target_root', '~/归档'))
            config['profiles'][old_key] = {
                'archiver': old_archiver,
                'rules': old_rules,
            }
        del config['rules']
        if 'archiver' in config:
            del config['archiver']

    if key not in config['profiles']:
        config['profiles'][key] = {
            'archiver': {
                'target_root': target_root,
                'mode': 'move',
                'conflict': 'rename',
            },
            'rules': [],
        }
        return config['profiles'][key], True

    return config['profiles'][key], False


def set_profile_rules(config, target_root, rules):
    """Update rules for a specific archive root profile."""
    profile, _ = get_profile(config, target_root)
    profile['rules'] = rules


def set_profile_archiver(config, target_root, archiver_cfg):
    """Update archiver settings for a specific archive root profile."""
    profile, _ = get_profile(config, target_root)
    profile['archiver'] = archiver_cfg


def list_profiles(config):
    """List all profile keys and their archiver settings."""
    if 'profiles' not in config:
        return {}
    return {k: v.get('archiver', {}) for k, v in config['profiles'].items()}


class ConfigTransaction:
    """Context manager for read-modify-write config operations.

    Usage::

        with ConfigTransaction(cfg_path, target_root) as (config, rules):
            rules.append(new_rule)
        # Config is automatically saved on exit.
    """

    def __init__(self, cfg_path, target_root=None):
        self.cfg_path = cfg_path
        self.target_root = target_root
        self.config = None

    def __enter__(self):
        if os.path.isfile(self.cfg_path):
            try:
                with open(self.cfg_path, 'r', encoding='utf-8') as f:
                    self.config = json.load(f)
            except (ValueError, IOError):
                self.config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            self.config = copy.deepcopy(BUILTIN_DEFAULTS)

        if self.target_root:
            profile, _ = get_profile(self.config, self.target_root)
            return self.config, profile['rules']
        return self.config, self.config.get('rules', [])

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            return False
        cfg_dir = os.path.dirname(self.cfg_path)
        if cfg_dir and not os.path.exists(cfg_dir):
            try:
                os.makedirs(cfg_dir)
            except OSError:
                pass
        with open(self.cfg_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
        return False


def save_default_config(filepath):
    """Export default config to a file."""
    from utils import ensure_dir
    ensure_dir(os.path.dirname(filepath))
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(BUILTIN_DEFAULTS, f, ensure_ascii=False, indent=2)
    return filepath
