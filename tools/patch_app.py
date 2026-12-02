"""Double-clickable Windows patch application; command-line flags remain available."""
from pathlib import Path
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from patch_game import main as patch_main
from auto_update import manual_action, state_for
from release_data import verified_payloads
from steam_game import find_game_directory
from patch_ui import ActionButton, BLUE, CREAM, INK, MUTED, WHITE, YELLOW, draw_poster, rounded


def package_directory():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'patch-data'
    return Path(__file__).resolve().parents[1] / 'dist/just-volleyball-ja'


def runtime_directory():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'auto-runtime'
    return Path(__file__).resolve().parents[1] / 'work/auto-runtime'


def show_app():
    root = tk.Tk()
    root.title('Just Volleyball 日本語化パッチ')
    root.geometry('1000x710')
    root.minsize(1000, 710)
    root.configure(bg=CREAM)
    # Keep a readable poster at the minimum size; extra space stays around it.
    panel = tk.Frame(root, bg=CREAM, width=1000, height=710)
    panel.place(relx=.5, rely=.5, anchor='center')
    panel.pack_propagate(False)
    art = tk.Canvas(panel, width=1000, height=710, bg=CREAM, highlightthickness=0)
    art.place(x=0, y=0)
    draw_poster(art)
    art.create_line(44, 395, 956, 395, fill='#d9d5cb', width=1)
    art.create_text(45, 428, text='01  ゲームフォルダーを選択', anchor='w',
                    font=('Yu Gothic UI', 12, 'bold'), fill=INK)
    art.create_text(955, 428, text='volleyball.exe があるフォルダー', anchor='e',
                    font=('Yu Gothic UI', 10), fill=MUTED)
    detected_game = find_game_directory()
    path = tk.StringVar(value=str(detected_game) if detected_game else '')
    auto_update = tk.BooleanVar(value=state_for(detected_game).get('enabled', True)
                               if detected_game else True)
    auto_check = tk.Checkbutton(panel, text='ゲーム起動時に日本語化を自動更新する', variable=auto_update,
                                bg=CREAM, fg=INK, activebackground=CREAM,
                                font=('Yu Gothic UI', 11), anchor='w')
    auto_check.place(x=44, y=507, width=600, height=29)
    if not runtime_directory().is_dir():
        auto_check.configure(state='disabled')
    rounded(art, (44, 452, 812, 501), radius=12, fill=WHITE, outline=INK, width=2)
    entry = tk.Entry(panel, textvariable=path, font=('Yu Gothic UI', 11),
                     bg=WHITE, fg=INK, insertbackground=BLUE, relief='flat',
                     selectbackground=BLUE, selectforeground=WHITE)
    entry.place(x=58, y=464, width=738, height=26)

    def browse():
        selected = filedialog.askdirectory(parent=root, title='Just Volleyball のゲームフォルダーを選択',
                                           initialdir=path.get() or None)
        if selected:
            path.set(selected)

    browse_button = ActionButton(panel, text='参照…', command=browse, width=128)
    browse_button.place(x=830, y=451)
    status = tk.StringVar(value='Steamからゲームフォルダーを検出しました。場所を確認して適用してください。'
                          if detected_game else
                          'ゲームフォルダーを検出できませんでした。「参照…」から選択してください。')
    status_label = tk.Label(panel, textvariable=status, wraplength=900, anchor='w',
                            justify='left', font=('Yu Gothic UI', 10), bg=CREAM, fg=MUTED)
    status_label.place(x=44, y=604, width=912, height=42)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('Patch.Horizontal.TProgressbar', background=BLUE,
                    troughcolor='#e5e1d7', borderwidth=0, lightcolor=BLUE, darkcolor=BLUE)
    progress = ttk.Progressbar(panel, mode='indeterminate', style='Patch.Horizontal.TProgressbar')
    art.create_line(44, 658, 956, 658, fill='#d9d5cb')
    build_id = json.loads((package_directory() / 'manifest.json').read_text(encoding='utf-8'))['game_build_id']
    art.create_text(44, 683, text=f'Windows / Steam Build {build_id} 完全対応', anchor='w',
                    font=('Yu Gothic UI', 9), fill=MUTED)
    art.create_text(955, 683, text='非公式ファンメイド  ·  オフライン用', anchor='e',
                    font=('Yu Gothic UI', 9), fill=MUTED)
    events = queue.Queue()
    busy = False

    def finish():
        nonlocal busy
        try:
            action, error = events.get_nowait()
        except queue.Empty:
            root.after(100, finish)
            return
        busy = False
        progress.stop()
        progress.place_forget()
        for control in (entry, browse_button, install, restore, disable_button, auto_check):
            control.configure(state='normal')
        if not runtime_directory().is_dir():
            auto_check.configure(state='disabled')
        if error:
            status_label.configure(fg='#b6263c')
            status.set('処理を完了できませんでした。詳細を確認してください。')
            messagebox.showerror('処理に失敗しました', error, parent=root)
        else:
            auto_update.set(bool(state_for(Path(path.get())).get('enabled')))
            status_label.configure(fg=BLUE)
            text = {'--install': '日本語化パッチを適用しました。',
                    '--restore': '元のゲームファイルへ戻しました。',
                    '--disable-auto-update': '自動更新だけを解除しました。日本語化データは変更していません。'}[action]
            if action == '--install':
                receipt = json.loads((Path(path.get()) / 'volleyball-ja-receipt.json').read_text(encoding='utf-8'))
                if receipt.get('mode') == 'compatible':
                    text = '互換モードで日本語化しました。変更された箇所は英語のまま表示される場合があります。'
            status.set(text)
            messagebox.showinfo('完了', text, parent=root)

    def start(action):
        nonlocal busy
        if busy:
            return
        game = Path(path.get().strip())
        if not path.get().strip() or not all((game / name).is_file() for name in ('volleyball.exe', 'volleyball.pck')):
            messagebox.showerror('フォルダーを確認してください', 'volleyball.exe と volleyball.pck があるフォルダーを選択してください。', parent=root)
            return
        busy = True
        enable_auto = auto_update.get()
        for control in (entry, browse_button, install, restore, disable_button, auto_check):
            control.configure(state='disabled')
        status.set('処理中です。完了するまでお待ちください…')
        status_label.configure(fg=BLUE)
        progress.place(x=45, y=594, width=908, height=4)
        progress.start(12)

        def worker():
            error = None
            try:
                manual_action(game, package_directory(), action, auto=enable_auto,
                              runtime=runtime_directory())
            except Exception as exc:
                error = str(exc)
            events.put((action, error))

        threading.Thread(target=worker, daemon=False).start()
        root.after(100, finish)

    install = ActionButton(panel, text='日本語化を適用  →',
                           command=lambda: start('--install'), fill=YELLOW, width=256)
    install.place(x=44, y=542)
    restore = ActionButton(panel, text='元に戻す', command=lambda: start('--restore'), width=160)
    restore.place(x=316, y=542)
    disable_button = tk.Button(panel, text='自動更新だけを解除', relief='flat', bg=CREAM, fg=BLUE,
                               cursor='hand2', font=('Yu Gothic UI', 10),
                               command=lambda: start('--disable-auto-update'))
    disable_button.place(x=730, y=507, width=226, height=29)
    tk.Button(panel, text='ライセンス', relief='flat', bg=CREAM, fg=BLUE,
              cursor='hand2', command=lambda: os.startfile(package_directory() / 'licenses')).place(x=456, y=669)
    art.create_text(955, 567, text='チェックを外して適用すると自動更新を解除します。', anchor='e',
                    font=('Yu Gothic UI', 10), fill=MUTED)
    entry.focus_set()

    def close():
        if busy:
            messagebox.showinfo('処理中', '処理が完了してから閉じてください。', parent=root)
        else:
            root.destroy()

    root.protocol('WM_DELETE_WINDOW', close)
    root.mainloop()


if __name__ == '__main__':
    if len(sys.argv) > 1:
        # Frozen applications always use their embedded payloads by default.
        args = sys.argv[1:]
        if args == ['--verify-package']:
            verified_payloads(package_directory())
            print('Embedded patch payloads verified.')
            sys.exit(0)
        if '--package' not in args:
            args = ['--package', str(package_directory())] + args
        try:
            if any(flag in args for flag in ('--install', '--restore', '--disable-auto-update')):
                import argparse
                parser = argparse.ArgumentParser()
                parser.add_argument('--game-dir', type=Path, required=True)
                parser.add_argument('--package', type=Path, required=True)
                parser.add_argument('--auto-update', action='store_true')
                group = parser.add_mutually_exclusive_group(required=True)
                group.add_argument('--install', action='store_true')
                group.add_argument('--restore', action='store_true')
                group.add_argument('--disable-auto-update', action='store_true')
                parsed = parser.parse_args(args)
                action = '--install' if parsed.install else '--restore' if parsed.restore else '--disable-auto-update'
                manual_action(parsed.game_dir, parsed.package, action,
                              auto=parsed.auto_update, runtime=runtime_directory())
            else:
                patch_main(args)
        except Exception as exc:
            print(f'Patch failed: {exc}', file=sys.stderr)
            sys.exit(1)
    else:
        show_app()
