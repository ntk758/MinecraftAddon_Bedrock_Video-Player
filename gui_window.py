"""Windows 版の窓の置き場所。ダイアログ (URL から追加・MMD のダンスを追加・動画を書き出す・はじめてガイド) をメインの窓の上に出す。"""
from __future__ import annotations


def place_over(window, master) -> None:
    """作ったばかりの window を、master (メインの窓) の真ん中に置く。

    置き場所を決めないと、Windows が決める場所 (画面の左上から少しずつずらした所) に出る。メインの窓を別の画面に
    置いていると、ダイアログは別の画面に出ていた。master が見えていないとき (隠したままのテストなど) は何もしない。
    """
    if not master.winfo_ismapped():
        return
    window.withdraw()  # 置き場所を決める前の場所に、一瞬出ないように
    window.update_idletasks()
    min_width, min_height = window.wm_minsize()
    width = max(window.winfo_reqwidth(), min_width)
    height = max(window.winfo_reqheight(), min_height)
    x = master.winfo_rootx() + (master.winfo_width() - width) // 2
    y = master.winfo_rooty() + (master.winfo_height() - height) // 2
    # メインの窓より大きいときは、左上をメインの窓の左上にそろえる (上の端が画面の外に出ないように)
    window.geometry(f"+{max(x, master.winfo_rootx())}+{max(y, master.winfo_rooty())}")
    window.deiconify()
