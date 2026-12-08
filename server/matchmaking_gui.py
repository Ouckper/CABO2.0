"""Graphical runner for four-player matchmaking validation."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Dict, List

from .validate_population_matchmaking import validate_population


DIFFICULTIES = ("easy", "medium", "hard", "expert")


class MatchmakingValidationGUI:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("CABO 四人匹配验证")
        self.root.geometry("1120x740")
        self.events: queue.Queue[Dict[str, Any]] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.iterations: List[Dict[str, Any]] = []
        self.vars = {
            "agents": tk.StringVar(value="48"),
            "iterations": tk.StringVar(value="8"),
            "games_per_table": tk.StringVar(value="2"),
            "rounds": tk.StringVar(value="5"),
            "output_dir": tk.StringVar(value="records/population_match_validation"),
            "seed": tk.StringVar(value="1"),
            "random_iterations": tk.StringVar(value="1"),
            "max_actions": tk.StringVar(value="5000"),
            "max_round_actions": tk.StringVar(value="120"),
            "population_mode": tk.StringVar(value="random"),
            "easy_count": tk.StringVar(value="12"),
            "medium_count": tk.StringVar(value="12"),
            "hard_count": tk.StringVar(value="12"),
            "expert_count": tk.StringVar(value="12"),
        }
        self.status = tk.StringVar(value="等待开始")
        self.progress = tk.DoubleVar(value=0.0)
        self.count_hint = tk.StringVar(value="")
        self._build_ui()
        self._update_population_mode()
        self.root.after(100, self._poll_events)

    def run(self) -> None:
        self.root.mainloop()

    def _build_ui(self) -> None:
        root = ttk.Frame(self.root, padding=12)
        root.pack(fill=tk.BOTH, expand=True)

        params = ttk.LabelFrame(root, text="实验参数", padding=10)
        params.pack(fill=tk.X)
        fields = [
            ("AI总数", "agents"),
            ("迭代次数", "iterations"),
            ("每桌每轮对局", "games_per_table"),
            ("每场局数", "rounds"),
            ("随机匹配轮数", "random_iterations"),
            ("随机种子", "seed"),
            ("单场动作上限", "max_actions"),
            ("单局动作上限", "max_round_actions"),
            ("输出目录", "output_dir"),
        ]
        for index, (label, key) in enumerate(fields):
            row = index // 3
            col = (index % 3) * 2
            ttk.Label(params, text=label).grid(row=row, column=col, sticky=tk.W, padx=(0, 6), pady=4)
            width = 18 if key != "output_dir" else 36
            ttk.Entry(params, textvariable=self.vars[key], width=width).grid(row=row, column=col + 1, sticky=tk.W, pady=4)

        population = ttk.LabelFrame(root, text="AI数量设置", padding=10)
        population.pack(fill=tk.X, pady=(10, 0))
        ttk.Radiobutton(
            population,
            text="随机生成各难度数量",
            variable=self.vars["population_mode"],
            value="random",
            command=self._update_population_mode,
        ).grid(row=0, column=0, sticky=tk.W, padx=(0, 16))
        ttk.Radiobutton(
            population,
            text="指定各难度数量",
            variable=self.vars["population_mode"],
            value="specified",
            command=self._update_population_mode,
        ).grid(row=0, column=1, sticky=tk.W, padx=(0, 16))
        ttk.Label(population, textvariable=self.count_hint).grid(row=0, column=2, sticky=tk.W)

        self.count_entries: Dict[str, ttk.Entry] = {}
        for index, difficulty in enumerate(DIFFICULTIES):
            ttk.Label(population, text=f"{difficulty}:").grid(row=1, column=index * 2, sticky=tk.W, pady=(8, 0))
            entry = ttk.Entry(population, textvariable=self.vars[f"{difficulty}_count"], width=8)
            entry.grid(row=1, column=index * 2 + 1, sticky=tk.W, padx=(0, 18), pady=(8, 0))
            entry.bind("<KeyRelease>", lambda _event: self._update_count_hint())
            self.count_entries[difficulty] = entry

        controls = ttk.Frame(root)
        controls.pack(fill=tk.X, pady=(10, 0))
        self.start_btn = ttk.Button(controls, text="开始实验", command=self._start)
        self.start_btn.pack(side=tk.LEFT)
        ttk.Label(controls, textvariable=self.status).pack(side=tk.LEFT, padx=16)

        ttk.Progressbar(root, variable=self.progress, maximum=100).pack(fill=tk.X, pady=(10, 12))

        body = ttk.Frame(root)
        body.pack(fill=tk.BOTH, expand=True)

        table_frame = ttk.LabelFrame(body, text="迭代结果", padding=8)
        table_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        columns = ("iteration", "mode", "spread", "gap", "easy", "medium", "hard", "expert")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=18)
        headings = {
            "iteration": "迭代",
            "mode": "方式",
            "spread": "评分跨度",
            "gap": "胜率差",
            "easy": "easy",
            "medium": "medium",
            "hard": "hard",
            "expert": "expert",
        }
        widths = {
            "iteration": 58,
            "mode": 70,
            "spread": 95,
            "gap": 75,
            "easy": 70,
            "medium": 78,
            "hard": 70,
            "expert": 78,
        }
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor=tk.CENTER)
        self.tree.pack(fill=tk.BOTH, expand=True)

        chart_frame = ttk.LabelFrame(body, text="可视化", padding=8)
        chart_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        self.canvas = tk.Canvas(chart_frame, bg="#ffffff", width=420, height=430, highlightthickness=1, highlightbackground="#ccd2da")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self._draw_chart()

    def _update_population_mode(self) -> None:
        specified = self.vars["population_mode"].get() == "specified"
        for entry in self.count_entries.values():
            entry.configure(state=tk.NORMAL if specified else tk.DISABLED)
        self._update_count_hint()

    def _update_count_hint(self) -> None:
        if self.vars["population_mode"].get() == "random":
            self.count_hint.set("随机模式使用 AI总数，自动分配各难度")
            return
        try:
            total = sum(int(self.vars[f"{difficulty}_count"].get()) for difficulty in DIFFICULTIES)
            self.count_hint.set(f"指定总数：{total}（必须为4的倍数）")
        except ValueError:
            self.count_hint.set("指定数量必须是整数")

    def _start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        try:
            config = self._config()
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return

        self.iterations = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.progress.set(0)
        self.status.set("实验运行中")
        self.start_btn.configure(state=tk.DISABLED)
        self._draw_chart()

        self.worker = threading.Thread(target=self._run_worker, args=(config,), daemon=True)
        self.worker.start()

    def _config(self) -> Dict[str, Any]:
        config = {
            "agents": int(self.vars["agents"].get()),
            "iterations": int(self.vars["iterations"].get()),
            "games_per_table": int(self.vars["games_per_table"].get()),
            "rounds": int(self.vars["rounds"].get()),
            "output_dir": self.vars["output_dir"].get().strip(),
            "seed": int(self.vars["seed"].get()),
            "random_iterations": int(self.vars["random_iterations"].get()),
            "max_actions": int(self.vars["max_actions"].get()),
            "max_round_actions": int(self.vars["max_round_actions"].get()),
            "population_mode": self.vars["population_mode"].get(),
            "easy_count": int(self.vars["easy_count"].get()),
            "medium_count": int(self.vars["medium_count"].get()),
            "hard_count": int(self.vars["hard_count"].get()),
            "expert_count": int(self.vars["expert_count"].get()),
        }
        if config["population_mode"] == "specified":
            config["agents"] = config["easy_count"] + config["medium_count"] + config["hard_count"] + config["expert_count"]
        if config["agents"] < 4 or config["agents"] % 4 != 0:
            raise ValueError("AI总数必须是4的倍数，且至少为4")
        if config["iterations"] <= 0:
            raise ValueError("迭代次数必须大于0")
        if config["games_per_table"] <= 0:
            raise ValueError("每桌每轮对局必须大于0")
        if config["rounds"] <= 0:
            raise ValueError("每场局数必须大于0")
        if not config["output_dir"]:
            raise ValueError("输出目录不能为空")
        for difficulty in DIFFICULTIES:
            if config[f"{difficulty}_count"] < 0:
                raise ValueError("各难度数量不能为负数")
        return config

    def _run_worker(self, config: Dict[str, Any]) -> None:
        try:
            validate_population(progress_callback=self.events.put, **config)
        except Exception as exc:
            self.events.put({"type": "error", "message": str(exc)})

    def _poll_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            self._handle_event(event)
        self.root.after(100, self._poll_events)

    def _handle_event(self, event: Dict[str, Any]) -> None:
        etype = event.get("type")
        if etype == "iteration_start":
            self.status.set(f"第 {event['iteration']}/{event['iterations']} 次迭代开始，方式：{event['mode']}")
            self.progress.set(0)
        elif etype == "progress":
            progress = float(event.get("progress", 0)) * 100
            self.progress.set(progress)
            self.status.set(f"第 {event['iteration']}/{event['iterations']} 次迭代：{event['completed_games']}/{event['total_games']} 场")
        elif etype == "iteration_complete":
            report = event["report"]
            self.iterations.append(report)
            self._append_row(report)
            self._draw_chart()
            self.progress.set(100)
            self.status.set(f"第 {event['iteration']}/{event['iterations']} 次迭代完成")
        elif etype == "complete":
            self.status.set(f"实验完成，输出目录：{event.get('output_dir', '')}")
            self.start_btn.configure(state=tk.NORMAL)
        elif etype == "error":
            self.status.set("实验失败")
            self.start_btn.configure(state=tk.NORMAL)
            messagebox.showerror("实验失败", event.get("message", "未知错误"))

    def _append_row(self, report: Dict[str, Any]) -> None:
        rates = report.get("win_rate_by_difficulty", {})
        self.tree.insert("", tk.END, values=(
            report.get("iteration", ""),
            report.get("mode", ""),
            report.get("average_table_rating_spread", ""),
            report.get("win_rate_gap", ""),
            rates.get("easy", ""),
            rates.get("medium", ""),
            rates.get("hard", ""),
            rates.get("expert", ""),
        ))

    def _draw_chart(self) -> None:
        self.canvas.delete("all")
        width = int(self.canvas.winfo_width() or 420)
        height = int(self.canvas.winfo_height() or 430)
        margin = 42
        plot_w = max(1, width - margin * 2)
        plot_h = max(1, height - margin * 2)
        self.canvas.create_text(width // 2, 18, text="胜率差与桌内评分跨度", fill="#20242a")
        self.canvas.create_line(margin, height - margin, width - margin, height - margin, fill="#9aa4af")
        self.canvas.create_line(margin, margin, margin, height - margin, fill="#9aa4af")
        if not self.iterations:
            self.canvas.create_text(width // 2, height // 2, text="实验开始后显示结果", fill="#7a838d")
            return

        xs = [
            margin + (plot_w * i / max(1, len(self.iterations) - 1))
            for i in range(len(self.iterations))
        ]
        gaps = [float(item.get("win_rate_gap", 0)) for item in self.iterations]
        spreads = [float(item.get("average_table_rating_spread", 0)) for item in self.iterations]
        max_spread = max(max(spreads) if spreads else 1.0, 1.0)
        gap_points = [(x, height - margin - min(1.0, gap) * plot_h) for x, gap in zip(xs, gaps)]
        spread_points = [(x, height - margin - (spread / max_spread) * plot_h) for x, spread in zip(xs, spreads)]
        self._draw_line(gap_points, "#dc4650")
        self._draw_line(spread_points, "#4182c8")
        for idx, x in enumerate(xs, start=1):
            self.canvas.create_text(x, height - margin + 16, text=str(idx), fill="#5c6570")
        self.canvas.create_rectangle(width - 145, 36, width - 18, 86, outline="#ccd2da")
        self.canvas.create_line(width - 132, 52, width - 100, 52, fill="#dc4650", width=2)
        self.canvas.create_text(width - 62, 52, text="胜率差", fill="#20242a")
        self.canvas.create_line(width - 132, 72, width - 100, 72, fill="#4182c8", width=2)
        self.canvas.create_text(width - 58, 72, text="评分跨度", fill="#20242a")

    def _draw_line(self, points: List[tuple[float, float]], color: str) -> None:
        if len(points) >= 2:
            flat = [coord for point in points for coord in point]
            self.canvas.create_line(*flat, fill=color, width=2)
        for x, y in points:
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline=color)


def main() -> None:
    MatchmakingValidationGUI().run()


if __name__ == "__main__":
    main()
