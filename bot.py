"""MERTCOIN BOT. Sanal test masası. Gerçek emir yok."""

import json
import threading
import tkinter as tk
from pathlib import Path

import backtest

HERE = Path(__file__).resolve().parent
REPORT = HERE / "rapor" / "karar.json"


def load_report():
    if not REPORT.exists():
        return {"izin": False, "neden": "Finansal rapor yok. Yeni işlem açılmaz."}
    return json.loads(REPORT.read_text(encoding="utf-8"))


def main():
    report = load_report()
    root = tk.Tk()
    root.title("MERTCOIN BOT")
    root.configure(bg="#121614")
    root.geometry("1100x720")
    try:
        root.state("zoomed")
    except tk.TclError:
        pass
    frame = tk.Frame(root, bg="#121614")
    frame.pack(fill="both", expand=True, padx=18, pady=14)
    tk.Label(frame, text="MERTCOIN BOT", fg="#d7a441", bg="#121614", font=("Segoe UI", 13)).pack(anchor="w")
    tk.Label(frame, text="Sanal test. Gerçek emir yok.", fg="#e7eee8", bg="#121614", font=("Segoe UI", 20, "bold")).pack(anchor="w")
    tk.Label(
        frame,
        text="Yayın eşiği geçmedi. Bu pencere yalnızca kayıtlı arşivde kâğıt test içindir. Binance hesabına emir gitmez.",
        fg="#93a096",
        bg="#121614",
        font=("Segoe UI", 12),
        wraplength=980,
        justify="left",
    ).pack(anchor="w", pady=(8, 4))
    tk.Label(
        frame,
        text=report.get("neden", ""),
        fg="#93a096",
        bg="#121614",
        font=("Segoe UI", 12),
        wraplength=980,
        justify="left",
    ).pack(anchor="w", pady=(6, 8))
    box = tk.Text(frame, bg="#181d1a", fg="#e7eee8", font=("Consolas", 12), relief="flat", wrap="word")
    box.pack(fill="both", expand=True)
    lines = []
    for row in report.get("sonuclar") or []:
        full = row["tam"]
        hold = row["bagimsiz"]
        lines.append(
            f"{full['ad']:14} tam dönem  işlem {full['islem']:4}  net {full['net']:+8.2f}  PF {full['profit_factor']:.2f}"
        )
        lines.append(
            f"{'':14} bağımsız   işlem {hold['islem']:4}  net {hold['net']:+8.2f}  PF {hold['profit_factor']:.2f}  long {hold['long']}  short {hold['short']}"
        )
    if report.get("kesit"):
        lines.insert(0, f"Bağımsız dönem başlangıcı: {report['kesit']} UTC")
        lines.insert(1, f"Kaynak: {report.get('kaynak', '')}")
        lines.insert(2, "")
    box.insert("1.0", "\n".join(lines) if lines else "Rapor satırı yok.")
    box.insert("end", "\n\nSon 45 gün kağıt testi hesaplanıyor. Yalnız geri çekilme kuralı.\n")
    box.configure(state="disabled")

    def fill():
        try:
            paper = backtest.recent_paper(45)
            extra = [
                "",
                paper["uyari"],
                f"Son 45 gün  {paper['baslangic']} → {paper['bitis']}",
                f"İşlem {paper['islem']}  net {paper['net']:+.2f}  profit factor {paper['profit_factor']:.2f}  düşüş {paper['dusüş']:.2f}",
                f"Long {paper['long']}  short {paper['short']}",
                "Son kapanışlar:",
            ]
            for trade in paper["son"]:
                extra.append(f"  {trade['symbol']:10} {trade['side']:5} {trade['pnl']:+8.2f}  {trade['reason']}")
            text = "\n".join(extra)
        except Exception as error:
            text = f"\n\nKağıt test hesaplanamadı: {error}"

        def paint():
            box.configure(state="normal")
            box.insert("end", "\n" + text)
            box.configure(state="disabled")

        root.after(0, paint)

    threading.Thread(target=fill, daemon=True).start()
    root.mainloop()


if __name__ == "__main__":
    main()
