# -*- coding: utf-8 -*-
"""Tkinter GUI — main window for file scanning, classification, and archive operations."""

from io import open

import os
import sys
import threading
import webbrowser

import Tkinter as tk
import ttk
import tkFileDialog as filedialog
import tkMessageBox as messagebox

from i18n import APP_NAME, APP_VERSION
from config import load_config, apply_cli_overrides, get_profile, STATE_PATH
from models import ARCHIVE_MODES, CONFLICT_MODES, ARCHIVE_MODE_LABELS, CONFLICT_MODE_LABELS


class StdoutRedirector(object):
    """将 print 输出重定向到 Tkinter Text 控件"""

    def __init__(self, text_widget):
        self.text_widget = text_widget
        self.linebuf = ''

    def write(self, s):
        # Tkinter 的 insert 不支持完整的 ANSI 转义，移除颜色码
        import re
        s = re.sub(r'\033\[[0-9;]*m', '', s)
        self.text_widget.insert('end', s)
        self.text_widget.see('end')
        self.text_widget.update_idletasks()

    def flush(self):
        pass


class FileSorterGUI(object):
    """文件分类归档工具 GUI"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(APP_NAME + ' ' + APP_VERSION)
        self.root.geometry('780x800')
        self.root.minsize(640, 480)

        # 将 tkinter 回调中的未捕获异常重定向到日志窗口
        self.root.report_callback_exception = self._handle_tk_exception

        # 状态文件路径
        self._state_path = STATE_PATH

        # 源目录列表
        self.source_dirs = []

        # 执行状态
        self._running = False
        self._thread = None
        self._last_results = None  # 最近一次扫描分类结果
        self._scan_target = None   # 扫描时的目标目录
        self._scan_config = None   # 扫描时的配置
        self._last_archived = []   # 最近一次归档成功的记录，用于撤销

        self._build_ui()
        self._load_defaults()
        self._load_state()

    # ── UI 构建 ────────────────────────────────────────

    def _build_ui(self):
        # 主容器
        main_frame = ttk.Frame(self.root, padding=6)
        main_frame.pack(fill='both', expand=True)

        # ── 源目录区域 ──
        src_frame = ttk.LabelFrame(main_frame, text='源目录', padding=5)
        src_frame.pack(fill='x', pady=(0, 4))

        src_top = ttk.Frame(src_frame)
        src_top.pack(fill='x')

        self.src_listbox = tk.Listbox(src_top, height=3, selectmode='extended')
        self.src_listbox.pack(side='left', fill='x', expand=True)

        src_btn_frame = ttk.Frame(src_top)
        src_btn_frame.pack(side='right', padx=(5, 0))
        ttk.Button(src_btn_frame, text='添加', command=self._add_source).pack(fill='x', pady=(0, 3))
        ttk.Button(src_btn_frame, text='移除', command=self._remove_source).pack(fill='x')

        # ── 目标目录区域 ──
        tgt_frame = ttk.LabelFrame(main_frame, text='目标目录', padding=5)
        tgt_frame.pack(fill='x', pady=(0, 4))

        tgt_inner = ttk.Frame(tgt_frame)
        tgt_inner.pack(fill='x')
        self.target_var = tk.StringVar(value=os.path.expanduser('~/归档'))
        self.target_entry = ttk.Entry(tgt_inner, textvariable=self.target_var)
        self.target_entry.pack(side='left', fill='x', expand=True)
        ttk.Button(tgt_inner, text='浏览...', command=self._browse_target).pack(side='right', padx=(5, 0))

        # ── 选项区域 ──
        opt_frame = ttk.LabelFrame(main_frame, text='归档选项', padding=5)
        opt_frame.pack(fill='x', pady=(0, 4))

        opt_grid = ttk.Frame(opt_frame)
        opt_grid.pack(fill='x')

        # 归档模式（中文标签，内部英文键值）
        self._mode_labels = [ARCHIVE_MODE_LABELS[k] for k in ARCHIVE_MODES]
        self._mode_label_to_key = {v: k for k, v in ARCHIVE_MODE_LABELS.items()}
        ttk.Label(opt_grid, text='归档模式:').grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.mode_var = tk.StringVar(value=ARCHIVE_MODE_LABELS['move'])
        mode_combo = ttk.Combobox(opt_grid, textvariable=self.mode_var,
                                  values=self._mode_labels, state='readonly', width=10)
        mode_combo.grid(row=0, column=1, sticky='w', padx=(0, 15))

        # 冲突处理（中文标签，内部英文键值）
        self._conflict_labels = [CONFLICT_MODE_LABELS[k] for k in CONFLICT_MODES]
        self._conflict_label_to_key = {v: k for k, v in CONFLICT_MODE_LABELS.items()}
        ttk.Label(opt_grid, text='冲突处理:').grid(row=0, column=2, sticky='w', padx=(0, 5))
        self.conflict_var = tk.StringVar(value=CONFLICT_MODE_LABELS['rename'])
        conflict_combo = ttk.Combobox(opt_grid, textvariable=self.conflict_var,
                                      values=self._conflict_labels, state='readonly', width=10)
        conflict_combo.grid(row=0, column=3, sticky='w', padx=(0, 15))

        # 最大深度
        ttk.Label(opt_grid, text='最大深度:').grid(row=0, column=4, sticky='w', padx=(0, 5))
        self.depth_var = tk.StringVar(value='0')
        depth_spin = ttk.Spinbox(opt_grid, textvariable=self.depth_var,
                                 from_=0, to=999, width=6)
        depth_spin.grid(row=0, column=5, sticky='w')
        ttk.Label(opt_grid, text='（0=不限  1=当前目录  2=下一层  …）').grid(
            row=0, column=6, sticky='w', padx=(2, 0))

        # keep_structure
        opt_row2 = ttk.Frame(opt_frame)
        opt_row2.pack(fill='x', pady=(5, 0))
        self.keep_struct_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_row2, text='保留原始目录结构（源目录的子目录层级也会复制到目标）',
                        variable=self.keep_struct_var).pack(side='left')

        # ── 配置文件区域 ──
        cfg_frame = ttk.LabelFrame(main_frame, text='配置文件', padding=5)
        cfg_frame.pack(fill='x', pady=(0, 4))

        cfg_inner = ttk.Frame(cfg_frame)
        cfg_inner.pack(fill='x')
        self.auto_config_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(cfg_inner, text='自动检测', variable=self.auto_config_var).pack(side='left')

        ttk.Label(cfg_inner, text='  自定义:').pack(side='left')
        self.config_var = tk.StringVar()
        self.config_entry = ttk.Entry(cfg_inner, textvariable=self.config_var, width=40)
        self.config_entry.pack(side='left', fill='x', expand=True, padx=(5, 5))
        ttk.Button(cfg_inner, text='浏览...', command=self._browse_config).pack(side='right')

        # ── 日志 + 分类结果（Notebook 双标签） ──
        self.result_panel = ttk.Notebook(main_frame)
        self.result_panel.pack(fill='both', expand=True, pady=(0, 4))

        # 标签 1: 执行日志
        log_tab = ttk.Frame(self.result_panel)
        self.result_panel.add(log_tab, text='执行日志')

        self.log_text = tk.Text(log_tab, wrap='word', font=('Consolas', 9))
        log_scrollbar = ttk.Scrollbar(log_tab, orient='vertical', command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scrollbar.set)
        self.log_text.pack(side='left', fill='both', expand=True)
        log_scrollbar.pack(side='right', fill='y')

        # 日志颜色标签
        self.log_text.tag_configure('scan', foreground='#1565C0')
        self.log_text.tag_configure('classify', foreground='#2E7D32')
        self.log_text.tag_configure('archive', foreground='#E65100')
        self.log_text.tag_configure('error', foreground='#C62828')
        self.log_text.tag_configure('info', foreground='#333333')
        self.log_text.tag_configure('title', foreground='#000000',
                                     font=('Consolas', 9, 'bold'))

        # 标签 2: 分类结果
        result_tab = ttk.Frame(self.result_panel)
        self.result_panel.add(result_tab, text='分类结果')

        self.result_tree = ttk.Treeview(result_tab, show='tree', selectmode='browse')
        r_scroll = ttk.Scrollbar(result_tab, orient='vertical', command=self.result_tree.yview)
        self.result_tree.configure(yscrollcommand=r_scroll.set)
        self.result_tree.pack(side='left', fill='both', expand=True)
        r_scroll.pack(side='right', fill='y')

        # 标签 3: 重复文件
        dup_tab = ttk.Frame(self.result_panel)
        self.result_panel.add(dup_tab, text='重复文件')

        self.dup_tree = ttk.Treeview(dup_tab, show='tree', selectmode='extended')
        d_scroll = ttk.Scrollbar(dup_tab, orient='vertical', command=self.dup_tree.yview)
        self.dup_tree.configure(yscrollcommand=d_scroll.set)
        self.dup_tree.pack(side='left', fill='both', expand=True)
        d_scroll.pack(side='right', fill='y')
        self.dup_tree.tag_configure('newest', foreground='#2E7D32',
                                     font=('', 9, 'bold'))
        self.dup_tree.tag_configure('deleted', foreground='#C62828')
        self.dup_tree.bind('<Button-3>', self._on_dup_right_click)
        self.dup_tree.bind('<Delete>', self._delete_dup_files)

        # ── 进度条 ──
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            main_frame, variable=self.progress_var,
            mode='determinate', maximum=100)
        self.progress_bar.pack(fill='x', pady=(0, 4))

        # ── 底部按钮 ──
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill='x')

        self.dry_btn = ttk.Button(btn_frame, text='扫描分类', command=self._scan_classify)
        self.dry_btn.pack(side='left', padx=(0, 5))
        self.dup_btn = ttk.Button(btn_frame, text='查找重复', command=self._find_duplicates)
        self.dup_btn.pack(side='left', padx=(0, 5))
        self.run_btn = ttk.Button(btn_frame, text='开始归档', command=self._start_archive,
                                  state='disabled')
        self.run_btn.pack(side='left', padx=(0, 5))
        self.undo_btn = ttk.Button(btn_frame, text='撤销归档', command=self._undo_archive,
                                   state='disabled')
        self.undo_btn.pack(side='left', padx=(0, 5))
        ttk.Button(btn_frame, text='初始设置', command=self._open_wizard).pack(side='left', padx=(0, 5))
        ttk.Button(btn_frame, text='清空日志', command=self._clear_log).pack(side='left')
        ttk.Button(btn_frame, text='退出', command=self.root.quit).pack(side='right')

    # ── 默认值 ─────────────────────────────────────────

    def _load_defaults(self):
        """加载默认配置"""
        self._log(APP_NAME + ' ' + APP_VERSION + '\n', 'title')
        self._log('=' * 50 + '\n', 'info')
        self._log('请添加源目录 → 点击「扫描分类」→ 确认分类结果后点击「开始归档」\n\n', 'info')

    def _handle_tk_exception(self, exc_type, exc_val, exc_tb):
        """tkinter 回调未捕获异常的全局处理"""
        import traceback
        msg = ''.join(traceback.format_exception(exc_type, exc_val, exc_tb))
        self._log('\n[异常] tkinter 回调出错:\n' + msg + '\n', 'error')

    def _log(self, msg, tag='info'):
        """向日志窗口插入带颜色标签的文本"""
        self.log_text.insert('end', msg, tag)
        self.log_text.see('end')
        self.log_text.update_idletasks()

    # ── 目录操作 ───────────────────────────────────────

    def _add_source(self):
        path = filedialog.askdirectory(title='选择源目录')
        if path:
            expanded = os.path.abspath(os.path.expanduser(path))
            if expanded not in self.source_dirs:
                self.source_dirs.append(expanded)
                self.src_listbox.insert('end', expanded)
                self._save_state()

    def _remove_source(self):
        selected = self.src_listbox.curselection()
        for idx in reversed(selected):
            del self.source_dirs[idx]
            self.src_listbox.delete(idx)
        if selected:
            self._save_state()

    # ── 状态持久化 ───────────────────────────────────

    def _save_state(self):
        """保存源目录列表到状态文件"""
        import json
        state_dir = os.path.dirname(self._state_path)
        try:
            if not os.path.exists(state_dir):
                os.makedirs(state_dir)
            with open(self._state_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'source_dirs': self.source_dirs,
                    'target_dir': self.target_var.get(),
                }, f, ensure_ascii=False, indent=2)
        except (IOError, OSError):
            pass

    def _load_state(self):
        """从状态文件恢复上次的源目录列表"""
        import json
        try:
            with open(self._state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
        except (IOError, ValueError):
            return

        for d in state.get('source_dirs', []):
            if os.path.isdir(d) and d not in self.source_dirs:
                self.source_dirs.append(d)
                self.src_listbox.insert('end', d)

        saved_target = state.get('target_dir', '')
        if saved_target:
            self.target_var.set(saved_target)

    def _browse_target(self):
        path = filedialog.askdirectory(title='选择目标归档目录')
        if path:
            self.target_var.set(os.path.abspath(os.path.expanduser(path)))
            self._save_state()

    def _browse_config(self):
        path = filedialog.askopenfilename(
            title='选择配置文件',
            filetypes=[('JSON 文件', '*.json'), ('所有文件', '*.*')])
        if path:
            self.config_var.set(path)

    def _clear_log(self):
        self.log_text.delete('1.0', 'end')
        self.result_tree.delete(*self.result_tree.get_children())
        self.progress_var.set(0)
        self._last_results = None
        self._scan_config = None
        self._scan_target = None
        self.run_btn['state'] = 'disabled'
        self.run_btn.configure(text='开始归档')
        self.undo_btn['state'] = 'disabled'
        self.undo_btn.configure(text='撤销归档')
        self._last_archived = []

    def _populate_results_tree(self, results):
        """将分类结果填入树形面板，按 目录→文件 组织"""
        self.result_tree.delete(*self.result_tree.get_children())

        # 按类别分组（排除未分类）
        groups = {}
        for r in results:
            cat = r.rule_name or '未分类'
            if cat == '未分类':
                continue
            groups.setdefault(cat, []).append(r.entry.name)

        for cat in sorted(groups.keys()):
            files = groups[cat]
            cat_id = self.result_tree.insert('', 'end',
                text='📁 %s (%d)' % (cat, len(files)), open=True)
            for fname in sorted(files):
                self.result_tree.insert(cat_id, 'end',
                    text='  📄 ' + fname)

    # ── 执行逻辑 ───────────────────────────────────────

    def _validate(self):
        """验证输入，返回错误信息列表"""
        errors = []
        # 确保 listbox 与 source_dirs 同步
        if not self.source_dirs:
            self.source_dirs = list(self.src_listbox.get(0, 'end'))
        if not self.source_dirs:
            errors.append('请至少添加一个源目录')
        # 验证源目录是否存在
        for src in self.source_dirs:
            if not os.path.isdir(src):
                errors.append('源目录不存在: ' + src)
        target = os.path.abspath(os.path.expanduser(self.target_var.get()))
        if not target:
            errors.append('请指定目标归档目录')
        return errors, target

    def _build_config(self, target):

        class FakeArgs(object):
            pass

        args = FakeArgs()
        args.target = target
        args.mode = self._mode_label_to_key.get(self.mode_var.get(), 'move')
        args.conflict = self._conflict_label_to_key.get(self.conflict_var.get(), 'rename')
        args.max_depth = int(self.depth_var.get())
        args.verbose = True
        args.quiet = False
        args.config = self.config_var.get() or None
        args.project_config = None

        config = load_config(
            user_config_path=args.config,
            project_config_path=None,
        )
        config = apply_cli_overrides(config, args)

        # 按归档目标目录加载对应 profile 的规则和设置
        profile, _ = get_profile(config, target)
        config['rules'] = profile.get('rules', [])
        config['archiver'] = profile.get('archiver', config.get('archiver', {}))

        # GUI 覆盖: keep_structure
        if self.keep_struct_var.get():
            config['archiver']['keep_structure'] = True

        return config, args

    def _run_scan_classify(self):
        """后台：扫描 + 分类"""
        self._last_results = None
        self.root.after(0, lambda: self.progress_var.set(0))

        errors, target = self._validate()
        if errors:
            for e in errors:
                self._log('错误: ' + e + '\n', 'error')
            self._running = False
            self.root.after(0, lambda: (
                self.dry_btn.configure(state='normal'),
                self.run_btn.configure(state='disabled', text='开始归档'),
                self.progress_var.set(0)
            ))
            return

        config, args = self._build_config(target)
        self._log('▶ 开始扫描分类...\n', 'scan')

        redirector = StdoutRedirector(self.log_text)
        old_stdout = sys.stdout
        sys.stdout = redirector

        try:
            from pipeline import run_scan_classify
            from reporter import generate_terminal_report

            entries, results = run_scan_classify(
                self.source_dirs, config, target_root=target, verbose=True,
                progress_callback=self._set_progress)

            if not entries:
                self._log('没有找到符合条件的文件。\n', 'error')
                self._set_progress(100)
                return

            self._set_progress(85)
            generate_terminal_report(results, use_color=False)
            self._set_progress(100)

            self._last_results = results
            self._scan_target = target
            self._scan_config = config

            # 统计信息 + 更新结果树 + 更新按钮文本
            total = len(results)
            classified = sum(1 for r in results if r.rule_name != '未分类')
            uncategorized = total - classified
            self._log('\n扫描分类完成: ', 'scan')
            self._log('共 %d 个文件，' % total, 'info')
            self._log('%d 个已分类' % classified, 'classify')
            if uncategorized > 0:
                self._log('，%d 个未分类' % uncategorized, 'error')
            self._log('\n请查看「分类结果」标签确认后，点击「开始归档」执行归档。\n\n', 'info')

            # 主线程更新 UI
            self.root.after(0, lambda: self._populate_results_tree(results))
            btn_text = '开始归档（%d个文件' % total
            if uncategorized > 0:
                btn_text += '，%d个未分类' % uncategorized
            btn_text += '）'
            self.root.after(0, lambda: self.run_btn.configure(text=btn_text))
            self.root.after(0, lambda: self.result_panel.select(1))  # 切换到分类结果标签

        except Exception as e:
            self._log('执行出错: ' + str(e) + '\n', 'error')
            import traceback
            traceback.print_exc()
        finally:
            sys.stdout = old_stdout
            self._running = False
            has_results = bool(self._last_results)
            self.root.after(0, lambda r=has_results: (
                self.dry_btn.configure(state='normal'),
                self.dup_btn.configure(state='normal'),
                self.run_btn.configure(state='normal' if r else 'disabled')
            ))

    def _run_archive(self):
        """后台：归档已分类的结果"""
        if not self._last_results:
            self._log('请先执行扫描分类。\n', 'error')
            self._running = False
            self.root.after(0, lambda: (
                self.dry_btn.configure(state='normal'),
                self.run_btn.configure(state='disabled')
            ))
            return

        self.root.after(0, lambda: self.progress_var.set(0))
        self._log('▶ 开始归档...\n', 'archive')

        redirector = StdoutRedirector(self.log_text)
        old_stdout = sys.stdout
        sys.stdout = redirector

        try:
            from archiver import archive

            # 跳过未分类文件，不归档
            to_archive = [r for r in self._last_results if r.rule_name != '未分类']
            for r in self._last_results:
                if r.rule_name == '未分类':
                    r.status = 'skipped'

            self._set_progress(20)
            if to_archive:
                archive(
                    to_archive,
                    self._scan_config.get('archiver', {}),
                    dry_run=False,
                    verbose=True,
                )
            else:
                self._log('没有需要归档的文件（均为未分类）。\n', 'info')
            self._set_progress(100)
            # 记录归档成功的文件用于撤销
            self._last_archived = [r for r in self._last_results
                                   if r.status == 'done']
            self._log('归档完成（%d 个文件）。\n' % len(self._last_archived), 'archive')
            if self._last_archived:
                self.root.after(0, lambda: self.undo_btn.configure(
                    text='撤销归档（%d个）' % len(self._last_archived), state='normal'))

        except Exception as e:
            self._log('执行出错: ' + str(e) + '\n', 'error')
            import traceback
            traceback.print_exc()
        finally:
            sys.stdout = old_stdout
            self._running = False
            self.root.after(0, lambda: (
                self.dry_btn.configure(state='normal'),
                self.run_btn.configure(state='disabled', text='开始归档')
            ))
            # 归档完成后检查未分类文件（在主线程回调中访问，先捕获引用）
            uncat = [r for r in self._last_results if r.rule_name == '未分类'] if self._last_results else []
            if uncat:
                self.root.after(500, lambda u=uncat: self._check_uncategorized_with(u))
            self._last_results = None
            self.root.after(0, lambda: self.result_tree.delete(*self.result_tree.get_children()))
            self.root.after(0, lambda: self.result_panel.select(0))  # 切回日志标签

    def _set_progress(self, value):
        """线程安全地更新进度条"""
        self.progress_var.set(value)
        self.progress_bar.update_idletasks()

    def _scan_classify(self):
        """扫描分类按钮"""
        if self._running:
            return
        self._running = True
        self.run_btn['state'] = 'disabled'
        self.dry_btn['state'] = 'disabled'
        self.undo_btn['state'] = 'disabled'
        self.dup_btn['state'] = 'disabled'
        self._thread = threading.Thread(target=self._run_scan_classify)
        self._thread.daemon = True
        self._thread.start()

    def _find_duplicates(self):
        """查找源目录中的重复文件，高亮最新版本"""
        if self._running:
            return
        self.source_dirs = list(self.src_listbox.get(0, 'end'))
        if not self.source_dirs:
            self._log('请先添加源目录。\n', 'error')
            return

        self._running = True
        self.dry_btn['state'] = 'disabled'
        self.run_btn['state'] = 'disabled'
        self.dup_btn['state'] = 'disabled'
        self._thread = threading.Thread(target=self._run_find_duplicates)
        self._thread.daemon = True
        self._thread.start()

    def _run_find_duplicates(self):
        """后台：查找重复文件"""
        import hashlib
        from scanner import scan_multiple

        self._log('\n▶ 查找重复文件...\n', 'scan')
        self.progress_var.set(0)

        redirector = StdoutRedirector(self.log_text)
        old_stdout = sys.stdout
        sys.stdout = redirector

        try:
            # 扫描源目录
            config = {'scanner': {'max_depth': 0, 'skip_hidden': True,
                        'exclude_patterns': ['.*', '*.tmp', '__pycache__', '*.pyc']}}
            entries = scan_multiple(self.source_dirs, config.get('scanner', {}),
                                    verbose=False)
            if not entries:
                self._log('没有找到文件。\n', 'error')
                return

            self.root.after(0, lambda: self.progress_var.set(20))

            # 按大小分组（快速初筛）
            size_groups = {}
            for e in entries:
                size_groups.setdefault(e.size, []).append(e)

            # 只保留大小相同的组（组内 >= 2）
            candidates = {s: g for s, g in size_groups.items() if len(g) >= 2}
            total_candidates = sum(len(g) for g in candidates.values())

            self.root.after(0, lambda: self.progress_var.set(40))

            # 计算 SHA256，按哈希分组（分块读取 + 4KB 头部快速比对）
            hash_groups = {}
            processed = 0
            for size, group in candidates.items():
                # 先用 4KB 头部快速分组，避免不同内容的同大小文件做全量哈希
                header_groups = {}
                for e in group:
                    try:
                        with open(e.path, 'rb') as f:
                            header = f.read(4096)
                        header_groups.setdefault(header, []).append(e)
                    except (IOError, OSError):
                        pass
                # 只对头部相同的组计算完整哈希
                for header, sub_group in header_groups.items():
                    if len(sub_group) < 2:
                        continue
                    for e in sub_group:
                        try:
                            h = hashlib.sha256()
                            with open(e.path, 'rb') as f:
                                while True:
                                    chunk = f.read(65536)
                                    if not chunk:
                                        break
                                    h.update(chunk)
                            hash_groups.setdefault(h.hexdigest(), []).append(e)
                        except (IOError, OSError):
                            pass
                        processed += 1
                        if processed % 10 == 0 and total_candidates > 0:
                            pct = 40 + int(40 * processed / total_candidates)
                            self.root.after(0, lambda v=pct: self.progress_var.set(v))

            self.root.after(0, lambda: self.progress_var.set(90))

            # 筛选出重复组，找到每组中最新文件
            dups = {h: g for h, g in hash_groups.items() if len(g) >= 2}
            dup_results = []
            for h, group in dups.items():
                newest = max(group, key=lambda e: e.mtime)
                dup_results.append((h, newest, group))

            # 更新 UI
            self.root.after(0, lambda: self._populate_dup_tree(dup_results))

            total_dup = sum(len(g) - 1 for _, _, g in dup_results)
            total_wasted = sum(e.size for _, n, g in dup_results
                              for e in g if e != n)

            self._log('找到 %d 组重复文件，共 %d 个冗余文件' % (len(dup_results), total_dup), 'classify')
            if total_wasted > 0:
                from utils import human_size
                self._log('，浪费空间 %s' % human_size(total_wasted), 'info')
            self._log('\n请查看「重复文件」标签。\n\n', 'info')
            self.root.after(0, lambda: self.result_panel.select(2))

        except Exception as e:
            self._log('执行出错: ' + str(e) + '\n', 'error')
            import traceback
            traceback.print_exc()
        finally:
            sys.stdout = old_stdout
            self.progress_var.set(100)
            self._running = False
            self.root.after(0, lambda: (
                self.dry_btn.configure(state='normal'),
                self.dup_btn.configure(state='normal')
            ))

    def _populate_dup_tree(self, dup_results):
        """填充重复文件树：按组显示，最新文件绿色高亮"""
        self.dup_tree.delete(*self.dup_tree.get_children())
        from utils import human_size

        for i, (hash_val, newest, group) in enumerate(dup_results, 1):
            size = human_size(newest.size)
            group_id = self.dup_tree.insert('', 'end',
                text='组 %d — %s (%d个文件)' % (i, size, len(group)),
                open=True)

            for e in sorted(group, key=lambda e: e.mtime, reverse=True):
                flag = ' ★ 最新' if e == newest else ''
                text = e.name + flag + '  |  ' + e.path
                tags = ('newest',) if e == newest else ()
                self.dup_tree.insert(group_id, 'end', text=text, tags=tags,
                                     values=(e.path,))

    def _on_dup_right_click(self, event):
        """右键重复文件 → 删除"""
        item = self.dup_tree.identify_row(event.y)
        if not item:
            return
        # 判断是否为文件项（非组头）
        vals = self.dup_tree.item(item, 'values')
        if not vals or not vals[0]:
            return
        self.dup_tree.selection_set(item)
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label='删除文件', command=self._delete_dup_files)
        menu.post(event.x_root, event.y_root)

    def _delete_dup_files(self, event=None):
        """删除选中的重复文件"""
        sel = self.dup_tree.selection()
        if not sel:
            return
        files_to_delete = []
        for item in sel:
            vals = self.dup_tree.item(item, 'values')
            if vals and vals[0]:
                files_to_delete.append((item, vals[0]))

        if not files_to_delete:
            return

        n = len(files_to_delete)
        if not messagebox.askyesno('确认删除',
                                    '将删除 %d 个重复文件（移至回收站）。\n\n确定继续？' % n,
                                    parent=self.root):
            return

        deleted = 0
        affected_groups = set()
        for item, path in files_to_delete:
            try:
                os.remove(path)
                # 记录所属组
                parent = self.dup_tree.parent(item)
                if parent:
                    affected_groups.add(parent)
                self.dup_tree.delete(item)
                deleted += 1
            except OSError:
                pass

        # 更新受影响组的计数和最新文件标记
        for group_id in affected_groups:
            children = self.dup_tree.get_children(group_id)
            n = len(children)
            if n <= 1:
                # 不再有重复，移除整个组
                self.dup_tree.delete(group_id)
            else:
                # 更新组头计数
                old_text = self.dup_tree.item(group_id, 'text')
                new_text = old_text.rsplit('(', 1)[0] + '(%d个文件)' % n
                self.dup_tree.item(group_id, text=new_text)

        self._log('已删除 %d 个重复文件。\n' % deleted, 'archive')

    def _start_archive(self):
        """开始归档按钮"""
        if self._running:
            return
        if not self._last_results:
            self._log('请先执行扫描分类。\n', 'error')
            return
        self._running = True
        self.run_btn['state'] = 'disabled'
        self.dry_btn['state'] = 'disabled'
        self.dup_btn['state'] = 'disabled'
        self._thread = threading.Thread(target=self._run_archive)
        self._thread.daemon = True
        self._thread.start()

    def _undo_archive(self):
        """撤销最近一次归档，将文件移回原位"""
        if not self._last_archived:
            return
        if self._running:
            return
        count = len(self._last_archived)
        if not messagebox.askyesno('确认撤销',
                                    '将撤销最近一次归档（%d 个文件），\n'
                                    '把文件移回原始位置。\n\n确定继续？' % count,
                                    parent=self.root):
            return

        self._running = True
        self.undo_btn['state'] = 'disabled'
        self._log('\n▶ 撤销归档（%d 个文件）...\n' % count, 'archive')

        succeeded = 0
        failed = 0
        for r in self._last_archived:
            src = r.entry.path
            dst = r.target_path
            action = r.action
            try:
                if action in ('copy', 'move'):
                    if os.path.isfile(dst):
                        if action == 'move':
                            # 移回原位
                            src_dir = os.path.dirname(src)
                            if not os.path.exists(src_dir):
                                os.makedirs(src_dir)
                            os.rename(dst, src)
                        else:
                            # copy: 删除目标文件
                            os.remove(dst)
                        succeeded += 1
                    else:
                        failed += 1
                elif action in ('symlink', 'hardlink'):
                    if os.path.lexists(dst):
                        os.remove(dst)
                        succeeded += 1
                    else:
                        failed += 1
                else:
                    failed += 1
            except OSError:
                failed += 1

        self._last_archived = []
        self._running = False
        self.undo_btn['state'] = 'disabled'
        self.undo_btn.configure(text='撤销归档')
        self._log('撤销完成: %d 成功, %d 失败\n\n' % (succeeded, failed), 'archive')
        if succeeded > 0:
            self._last_results = None
            self.root.after(0, lambda: self.result_tree.delete(*self.result_tree.get_children()))

    def _open_wizard(self):
        """打开设置向导"""
        from wizard import SetupWizard
        SetupWizard(self.root, on_save_callback=self._on_config_saved)

    def _on_config_saved(self, save_path, config):
        """设置向导保存后的回调：刷新配置路径"""
        self.config_var.set(save_path)
        self.auto_config_var.set(False)
        msg = '配置已保存: ' + save_path + '\n'
        self.log_text.insert('end', msg)
        self.log_text.see('end')

    def _check_uncategorized_with(self, uncategorized):
        """归档后检查未分类文件（接收已过滤的列表）"""
        if not uncategorized:
            return
        count = len(uncategorized)
        answer = messagebox.askyesno(
            '未分类文件',
            '归档完成。发现 %d 个未分类文件。\n\n是否现在处理？\n（可以为它们创建新的分类规则）' % count,
            parent=self.root)
        if answer:
            self._handle_uncategorized(uncategorized)

    def _check_uncategorized(self):
        """pipeline 完成后检查未分类文件"""
        if not self._last_results:
            return
        uncategorized = [r for r in self._last_results
                         if r.rule_name == '未分类']
        if not uncategorized:
            return

        count = len(uncategorized)
        answer = messagebox.askyesno(
            '未分类文件',
            '发现 %d 个未分类文件。\n\n是否现在处理？\n（可以为它们创建新的分类规则）' % count,
            parent=self.root)
        if answer:
            self._handle_uncategorized(uncategorized)

    def _handle_uncategorized(self, uncategorized_results):
        """打开未分类文件处理对话框"""
        from uncategorized import UncategorizedHandler

        # 使用当前 GUI 的配置路径
        cfg_path = None
        if not self.auto_config_var.get() and self.config_var.get():
            cfg_path = self.config_var.get()

        UncategorizedHandler(
            self.root,
            uncategorized_results,
            config_path=cfg_path,
            archive_root=self.target_var.get(),
            on_rules_added=self._on_uncategorized_rules_added,
        )

    def _on_uncategorized_rules_added(self, cfg_path, new_rules):
        """未分类处理完成后刷新配置路径"""
        self.config_var.set(cfg_path)
        self.auto_config_var.set(False)
        msg = '已追加 %d 条规则到: %s\n点「扫描分类」可验证新规则效果。\n' % (len(new_rules), cfg_path)
        self.log_text.insert('end', msg)
        self.log_text.see('end')
        self._last_results = None


def launch_gui():
    """启动 GUI"""
    app = FileSorterGUI()
    app.root.mainloop()
