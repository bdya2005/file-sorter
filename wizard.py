# -*- coding: utf-8 -*-
"""Initial setup wizard — select archive root, compare disk vs config, edit keywords."""

from __future__ import print_function
from io import open

import os
import json
import copy
import shutil

import Tkinter as tk
import ttk
import tkFileDialog as filedialog
import tkMessageBox as messagebox
import tkSimpleDialog as simpledialog

from config import BUILTIN_DEFAULTS, set_profile_rules, CONFIG_PATH, STATE_PATH, \
    normalize_target_key, get_profile


class SetupWizard(tk.Toplevel):

    def __init__(self, parent, on_save_callback=None):
        tk.Toplevel.__init__(self, parent)
        self.title('初始设置')
        self.geometry('920x780')
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        self.on_save_callback = on_save_callback

        # 归档根目录
        self._target_root = os.path.expanduser('~/归档')

        # 磁盘扫描结果
        self.disk_dirs = []       # 磁盘上存在的目录
        self.config_dirs = {}     # 配置中的目录 → {keywords, priority}
        self.pending_dirs = []    # 待创建的目录（配置中有但磁盘没有）

        # 当前编辑的关键词
        self._edit_dir = None
        self._edit_keywords = []

        # 脏标记
        self._dirty = False
        self._next_priority = 10

        self._build_ui()

        # 自动加载默认归档目录
        default = self._get_default_target()
        if default:
            self._target_root = default
            self.target_var.set(default)
        self._on_target_changed()

        # 关闭窗口时提示保存
        self.protocol('WM_DELETE_WINDOW', self._on_close)

    # ═══════════════════════════════════════════════════
    #  UI 构建
    # ═══════════════════════════════════════════════════

    def _build_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill='both', expand=True)

        # ── 归档目录列表（Profile 选择）──
        prof_frame = ttk.LabelFrame(main, text='归档目录列表', padding=8)
        prof_frame.pack(fill='x', pady=(0, 6))

        prof_body = ttk.Frame(prof_frame)
        prof_body.pack(fill='x')

        # 左侧：profile 列表框
        prof_left = ttk.Frame(prof_body)
        prof_left.pack(side='left', fill='x', expand=True, padx=(0, 5))
        self.profile_listbox = tk.Listbox(prof_left, height=3, selectmode='browse',
                                           exportselection=False)
        prof_scroll = ttk.Scrollbar(prof_left, orient='vertical',
                                     command=self.profile_listbox.yview)
        self.profile_listbox.configure(yscrollcommand=prof_scroll.set)
        self.profile_listbox.pack(side='left', fill='x', expand=True)
        prof_scroll.pack(side='right', fill='y')
        self.profile_listbox.bind('<<ListboxSelect>>', self._on_profile_select)
        self.profile_listbox.bind('<Double-Button-1>', lambda e: self._load_selected_profile())

        # 右侧：操作按钮
        prof_right = ttk.Frame(prof_body)
        prof_right.pack(side='right', fill='y')
        ttk.Button(prof_right, text='设为默认',
                   command=self._set_default_profile).pack(fill='x', pady=(0, 2))
        ttk.Button(prof_right, text='删除配置', command=self._delete_profile).pack(
            fill='x', pady=(0, 6))
        ttk.Separator(prof_right, orient='horizontal').pack(fill='x', pady=(0, 6))
        ttk.Button(prof_right, text='+ 新增归档目录', command=self._add_new_profile).pack(
            fill='x')

        self._refresh_profile_list()

        # 隐藏状态变量（由 profile 列表驱动）
        self.target_var = tk.StringVar(value=self._target_root)
        self.target_var.trace('w', lambda *a: self._schedule_target_change())

        # ── 目录管理与规则配置 ──
        sec2 = ttk.LabelFrame(main, text='目录管理与规则配置', padding=8)
        sec2.pack(fill='both', expand=True, pady=(0, 6))

        toolbar = ttk.Frame(sec2)
        toolbar.pack(fill='x', pady=(0, 4))
        self.compare_label = ttk.Label(toolbar, text='', font=('', 9))
        self.compare_label.pack(side='left')

        body = ttk.Frame(sec2)
        body.pack(fill='both', expand=True)

        # 左侧：目录树
        left = ttk.Frame(body)
        left.pack(side='left', fill='both', expand=True, padx=(0, 4))

        self.dir_tree = ttk.Treeview(left, show='tree', height=12, selectmode='browse')
        dir_scroll = ttk.Scrollbar(left, orient='vertical', command=self.dir_tree.yview)
        self.dir_tree.configure(yscrollcommand=dir_scroll.set)
        self.dir_tree.pack(side='left', fill='both', expand=True)
        dir_scroll.pack(side='right', fill='y')
        self.dir_tree.bind('<<TreeviewSelect>>', self._on_dir_select)
        self.dir_tree.bind('<Button-3>', self._on_dir_right_click)

        # 右侧：关键词编辑
        right = ttk.Frame(body)
        right.pack(side='right', fill='both', expand=True, padx=(4, 0))

        kw_frame = ttk.LabelFrame(right, text='分类关键词', padding=8)
        kw_frame.pack(fill='both', expand=True)

        # 当前目录名
        self.current_dir_label = ttk.Label(kw_frame, text='未选择目录',
                                            font=('', 10, 'bold'))
        self.current_dir_label.pack(anchor='w', pady=(0, 6))

        # 关键词列表框
        list_frame = ttk.Frame(kw_frame)
        list_frame.pack(fill='both', expand=True)
        self.kw_listbox = tk.Listbox(list_frame, height=12, selectmode='single',
                                      font=('', 9), activestyle='none')
        kw_scroll = ttk.Scrollbar(list_frame, orient='vertical', command=self.kw_listbox.yview)
        self.kw_listbox.configure(yscrollcommand=kw_scroll.set)
        self.kw_listbox.pack(side='left', fill='both', expand=True)
        kw_scroll.pack(side='right', fill='y')
        self.kw_listbox.bind('<Double-Button-1>', self._edit_keyword)
        self.kw_listbox.bind('<Delete>', lambda e: self._remove_keyword())
        self.kw_listbox.bind('<Button-3>', self._on_kw_right_click)

        # 底部提示
        ttk.Label(kw_frame, text='右键添加/编辑/删除  |  双击编辑  |  Delete 删除',
                  font=('', 7), foreground='gray').pack(anchor='w', pady=(4, 0))

        # 状态栏（合并）
        self.rule_status_var = tk.StringVar()
        ttk.Label(sec2, textvariable=self.rule_status_var,
                  foreground='blue', font=('', 9)).pack(fill='x', pady=(4, 0))

        # ── 保存 ──
        sec3 = ttk.Frame(main)
        sec3.pack(fill='x', pady=(0, 4))

        self.save_status_var = tk.StringVar()
        ttk.Label(sec3, textvariable=self.save_status_var,
                  foreground='red', font=('', 9)).pack(side='left')
        ttk.Button(sec3, text='刷新比对', command=self._on_target_changed).pack(
            side='left', padx=(10, 0))

        ttk.Button(sec3, text='关闭', command=self._on_close).pack(side='right')
        self.save_btn = ttk.Button(sec3, text='保存配置', command=self._on_save)
        self.save_btn.pack(side='right', padx=(5, 0))
        ttk.Button(sec3, text='导出配置', command=self._export_config).pack(
            side='right', padx=(5, 0))
        ttk.Button(sec3, text='导入配置', command=self._import_config).pack(
            side='right', padx=(5, 0))
        ttk.Button(sec3, text='清空配置', command=self._clear_all_config).pack(
            side='right', padx=(5, 0))

    # ═══════════════════════════════════════════════════
    #  归档设置
    # ═══════════════════════════════════════════════════

    # ═══════════════════════════════════════════════════
    #  Profile 列表管理
    # ═══════════════════════════════════════════════════

    def _refresh_profile_list(self):
        """刷新归档目录列表"""
        self.profile_listbox.delete(0, 'end')
        cfg_path = CONFIG_PATH
        profiles = {}
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                profiles = config.get('profiles', {})
            except (ValueError, IOError):
                pass

        # 读取默认归档目录
        default_target = self._get_default_target()

        self._profile_keys = []
        for key in sorted(profiles.keys()):
            p = profiles[key]
            rules = p.get('rules', [])
            n_dirs = len(set(r.get('target', '') for r in rules if r.get('target')))
            text = '%s  (%d个目录)' % (key, n_dirs)
            if key == default_target:
                text += '  ← 默认'
            self.profile_listbox.insert('end', text)
            self._profile_keys.append(key)

        if not self._profile_keys:
            self.profile_listbox.insert('end', '（暂无归档目录配置，请点击下方按钮新增）')
            self.profile_listbox.configure(foreground='gray')

    def _on_profile_select(self, event):
        """列表选中时预览"""
        sel = self.profile_listbox.curselection()
        if sel and self._profile_keys and sel[0] < len(self._profile_keys):
            key = self._profile_keys[sel[0]]
            self.target_var.set(key)

    def _load_selected_profile(self):
        """加载选中的 profile 到编辑区"""
        sel = self.profile_listbox.curselection()
        if not sel or not self._profile_keys or sel[0] >= len(self._profile_keys):
            messagebox.showwarning('提示', '请先选择一个归档目录', parent=self)
            return
        key = self._profile_keys[sel[0]]
        self.target_var.set(key)
        self._on_target_changed()
    def _delete_profile(self):
        """删除选中的 profile"""
        sel = self.profile_listbox.curselection()
        if not sel or not self._profile_keys or sel[0] >= len(self._profile_keys):
            messagebox.showwarning('提示', '请先选择一个归档目录', parent=self)
            return
        key = self._profile_keys[sel[0]]
        if not messagebox.askyesno('确认删除',
                                    '删除归档目录 "%s" 的全部配置？\n（不影响磁盘上的文件）' % key,
                                    parent=self):
            return

        cfg_path = CONFIG_PATH
        try:
            with open(cfg_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except (ValueError, IOError) as e:
            import sys
            print('读取配置失败: ' + str(e), file=sys.stderr)
            return

        if 'profiles' in config and key in config['profiles']:
            del config['profiles'][key]
            cfg_dir = os.path.dirname(cfg_path)
            if not os.path.exists(cfg_dir):
                os.makedirs(cfg_dir)
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)

        self._refresh_profile_list()
        messagebox.showinfo('完成', '已删除 "%s" 的配置' % key, parent=self)

    def _set_default_profile(self):
        """将选中的归档目录设为默认"""
        sel = self.profile_listbox.curselection()
        if not sel or not self._profile_keys or sel[0] >= len(self._profile_keys):
            messagebox.showwarning('提示', '请先选择一个归档目录', parent=self)
            return
        key = self._profile_keys[sel[0]]

        # 写入 gui-state.json
        state_path = STATE_PATH
        state_dir = os.path.dirname(state_path)
        try:
            if not os.path.exists(state_dir):
                os.makedirs(state_dir)
            state = {}
            if os.path.isfile(state_path):
                with open(state_path, 'r', encoding='utf-8') as f:
                    state = json.load(f)
            state['target_dir'] = key
            with open(state_path, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            messagebox.showinfo('完成', '已将 "%s" 设为默认归档目录' % key, parent=self)
        except IOError as e:
            messagebox.showerror('错误', '保存失败: ' + str(e), parent=self)

    def _clear_all_config(self):
        """清空整个配置文件（所有归档目录的规则）"""
        if not messagebox.askyesno('确认清空',
                                    '⚠ 这将删除配置文件中的所有分类规则！\n\n'
                                    '磁盘上的文件不受影响。\n'
                                    '此操作不可撤销，确定继续？',
                                    parent=self):
            return

        cfg_path = CONFIG_PATH
        try:
            config = copy.deepcopy(BUILTIN_DEFAULTS)
            config['profiles'] = {}
            cfg_dir = os.path.dirname(cfg_path)
            if not os.path.exists(cfg_dir):
                os.makedirs(cfg_dir)
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except IOError as e:
            messagebox.showerror('错误', '清空失败: ' + str(e), parent=self)
            return

        self._target_root = os.path.expanduser('~/归档')
        self.target_var.set(self._target_root)
        self.config_dirs = {}
        self.matched_dirs = []
        self.only_disk = []
        self.only_config = []
        self._edit_dir = None
        self._edit_keywords = []
        self._dirty = False
        self._scan_disk()
        self._compare_and_rebuild()
        self._refresh_profile_list()
        self._clear_editor()
        self.save_status_var.set('配置文件已清空')
        messagebox.showinfo('完成', '配置文件已清空', parent=self)

    def _export_config(self):
        """导出当前 profile 为独立 JSON 文件"""
        sel = self.profile_listbox.curselection()
        if not sel or not self._profile_keys or sel[0] >= len(self._profile_keys):
            messagebox.showwarning('提示', '请先选择一个归档目录', parent=self)
            return
        key = self._profile_keys[sel[0]]

        config = copy.deepcopy(BUILTIN_DEFAULTS)
        config['archiver'] = {
            'target_root': key,
        }
        config['rules'] = self._build_rules_list()

        path = filedialog.asksaveasfilename(
            title='导出配置文件',
            defaultextension='.json',
            initialfile='file-sorter-export.json',
            filetypes=[('JSON 文件', '*.json')])
        if not path:
            return

        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            messagebox.showinfo('完成', '配置已导出到:\n' + path, parent=self)
        except IOError as e:
            messagebox.showerror('错误', '导出失败: ' + str(e), parent=self)

    def _import_config(self):
        """从 JSON 文件导入配置到当前 profile"""
        path = filedialog.askopenfilename(
            title='导入配置文件',
            filetypes=[('JSON 文件', '*.json'), ('所有文件', '*.*')])
        if not path:
            return

        try:
            with open(path, 'r', encoding='utf-8') as f:
                imported = json.load(f)
        except (ValueError, IOError) as e:
            messagebox.showerror('错误', '读取失败: ' + str(e), parent=self)
            return

        # 读取导入的规则和 archiver 设置
        rules = imported.get('rules', [])
        if not rules:
            messagebox.showwarning('提示', '导入的文件中没有找到分类规则', parent=self)
            return

        arch = imported.get('archiver', {})
        target_root = arch.get('target_root', self._target_root)

        if not messagebox.askyesno('确认导入',
                                    '将导入 %d 条规则到 "%s"？\n\n'
                                    '同名规则的关键词会被合并。' % (len(rules), target_root),
                                    parent=self):
            return

        # 切换到导入的 target_root
        self.target_var.set(target_root)
        self._on_target_changed()

        # 合并规则
        for r in rules:
            target = r.get('target', '')
            if not target:
                continue
            kws = r.get('match', {}).get('name_contains', [])
            if target not in self.config_dirs:
                self.config_dirs[target] = {
                    'keywords': [],
                    'priority': r.get('priority', 50),
                }
            for kw in kws:
                if kw not in self.config_dirs[target]['keywords']:
                    self.config_dirs[target]['keywords'].append(kw)

        # 重建并同步
        self.matched_dirs = []
        self.only_disk = []
        self.only_config = []
        self._scan_disk()
        self._compare_and_rebuild()
        self._sync_config_now()
        self._refresh_profile_list()

        messagebox.showinfo('完成', '已导入 %d 条规则' % len(rules), parent=self)

    def _get_default_target(self):
        """从 gui-state.json 读取默认归档目录"""
        state_path = STATE_PATH
        try:
            with open(state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
            return state.get('target_dir', '')
        except (IOError, ValueError):
            return ''

    def _add_new_profile(self):
        """新增归档目录"""
        path = filedialog.askdirectory(title='选择新的归档根目录')
        if not path:
            return
        path = os.path.abspath(os.path.expanduser(path))
        self.target_var.set(path)
        self._on_target_changed()
        self._sync_config_now()
        self._refresh_profile_list()

    def _schedule_target_change(self):
        """延迟触发比对，避免每次按键都刷新"""
        if hasattr(self, '_change_timer'):
            self.after_cancel(self._change_timer)
        self._change_timer = self.after(600, self._on_target_changed)

    def _on_target_changed(self):
        """归档根目录变化 → 重新扫描比对"""
        root = os.path.abspath(os.path.expanduser(self.target_var.get()))
        if not root:
            return
        self._target_root = root
        self._scan_disk()
        self._load_config_profile()
        self._compare_and_rebuild()
        self._clear_editor()

    # ═══════════════════════════════════════════════════
    #  磁盘扫描
    # ═══════════════════════════════════════════════════

    def _scan_disk(self):
        """扫描归档根目录下的所有子目录"""
        root = os.path.abspath(os.path.expanduser(self._target_root))
        self.disk_dirs = []
        if os.path.isdir(root):
            try:
                for dirpath, dirnames, _ in os.walk(root):
                    for d in sorted(dirnames):
                        full = os.path.join(dirpath, d)
                        rel = os.path.relpath(full, root).replace('\\', '/')
                        self.disk_dirs.append(rel)
            except OSError as e:
                import sys
                print('扫描目录出错: ' + str(e), file=sys.stderr)

    # ═══════════════════════════════════════════════════
    #  配置加载
    # ═══════════════════════════════════════════════════

    def _load_config_profile(self):
        """从标准配置文件加载当前归档根目录的 profile"""
        cfg_path = CONFIG_PATH
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (ValueError, IOError):
                config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            config = copy.deepcopy(BUILTIN_DEFAULTS)

        profile, _ = get_profile(config, self._target_root)

        # 加载规则
        self.config_dirs = {}
        for r in profile.get('rules', []):
            target = r.get('target', '')
            if target:
                self.config_dirs[target] = {
                    'keywords': list(r.get('match', {}).get('name_contains', [])),
                    'priority': r.get('priority', 50),
                }
        if self.config_dirs:
            self._next_priority = max(
                10, max(v['priority'] for v in self.config_dirs.values()) + 5)
        self._dirty = False

    # ═══════════════════════════════════════════════════
    #  比对
    # ═══════════════════════════════════════════════════

    def _compare_and_rebuild(self):
        """比对磁盘与配置，重建目录树"""
        disk_set = set(self.disk_dirs)
        config_set = set(self.config_dirs.keys())

        # 分类
        self.matched_dirs = sorted(disk_set & config_set)     # 都有 → ✓
        self.only_disk = sorted(disk_set - config_set)         # 仅磁盘 → 待配置
        self.only_config = sorted(config_set - disk_set)       # 仅配置 → 待创建
        self.pending_dirs = list(self.only_config)

        self._rebuild_dir_tree()
        self._refresh_status()

    def _is_leaf_in(self, d, all_dirs):
        """判断 d 在 all_dirs 中是否为叶子"""
        prefix = d + '/'
        return not any(x.startswith(prefix) for x in all_dirs)

    def _rebuild_dir_tree(self):
        """重建目录树：显示所有目录及其状态"""
        self.dir_tree.delete(*self.dir_tree.get_children())

        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        for d in list(all_dirs):
            parts = d.split('/')
            for i in range(1, len(parts)):
                all_dirs.add('/'.join(parts[:i]))

        sorted_dirs = sorted(all_dirs, key=lambda p: (p.count('/'), p))
        created = {}

        for d in sorted_dirs:
            parts = d.split('/')
            parent = '/'.join(parts[:-1])
            parent_id = created.get(parent, '') if parent else ''
            name = parts[-1]

            is_leaf = self._is_leaf_in(d, all_dirs)

            if d in self.matched_dirs:
                kws = self.config_dirs[d]['keywords']
                icon = '✓ ' if is_leaf else '📁 '
                text = icon + name + '/  · ' + ', '.join(kws)
            elif d in self.only_disk:
                if is_leaf:
                    text = '✗ ' + name + '/  (待配置关键词)'
                else:
                    text = '📁 ' + name + '/'
            elif d in self.only_config:
                kws = self.config_dirs[d]['keywords']
                icon = '✓ ' if is_leaf else '⚠ '
                text = icon + name + '/  · ' + ', '.join(kws) + '  (目录不存在)'
            else:
                text = '📁 ' + name + '/'

            item_id = self.dir_tree.insert(parent_id, 'end', text=text, values=(d,))
            created[d] = item_id

        for item_id in self.dir_tree.get_children():
            self.dir_tree.item(item_id, open=True)

        # 标签颜色
        for d in self.matched_dirs:
            if d in created and self._is_leaf_in(d, all_dirs):
                self.dir_tree.item(created[d], tags=('configured',))
        self.dir_tree.tag_configure('configured', foreground='#2E7D32')

        for d in self.only_config:
            if d in created:
                self.dir_tree.item(created[d], tags=('missing',))
        self.dir_tree.tag_configure('missing', foreground='#C62828')

        for d in self.only_disk:
            if d in created and self._is_leaf_in(d, all_dirs):
                self.dir_tree.item(created[d], tags=('unconfigured',))
        self.dir_tree.tag_configure('unconfigured', foreground='#C62828')

    def _refresh_status(self):
        """更新状态栏"""
        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        leaf_unconfigured = [d for d in self.only_disk if self._is_leaf_in(d, all_dirs)]

        parts = []
        if self.matched_dirs:
            parts.append('%d 个已配置' % len(self.matched_dirs))
        if leaf_unconfigured:
            parts.append('%d 个叶子目录待配置关键词' % len(leaf_unconfigured))
        if self.only_config:
            parts.append('%d 个目录缺失' % len(self.only_config))
        if not parts:
            parts.append('归档根目录下暂无子目录，请在磁盘上创建或右键添加')
        self.rule_status_var.set(' | '.join(parts))

        # 比对摘要
        summary = '磁盘 %d 个目录' % len(self.disk_dirs)
        if self.config_dirs:
            summary += '，配置 %d 个目录' % len(self.config_dirs)
        self.compare_label.configure(text=summary)

    # ═══════════════════════════════════════════════════
    #  目录选择
    # ═══════════════════════════════════════════════════

    def _on_dir_select(self, event):
        selection = self.dir_tree.selection()
        if not selection:
            return
        dir_name = self.dir_tree.item(selection[0], 'values')[0]
        self._edit_dir = dir_name
        self.current_dir_label.configure(text='📁 ' + dir_name)

        if dir_name in self.only_disk:
            all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
            if self._is_leaf_in(dir_name, all_dirs):
                status = '（叶子目录，需要配置关键词）'
            else:
                status = '（上层目录，可不配置）'
        elif dir_name in self.only_config:
            status = '（目录不存在）'
        else:
            status = '（已配置）'
        self.current_dir_label.configure(text='📁 ' + dir_name + ' ' + status)

        if dir_name in self.config_dirs:
            self._edit_keywords = list(self.config_dirs[dir_name]['keywords'])
        else:
            self._edit_keywords = []
        self._load_keywords_to_listbox()

    def _clear_editor(self):
        self._edit_dir = None
        self._edit_keywords = []
        self.current_dir_label.configure(text='未选择目录')
        self._load_keywords_to_listbox()

    def _on_dir_right_click(self, event):
        item = self.dir_tree.identify_row(event.y)
        menu = tk.Menu(self, tearoff=0)
        if item:
            dir_name = self.dir_tree.item(item, 'values')[0]
            self.dir_tree.selection_set(item)
            self._edit_dir = dir_name

            if dir_name in self.only_config:
                menu.add_command(label='在磁盘上创建此目录',
                                command=lambda: self._create_single_dir(dir_name))
            menu.add_command(label='添加子目录',
                            command=lambda: self._add_subdir(item))
            menu.add_separator()
            menu.add_command(label='从配置中删除', command=self._remove_from_config)
        else:
            menu.add_command(label='添加目录', command=self._add_directory)
        menu.post(event.x_root, event.y_root)

    def _add_directory(self):
        name = simpledialog.askstring('添加目录', '请输入目录路径:\n例: 图片/照片',
                                       parent=self)
        if not name or not name.strip():
            return
        name = name.strip().replace('\\', '/').strip('/')
        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        if name in all_dirs:
            messagebox.showwarning('提示', '该目录已存在', parent=self)
            return

        # 立即在磁盘上创建
        root = os.path.abspath(os.path.expanduser(self._target_root))
        try:
            os.makedirs(os.path.join(root, name))
        except OSError as e:
            messagebox.showerror('错误', '创建目录失败: ' + str(e), parent=self)
            return

        # 更新状态
        if name not in self.disk_dirs:
            self.disk_dirs.append(name)
        self.only_disk.append(name)
        self.only_disk.sort()
        self._edit_dir = name
        self._edit_keywords = []
        self._rebuild_dir_tree()
        self._refresh_status()
        self.current_dir_label.configure(text='📁 ' + name + ' （新目录，请配置关键词）')
        self._load_keywords_to_listbox()

    def _add_subdir(self, parent_item):
        parent_path = self.dir_tree.item(parent_item, 'values')[0]
        name = simpledialog.askstring('添加子目录',
                                       '在 "%s" 下添加:' % parent_path, parent=self)
        if not name or not name.strip():
            return
        name = name.strip().replace('\\', '/').strip('/')
        full = parent_path + '/' + name
        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        if full in all_dirs:
            messagebox.showwarning('提示', '该目录已存在', parent=self)
            return

        # 立即在磁盘上创建
        root = os.path.abspath(os.path.expanduser(self._target_root))
        try:
            os.makedirs(os.path.join(root, full))
        except OSError as e:
            messagebox.showerror('错误', '创建目录失败: ' + str(e), parent=self)
            return

        if full not in self.disk_dirs:
            self.disk_dirs.append(full)
        self.only_disk.append(full)
        self.only_disk.sort()
        self._edit_dir = full
        self._edit_keywords = []
        self._rebuild_dir_tree()
        self._refresh_status()

    def _remove_from_config(self):
        """删除目录（从磁盘和配置中同时移除）"""
        if not self._edit_dir:
            return
        dir_name = self._edit_dir
        if not messagebox.askyesno('确认删除',
                                    '同时从磁盘和配置中删除 "%s"？\n\n'
                                    '此操作会删除磁盘上的目录及其内容！' % dir_name,
                                    parent=self):
            return

        # 删除磁盘上的目录
        root = os.path.abspath(os.path.expanduser(self._target_root))
        disk_path = os.path.join(root, dir_name)
        disk_deleted = False
        if os.path.isdir(disk_path):
            import shutil
            try:
                shutil.rmtree(disk_path)
                disk_deleted = True
            except OSError as e:
                import sys
                print('删除目录失败: ' + str(e), file=sys.stderr)

        # 更新内存状态
        if disk_deleted or dir_name not in self.disk_dirs:
            if dir_name in self.disk_dirs:
                self.disk_dirs.remove(dir_name)
        if dir_name in self.config_dirs:
            del self.config_dirs[dir_name]
        for lst in [self.matched_dirs, self.only_disk, self.only_config]:
            if dir_name in lst:
                lst.remove(dir_name)

        self._rebuild_dir_tree()
        self._refresh_status()
        self._clear_editor()
        self._sync_config_now()

    def _create_single_dir(self, dir_name):
        """创建单个缺失目录"""
        root = os.path.abspath(os.path.expanduser(self._target_root))
        try:
            os.makedirs(os.path.join(root, dir_name))
            self.only_config.remove(dir_name)
            self.matched_dirs.append(dir_name)
            self.matched_dirs.sort()
            if dir_name not in self.disk_dirs:
                self.disk_dirs.append(dir_name)
            self._rebuild_dir_tree()
            self._refresh_status()
            self._sync_config_now()
        except OSError as e:
            messagebox.showerror('错误', '创建失败: ' + str(e), parent=self)

    def _sync_config_now(self):
        """立即将当前目录和规则同步到配置文件"""
        cfg_path = CONFIG_PATH
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (ValueError, IOError):
                config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            config = copy.deepcopy(BUILTIN_DEFAULTS)

        set_profile_rules(config, self._target_root, self._build_rules_list())

        save_dir = os.path.dirname(cfg_path)
        if save_dir and not os.path.exists(save_dir):
            try:
                os.makedirs(save_dir)
            except OSError:
                pass
        try:
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            self.save_status_var.set('已同步到配置文件')
        except IOError:
            pass

    # ═══════════════════════════════════════════════════
    #  关键词编辑（自动保存到 config_dirs）
    # ═══════════════════════════════════════════════════

    def _add_keyword(self):
        if not self._edit_dir:
            messagebox.showwarning('提示', '请先在左侧目录树中选择一个目录', parent=self)
            return
        kw = simpledialog.askstring('添加关键词',
                                     '为 "%s" 添加关键词:' % self._edit_dir, parent=self)
        if not kw or not kw.strip():
            return
        kw = kw.strip()

        # 检查关键字是否已被其他目录使用（同一关键词不能对应多个目录）
        for d, rule in self.config_dirs.items():
            if d != self._edit_dir and kw in rule.get('keywords', []):
                messagebox.showwarning('关键词冲突',
                        '关键词 "%s" 已被目录 "%s" 使用。\n\n'
                        '同一关键词不能出现在多个目录的规则中。\n'
                        '请先到 "%s" 中删除该关键词后再添加。' % (kw, d, d),
                        parent=self)
                return

        if self._edit_dir not in self.config_dirs:
            self.config_dirs[self._edit_dir] = {
                'keywords': [], 'priority': self._next_priority
            }
            self._next_priority += 5
            if self._edit_dir in self.only_disk:
                self.only_disk.remove(self._edit_dir)
                self.matched_dirs.append(self._edit_dir)
                self.matched_dirs.sort()

        if kw not in self.config_dirs[self._edit_dir]['keywords']:
            self.config_dirs[self._edit_dir]['keywords'].append(kw)
            self._edit_keywords = list(self.config_dirs[self._edit_dir]['keywords'])
            self._load_keywords_to_listbox()
            self._rebuild_dir_tree()
            self._refresh_status()
            self._sync_config_now()

    def _remove_keyword(self):
        sel = self.kw_listbox.curselection()
        if not sel or not self._edit_dir or self._edit_dir not in self.config_dirs:
            return
        idx = sel[0]
        kws = self.config_dirs[self._edit_dir]['keywords']
        if idx < len(kws):
            del kws[idx]
            if not kws:
                del self.config_dirs[self._edit_dir]
                if self._edit_dir in self.matched_dirs:
                    self.matched_dirs.remove(self._edit_dir)
                    if self._edit_dir in self.disk_dirs:
                        self.only_disk.append(self._edit_dir)
                        self.only_disk.sort()
            self._edit_keywords = list(kws) if self._edit_dir in self.config_dirs else []
            self._load_keywords_to_listbox()
            self._rebuild_dir_tree()
            self._refresh_status()
            self._sync_config_now()

    def _on_kw_right_click(self, event):
        """关键词右键菜单：空白处添加，有选中项编辑/删除"""
        sel = self.kw_listbox.curselection()
        menu = tk.Menu(self, tearoff=0)
        if sel:
            self.kw_listbox.selection_clear(0, 'end')
            self.kw_listbox.selection_set(sel[0])
            menu.add_command(label='编辑', command=lambda: self._edit_keyword(None))
            menu.add_command(label='删除', command=self._remove_keyword)
            menu.add_separator()
        menu.add_command(label='添加关键词', command=self._add_keyword)
        menu.post(event.x_root, event.y_root)

    def _edit_keyword(self, event):
        """双击/右键编辑关键词"""
        sel = self.kw_listbox.curselection()
        if not sel or not self._edit_dir or self._edit_dir not in self.config_dirs:
            return
        idx = sel[0]
        old_kw = self.config_dirs[self._edit_dir]['keywords'][idx]
        new_kw = simpledialog.askstring('编辑关键词',
                                         '修改关键词:', initialvalue=old_kw, parent=self)
        if not new_kw or not new_kw.strip() or new_kw.strip() == old_kw:
            return
        new_kw = new_kw.strip()
        kws = self.config_dirs[self._edit_dir]['keywords']
        if new_kw in kws:
            return
        kws[idx] = new_kw
        self._edit_keywords = list(kws)
        self._load_keywords_to_listbox()
        self._rebuild_dir_tree()
        self._refresh_status()
        self._sync_config_now()

    def _load_keywords_to_listbox(self):
        self.kw_listbox.delete(0, 'end')
        for kw in self._edit_keywords:
            self.kw_listbox.insert('end', kw)

    # ═══════════════════════════════════════════════════
    #  脏标记
    # ═══════════════════════════════════════════════════

    # ═══════════════════════════════════════════════════
    #  保存
    # ═══════════════════════════════════════════════════

    def _build_rules_list(self):
        rules = []
        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        for d in sorted(all_dirs, key=lambda p: (p.count('/'), p)):
            if d in self.config_dirs:
                kws = list(self.config_dirs[d]['keywords'])
                pri = self.config_dirs[d]['priority']
            else:
                kws = []
                pri = self._next_priority
                self._next_priority += 5
            # 确保目录名始终在关键词列表中（默认关键词）
            leaf_name = d.split('/')[-1]
            if leaf_name not in kws:
                kws.insert(0, leaf_name)
            rules.append({
                'name': d.replace('/', ' / '),
                'priority': pri,
                'match': {
                    'name_contains': kws,
                },
                'target': d,
            })
        return rules

    def _validate(self):
        errors = []
        root = os.path.abspath(os.path.expanduser(self._target_root))
        if not root or not root.strip():
            errors.append('请填写归档根目录')
        # 检查 only_disk 中有多少是叶子目录且未配置关键词
        all_dirs = set(self.matched_dirs + self.only_disk + self.only_config)
        leaf_unconfigured = []
        for d in self.only_disk:
            prefix = d + '/'
            if not any(x.startswith(prefix) for x in all_dirs):
                leaf_unconfigured.append(d)
        if leaf_unconfigured:
            dir_list = '、'.join(leaf_unconfigured[:5])
            if len(leaf_unconfigured) > 5:
                dir_list += ' 等%d个' % len(leaf_unconfigured)
            errors.append('以下目录尚未配置关键词: ' + dir_list)
        return errors

    def _on_save(self):
        self._target_root = os.path.abspath(os.path.expanduser(self.target_var.get()))

        errors = self._validate()
        if errors:
            messagebox.showwarning('配置未完成',
                                   '请完善以下配置项:\n\n' + '\n'.join(errors),
                                   parent=self)
            return

        cfg_path = CONFIG_PATH

        # 读取或创建配置
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (ValueError, IOError):
                config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            config = copy.deepcopy(BUILTIN_DEFAULTS)

        set_profile_rules(config, self._target_root, self._build_rules_list())

        save_dir = os.path.dirname(cfg_path)
        if save_dir and not os.path.exists(save_dir):
            try:
                os.makedirs(save_dir)
            except OSError as e:
                messagebox.showerror('错误', '无法创建目录: ' + str(e), parent=self)
                return

        try:
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except IOError as e:
            messagebox.showerror('错误', '保存失败: ' + str(e), parent=self)
            return

        self.save_status_var.set('已保存到 ' + cfg_path)

        if self.on_save_callback:
            self.on_save_callback(cfg_path, config)

        messagebox.showinfo('完成', '配置已保存到:\n' + cfg_path, parent=self)

    def _on_close(self):
        """关闭窗口 → 如有修改提示保存"""
        if self._dirty:
            answer = messagebox.askyesnocancel(
                '未保存的修改',
                '配置已修改但尚未保存。\n\n'
                '是否保存后再关闭？\n\n'
                '  「是」= 保存并关闭\n'
                '  「否」= 不保存直接关闭\n'
                '  「取消」= 回到窗口',
                parent=self)
            if answer is True:
                self._on_save()
                if not self._dirty:  # 保存成功
                    self.destroy()
            elif answer is False:
                self.destroy()
            # None (取消) → 不关闭
        else:
            self.destroy()
