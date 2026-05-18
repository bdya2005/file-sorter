# -*- coding: utf-8 -*-
"""Plugin loader — dynamically load user-defined classification plugins."""

from io import open

import os
import traceback

from i18n import PLUGIN_LOADED, PLUGIN_FAILED, PLUGIN_NO_DIR

DEFAULT_PLUGIN_DIR = os.path.expanduser('~/.config/file-sorter/plugins')


def load_plugins(plugin_dir=None):
    """Load all .py files in the plugin directory as classification modules.

    Each plugin module must implement::

        def classify(file_entry):
            '''Return a category path string or None.'''

    Args:
        plugin_dir: Path to plugin directory. Defaults to ~/.config/file-sorter/plugins/

    Returns:
        List of callable classify() functions.
    """
    if plugin_dir is None:
        plugin_dir = DEFAULT_PLUGIN_DIR

    if not os.path.isdir(plugin_dir):
        return []

    classifiers = []

    for filename in sorted(os.listdir(plugin_dir)):
        if not filename.endswith('.py') or filename.startswith('_'):
            continue

        filepath = os.path.join(plugin_dir, filename)
        modname = filename[:-3]

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                source = f.read()

            module_ns = {
                '__name__': 'file_sorter_plugin_' + modname,
                '__file__': filepath,
            }
            exec(compile(source, filepath, 'exec'), module_ns)

            if 'classify' in module_ns and callable(module_ns['classify']):
                classifiers.append(module_ns['classify'])
                print(PLUGIN_LOADED % filename)
            else:
                print(PLUGIN_FAILED % (filename, '未找到 classify() 函数'))

        except Exception as e:
            print(PLUGIN_FAILED % (filename, str(e)))

    return classifiers


def apply_plugins(entry, classifiers):
    """Apply all plugins to a FileEntry in sequence.

    Args:
        entry: FileEntry to classify.
        classifiers: List of classify() callables.

    Returns:
        First non-None category string, or None if no plugin matches.
    """
    for classify_fn in classifiers:
        try:
            result = classify_fn(entry)
            if result:
                return result
        except Exception:
            continue
    return None
