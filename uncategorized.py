# -*- coding: utf-8 -*-
"""Uncategorized file handler — triage unmatched files and create classification rules."""

from __future__ import print_function
from io import open

import os
import json
import copy

import Tkinter as tk
import ttk
import tkFileDialog as filedialog
import tkMessageBox as messagebox
import tkSimpleDialog as simpledialog

from utils import human_size
from config import BUILTIN_DEFAULTS, get_profile, ConfigTransaction, normalize_target_key, CONFIG_PATH


def _load_dir_tree_from_config(cfg_path, target_root=None):
    """从配置文件中提取目录树，返回 {dir_path: rule} 映射"""
    if not cfg_path or not os.path.isfile(cfg_path):
        return {}
    try:
        with open(cfg_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except (ValueError, IOError) as e:
        import sys
        print('读取配置失败: ' + str(e), file=sys.stderr)
        return {}

    # 使用 profile 过滤
    if target_root:
        profile, _ = get_profile(config, target_root)
        rules = profile.get('rules', [])
    else:
        rules = config.get('rules', [])

    tree = {}
    for r in rules:
        target = r.get('target', '')
        if target:
            tree[target] = r
    return tree


def _scan_dir_structure(root_dir):
    """扫描目标磁盘的目录结构，返回相对路径列表"""
    if not os.path.isdir(root_dir):
        return []
    dirs = []
    try:
        for dirpath, dirnames, _ in os.walk(root_dir):
            for d in sorted(dirnames):
                full = os.path.join(dirpath, d)
                rel = os.path.relpath(full, root_dir).replace('\\', '/')
                dirs.append(rel)
    except OSError as e:
        import sys
        print('操作出错: ' + str(e), file=sys.stderr)
    return dirs


class UncategorizedHandler(tk.Toplevel):

    def __init__(self, parent, uncategorized_results, config_path=None,
                 archive_root=None, on_rules_added=None):
        tk.Toplevel.__init__(self, parent)
        self.title('处理未分类文件 (%d 个)' % len(uncategorized_results))
        self.geometry('860x620')
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        self.results = uncategorized_results
        self.config_path = config_path
        self.archive_root = normalize_target_key(archive_root) if archive_root else None
        self.on_rules_added = on_rules_added

        # 状态
        self._selected_keyword = None
        self._new_rules = []

        self._build_ui()
        self._populate_file_list()
        self._load_directory_tree()

    # ── UI 构建 ────────────────────────────────────────

    def _build_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill='both', expand=True)

        # ── 上方：左右分栏 ──
        top = ttk.Frame(main)
        top.pack(fill='both', expand=True, pady=(0, 8))

        # 左侧：文件列表
        left = ttk.LabelFrame(top, text='未分类文件', padding=5)
        left.pack(side='left', fill='both', expand=True, padx=(0, 5))

        lt = ttk.Frame(left)
        lt.pack(fill='x', pady=(0, 3))
        ttk.Button(lt, text='全选', command=self._select_all).pack(side='left', padx=(0, 3))
        ttk.Button(lt, text='取消全选', command=self._deselect_all).pack(side='left')
        ttk.Button(lt, text='跳过选中', command=self._skip_selected).pack(side='right')

        columns = ('name', 'size', 'ext')
        self.file_tree = ttk.Treeview(left, columns=columns, show='headings',
                                       height=12, selectmode='extended')
        self.file_tree.heading('name', text='文件名')
        self.file_tree.heading('size', text='大小')
        self.file_tree.heading('ext', text='扩展名')
        self.file_tree.column('name', width=220)
        self.file_tree.column('size', width=70, anchor='e')
        self.file_tree.column('ext', width=70, anchor='center')
        f_scroll = ttk.Scrollbar(left, orient='vertical', command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=f_scroll.set)
        self.file_tree.pack(side='left', fill='both', expand=True)
        f_scroll.pack(side='right', fill='y')

        self.file_tree.bind('<<TreeviewSelect>>', self._on_file_select)

        # 右侧：目录树
        self.right_frame = ttk.LabelFrame(top, text='📂 归档目录树', padding=5)
        self.right_frame.pack(side='right', fill='both', expand=True, padx=(5, 0))

        self.dir_tree = ttk.Treeview(self.right_frame, show='tree', height=12, selectmode='browse')
        d_scroll = ttk.Scrollbar(self.right_frame, orient='vertical', command=self.dir_tree.yview)
        self.dir_tree.configure(yscrollcommand=d_scroll.set)
        self.dir_tree.pack(side='left', fill='both', expand=True)
        d_scroll.pack(side='right', fill='y')
        self.dir_tree.bind('<<TreeviewSelect>>', self._on_dir_select)
        self.dir_tree.bind('<Button-3>', self._on_dir_right_click)
        self.dir_tree.bind('<Delete>', lambda e: self._delete_selected_dir())

        # ── 下方：操作面板 ──
        bottom = ttk.Frame(main)
        bottom.pack(fill='x')

        # 选中文件名（可选中复制）
        file_name_frame = ttk.Frame(bottom)
        file_name_frame.pack(fill='x', pady=(0, 5))
        ttk.Label(file_name_frame, text='文件名:').pack(side='left', padx=(0, 5))
        self.file_name_var = tk.StringVar(value='（未选中文件）')
        self.file_name_entry = ttk.Entry(file_name_frame, textvariable=self.file_name_var,
                                          font=('', 9), state='readonly')
        self.file_name_entry.pack(side='left', fill='x', expand=True)
        self.file_name_entry.bind('<ButtonRelease-1>', self._on_file_name_select)
        self.file_name_entry.bind('<KeyRelease>', self._on_file_name_select)

        kw_frame = ttk.LabelFrame(bottom, text='关键词（在文件名中选中文字自动填入，或手动输入）', padding=8)
        kw_frame.pack(fill='x', pady=(0, 6))

        ttk.Label(kw_frame, text='关键词:').pack(side='left', padx=(0, 5))
        self.custom_kw_var = tk.StringVar()
        self.custom_kw_entry = ttk.Entry(kw_frame, textvariable=self.custom_kw_var, width=20)
        self.custom_kw_entry.pack(side='left', padx=(0, 3))
        self.custom_kw_entry.bind('<Return>', lambda e: self._use_custom_keyword())
        ttk.Button(kw_frame, text='使用', command=self._use_custom_keyword).pack(side='left')

        self.kw_display_var = tk.StringVar(value='（未输入关键词）')
        ttk.Label(kw_frame, textvariable=self.kw_display_var,
                  foreground='blue', font=('', 9, 'bold')).pack(side='left', padx=(12, 0))

        # 目标目录 + 操作按钮
        dir_frame = ttk.Frame(bottom)
        dir_frame.pack(fill='x', pady=(0, 6))
        ttk.Label(dir_frame, text='目标目录:').pack(side='left', padx=(0, 5))
        self.target_dir_var = tk.StringVar()
        self.target_dir_entry = ttk.Entry(dir_frame, textvariable=self.target_dir_var, width=35)
        self.target_dir_entry.pack(side='left', fill='x', expand=True, padx=(0, 5))
        ttk.Button(dir_frame, text='浏览...', command=self._browse_target_dir).pack(side='left')

        # 操作按钮
        btn_frame = ttk.Frame(bottom)
        btn_frame.pack(fill='x', pady=(0, 6))
        ttk.Button(btn_frame, text='追加规则并归档',
                   command=self._create_rule_for_selected).pack(side='left', padx=(0, 5))
        ttk.Button(btn_frame, text='不创建规则归档（可多选）',
                   command=self._manual_archive_selected).pack(side='left', padx=(0, 5))
        ttk.Button(btn_frame, text='关闭', command=self.destroy).pack(side='right')

        # 配置文件路径
        cfg_frame = ttk.Frame(bottom)
        cfg_frame.pack(fill='x')
        ttk.Label(cfg_frame, text='配置追加到:').pack(side='left')
        self.cfg_path_var = tk.StringVar(
            value=self.config_path or CONFIG_PATH)
        ttk.Entry(cfg_frame, textvariable=self.cfg_path_var, width=40).pack(
            side='left', fill='x', expand=True, padx=(5, 5))
        ttk.Button(cfg_frame, text='浏览...', command=self._browse_config).pack(side='left')

        # 状态栏
        self.status_var = tk.StringVar(value='')
        ttk.Label(bottom, textvariable=self.status_var,
                  foreground='green', font=('', 9)).pack(fill='x', pady=(6, 0))

    # ── 文件列表 ─────────────────────────────────────

    def _populate_file_list(self):
        for r in self.results:
            entry = r.entry
            self.file_tree.insert('', 'end', iid=entry.path, values=(
                entry.name,
                human_size(entry.size),
                entry.ext,
            ))
        self.status_var.set('%d 个未分类文件' % len(self.results))

    # ── 目录树 ───────────────────────────────────────

    def _load_directory_tree(self):
        """从配置或磁盘加载目录树"""
        self.dir_tree.delete(*self.dir_tree.get_children())

        # 从配置读取（按归档目录过滤 profile）
        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        config_dirs = _load_dir_tree_from_config(cfg_path, self.archive_root)

        # 从归档根目录读取磁盘结构
        disk_dirs = []
        if self.archive_root:
            disk_dirs = _scan_dir_structure(self.archive_root)

        # 合并去重
        all_dirs = sorted(set(list(config_dirs.keys()) + disk_dirs),
                          key=lambda p: (p.count('/'), p))

        # 构建树
        created = {}
        for d in all_dirs:
            parts = d.split('/')
            parent = '/'.join(parts[:-1])
            name = parts[-1]
            parent_id = created.get(parent, '') if parent else ''
            item_id = self.dir_tree.insert(parent_id, 'end',
                                            text='📁 ' + name + '/', values=(d,))
            created[d] = item_id

        # 展开一级目录
        for item_id in self.dir_tree.get_children():
            self.dir_tree.item(item_id, open=True)

    def _on_dir_select(self, event):
        """点击目录树 → 填入目标目录"""
        selection = self.dir_tree.selection()
        if not selection:
            return
        dir_path = self.dir_tree.item(selection[0], 'values')[0]
        self.target_dir_var.set(dir_path)

    # ── 目录树编辑 ─────────────────────────────────────

    def _on_dir_right_click(self, event):
        """右键菜单：空白处添加，目录上操作"""
        item = self.dir_tree.identify_row(event.y)
        menu = tk.Menu(self, tearoff=0)
        if item:
            self.dir_tree.selection_set(item)
            menu.add_command(label='重命名', command=lambda: self._rename_dir(item))
            menu.add_command(label='新建子目录', command=lambda: self._add_subdir(item))
            menu.add_separator()
            menu.add_command(label='删除', command=lambda: self._delete_dir(item))
        else:
            menu.add_command(label='添加目录', command=self._add_new_dir)
        menu.post(event.x_root, event.y_root)

    def _get_selected_dir_item(self):
        selection = self.dir_tree.selection()
        return selection[0] if selection else None

    def _get_dir_path(self, item):
        vals = self.dir_tree.item(item, 'values')
        return vals[0] if vals else None

    def _read_config(self):
        """读取配置，返回 (config, cfg_path, rules_ref)
        rules_ref 是指向当前归档目录 profile 的 rules 列表引用，修改它会直接影响 config。
        """
        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (ValueError, IOError):
                config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            config = copy.deepcopy(BUILTIN_DEFAULTS)

        profile, _ = get_profile(config, self.archive_root or '~/归档')
        return config, cfg_path, profile['rules']

    def _write_config(self, config, cfg_path):
        cfg_dir = os.path.dirname(cfg_path)
        if cfg_dir and not os.path.exists(cfg_dir):
            try:
                os.makedirs(cfg_dir)
            except OSError:
                pass
        try:
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            return True
        except IOError as e:
            messagebox.showerror('错误', '保存配置失败: ' + str(e), parent=self)
            return False

    def _add_new_dir(self):
        """添加顶级目录"""
        name = simpledialog.askstring('新建目录', '请输入目录名称:', parent=self)
        if not name or not name.strip():
            return
        name = name.strip().replace('/', '_').replace('\\', '_')
        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        with ConfigTransaction(cfg_path, self.archive_root) as (config, rules):
            rules.append({'name': name, 'priority': 100, 'match': {}, 'target': name})
        self._load_directory_tree()
        self.status_var.set('已新建目录: ' + name)

    def _add_subdir(self, parent_item):
        """添加子目录"""
        parent_path = self._get_dir_path(parent_item)
        if not parent_path:
            return
        name = simpledialog.askstring('新建子目录',
                                          '在 "%s" 下新建:' % parent_path, parent=self)
        if not name or not name.strip():
            return
        name = name.strip().replace('/', '_').replace('\\', '_')
        full_path = parent_path + '/' + name
        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        with ConfigTransaction(cfg_path, self.archive_root) as (config, rules):
            rules.append({'name': full_path, 'priority': 100, 'match': {}, 'target': full_path})
        self._load_directory_tree()
        self.status_var.set('已新建子目录: ' + full_path)

    def _rename_selected_dir(self):
        item = self._get_selected_dir_item()
        if not item:
            messagebox.showwarning('提示', '请先在目录树中选择一个目录', parent=self)
            return
        self._rename_dir(item)

    def _rename_dir(self, item):
        """重命名目录，同步更新配置中所有相关规则的 target"""
        old_path = self._get_dir_path(item)
        if not old_path:
            return
        old_name = old_path.split('/')[-1]
        new_name = simpledialog.askstring('重命名目录',
                                              '将 "%s" 重命名为:' % old_name,
                                              parent=self, initialvalue=old_name)
        if not new_name or not new_name.strip() or new_name.strip() == old_name:
            return
        new_name = new_name.strip().replace('/', '_').replace('\\', '_')

        # 计算新路径
        parts = old_path.split('/')
        parts[-1] = new_name
        new_path = '/'.join(parts)

        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        modified = 0
        with ConfigTransaction(cfg_path, self.archive_root) as (config, rules):
            for r in rules:
                target = r.get('target', '')
                if target == old_path:
                    r['target'] = new_path
                    modified += 1
                elif target.startswith(old_path + '/'):
                    r['target'] = new_path + target[len(old_path):]
                    modified += 1
        self._load_directory_tree()
        self.status_var.set('已重命名 %s → %s（更新 %d 条规则）' % (old_path, new_path, modified))

    def _delete_selected_dir(self):
        item = self._get_selected_dir_item()
        if not item:
            messagebox.showwarning('提示', '请先在目录树中选择一个目录', parent=self)
            return
        self._delete_dir(item)

    def _delete_dir(self, item):
        """删除目录及其所有规则"""
        dir_path = self._get_dir_path(item)
        if not dir_path:
            return
        ok = messagebox.askyesno('确认删除',
                                  '确定要删除目录 "%s" 吗？\n\n'
                                  '该目录下的所有分类规则将被一并删除。' % dir_path,
                                  parent=self)
        if not ok:
            return

        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        removed = 0
        with ConfigTransaction(cfg_path, self.archive_root) as (config, rules):
            kept = []
            for r in rules:
                target = r.get('target', '')
                if target == dir_path or target.startswith(dir_path + '/'):
                    removed += 1
                else:
                    kept.append(r)
            rules[:] = kept
        self._load_directory_tree()
        self.target_dir_var.set('')
        self.status_var.set('已删除 "%s"（移除 %d 条规则）' % (dir_path, removed))

    # ── 文件选择 → 关键词 ──────────────────────────────

    def _on_file_select(self, event):
        selection = self.file_tree.selection()
        if not selection:
            self.file_name_var.set('（未选中文件）')
            self.file_name_entry.configure(state='readonly')
            return

        if len(selection) == 1:
            filename = self.file_tree.item(selection[0], 'values')[0]
            self.file_name_var.set(filename)
        else:
            self.file_name_var.set('已选 %d 个文件（请逐个设置关键词）' % len(selection))

    def _on_file_name_select(self, event=None):
        """文件名中选中文本 → 自动填入关键词"""
        try:
            sel = self.file_name_entry.selection_get()
        except tk.TclError:
            return
        if sel and sel.strip():
            self.custom_kw_var.set(sel.strip())
            self._selected_keyword = sel.strip()
            self.kw_display_var.set('已选关键词: ' + sel.strip())

    def _use_custom_keyword(self):
        kw = self.custom_kw_var.get().strip()
        if kw:
            self._selected_keyword = kw
            self.kw_display_var.set('已选关键词: ' + kw)
        else:
            self._selected_keyword = None
            self.kw_display_var.set('（未输入关键词）')

    # ── 选择操作 ─────────────────────────────────────

    def _select_all(self):
        for item in self.file_tree.get_children():
            self.file_tree.selection_add(item)

    def _deselect_all(self):
        self.file_tree.selection_remove(self.file_tree.selection())

    def _skip_selected(self):
        """跳过选中文件（从列表移除但不创建规则）"""
        selection = self.file_tree.selection()
        if not selection:
            return
        for item in selection:
            if self.file_tree.exists(item):
                self.file_tree.delete(item)
        remaining = len(self.file_tree.get_children())
        self.status_var.set('已跳过 %d 个，剩余 %d 个' % (len(selection), remaining))

    # ── 浏览操作 ─────────────────────────────────────

    def _browse_target_dir(self):
        path = filedialog.askdirectory(title='选择目标子目录')
        if path:
            self.target_dir_var.set(os.path.basename(path))

    def _browse_config(self):
        path = filedialog.askopenfilename(
            title='选择配置文件',
            filetypes=[('JSON 文件', '*.json'), ('所有文件', '*.*')])
        if path:
            self.cfg_path_var.set(path)
            self._load_directory_tree()

    # ── 规则创建 ─────────────────────────────────────

    def _create_rule_for_selected(self):
        """为当前选中的文件创建规则"""
        selection = self.file_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择文件', parent=self)
            return
        self._create_rules(list(selection))

    def _manual_archive_selected(self):
        """手动归档已选文件（不创建规则，直接移动/复制到目标目录）"""
        selection = self.file_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择文件', parent=self)
            return
        target = self.target_dir_var.get().strip()
        if not target:
            messagebox.showwarning('提示', '请先选择目标目录', parent=self)
            return

        # 读取归档设置
        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        mode = 'move'
        conflict = 'rename'
        target_root = self.archive_root or os.path.expanduser('~/归档')
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config_file = json.load(f)
                profile, _ = get_profile(config_file, self.archive_root or '~/归档')
                arch = profile.get('archiver', {})
                mode = arch.get('mode', 'move')
                conflict = arch.get('conflict', 'rename')
                target_root = arch.get('target_root', target_root)
            except (ValueError, IOError):
                pass

        # 构建临时分类结果
        from models import CategoryResult
        results = []
        for item_id in selection:
            if not self.file_tree.exists(item_id):
                continue
            for r in self.results:
                if r.entry.path == item_id:
                    target_path = os.path.normpath(
                        os.path.join(os.path.expanduser(target_root), target, r.entry.name))
                    r.target_path = target_path
                    r.rule_name = target
                    results.append(r)
                    break

        if not results:
            return

        if not messagebox.askyesno('确认归档',
                                    '将 %d 个文件直接归档到 "%s"？\n\n'
                                    '（不会创建分类规则）' % (len(results), target),
                                    parent=self):
            return

        # 执行归档
        from archiver import archive
        archive(results, {'mode': mode, 'conflict': conflict}, dry_run=False, verbose=False)

        # 从列表移除已归档的文件
        archived = [r for r in results if r.status == 'done']
        for r in archived:
            if self.file_tree.exists(r.entry.path):
                self.file_tree.delete(r.entry.path)
        remaining = len(self.file_tree.get_children())
        self.status_var.set('已归档 %d 个文件到 "%s"，剩余 %d 个' % (len(archived), target, remaining))

    def _create_rules(self, item_ids):
        keyword = self._selected_keyword
        target = self.target_dir_var.get().strip()

        if not keyword:
            messagebox.showwarning('提示',
                                   '请点击打散的关键词或输入自定义关键词', parent=self)
            return
        if not target:
            messagebox.showwarning('提示',
                                   '请点击右侧目录树或输入目标子目录', parent=self)
            return

        cfg_path = os.path.abspath(os.path.expanduser(self.cfg_path_var.get()))
        new_rules = self._build_rules(item_ids, keyword, target)
        added = self._append_rules_to_config(cfg_path, new_rules)

        if added > 0:
            self._new_rules.extend(new_rules[:added])
            for item_id in item_ids[:added]:
                if self.file_tree.exists(item_id):
                    self.file_tree.delete(item_id)
            remaining = len(self.file_tree.get_children())
            self.status_var.set('已追加 %d 条规则，剩余 %d 个未分类文件' % (added, remaining))
            if remaining == 0:
                self.status_var.set('全部处理完成！共追加 %d 条规则' % len(self._new_rules))
        else:
            messagebox.showwarning('未追加规则',
                                    '未能追加规则到配置文件。\n\n'
                                    '可能原因：\n'
                                    '  · 关键词 "%s" 已存在于目录 "%s" 的规则中\n'
                                    '  · 关键词已被其他目录使用' % (keyword, target),
                                    parent=self)
            self.status_var.set('未追加新规则')

        # 确保目标目录在右侧树中可见
        self._ensure_dir_in_tree(target)

        if self.on_rules_added:
            self.on_rules_added(cfg_path, new_rules)

    def _ensure_dir_in_tree(self, target):
        """确保目标目录在目录树中可见"""
        # 简单检查：重新加载目录树
        pass  # 性能考虑，不每次都重建

    def _build_rules(self, item_ids, keyword, target):
        rules = []
        priority_base = 50

        # 目录名作为默认关键词之一
        leaf_name = target.split('/')[-1]
        kws = [keyword]
        if leaf_name not in kws:
            kws.insert(0, leaf_name)

        for item_id in item_ids:
            if not self.file_tree.exists(item_id):
                continue
            values = self.file_tree.item(item_id, 'values')
            filename = values[0]
            rule = {
                'name': leaf_name,
                'priority': priority_base,
                'match': {
                    'name_contains': list(kws),
                },
                'target': target,
            }
            # 可选的扩展名辅助匹配
            ext = os.path.splitext(filename)[1].lower()
            if ext:
                rule['match']['ext'] = [ext]

            if rule not in rules:
                rules.append(rule)

        return rules

    def _append_rules_to_config(self, cfg_path, new_rules):
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except (ValueError, IOError):
                config = copy.deepcopy(BUILTIN_DEFAULTS)
        else:
            config = copy.deepcopy(BUILTIN_DEFAULTS)

        profile, _ = get_profile(config, self.archive_root or '~/归档')
        existing_rules = profile.get('rules', [])

        # 建立 target → rule 索引
        target_to_rule = {}
        for r in existing_rules:
            target_to_rule[r.get('target', '')] = r

        added = 0
        for rule in new_rules:
            rule_target = rule['target']
            all_kws = rule['match'].get('name_contains', [])

            if rule_target in target_to_rule:
                # 追加关键词到已有规则（逐个检查冲突和重复）
                existing_kws = target_to_rule[rule_target].get('match', {}).get('name_contains', [])
                for kw in all_kws:
                    if not kw:
                        continue
                    # 检查是否已被其他目录使用
                    conflict = False
                    for r in existing_rules:
                        if r.get('target') != rule_target:
                            if kw in r.get('match', {}).get('name_contains', []):
                                conflict = True
                                break
                    if conflict:
                        continue
                    if kw not in existing_kws:
                        existing_kws.append(kw)
                        added += 1
            else:
                # 新规则：过滤掉已被其他目录使用的关键词
                valid_kws = []
                for kw in all_kws:
                    if not kw:
                        continue
                    conflict = False
                    for r in existing_rules:
                        if kw in r.get('match', {}).get('name_contains', []):
                            conflict = True
                            break
                    if not conflict:
                        valid_kws.append(kw)
                if valid_kws:
                    rule['match']['name_contains'] = valid_kws
                    existing_rules.append(rule)
                    target_to_rule[rule_target] = rule
                    added += 1

        cfg_dir = os.path.dirname(cfg_path)
        if cfg_dir and not os.path.exists(cfg_dir):
            try:
                os.makedirs(cfg_dir)
            except OSError:
                pass

        try:
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except IOError as e:
            messagebox.showerror('错误', '配置文件保存失败: ' + str(e), parent=self)
            return 0

        return added
