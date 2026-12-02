import platform
import time
import psutil
from rich import box
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


class RAM:
    def __init__(self) -> None:
        self.os = platform.system().lower()
        self.byte = 1024**3
        self.page = 0
        self.process_cache: list = []
        self.last_time = 0.0
        self.time = 3.0

    def ram_usage_info(self) -> Text:
        text = Text()
        ram = psutil.virtual_memory()

        text.append(f"Toplam RAM   : {ram.total / self.byte:.2f} GB\n", style="bold gold1")
        text.append(f"Kullanılan   : {ram.used / self.byte:.2f} GB\n", style="bold orange1")
        text.append(f"Kullanılabilir: {ram.available / self.byte:.2f} GB\n", style="bold chartreuse3")
        text.append(f"Boş RAM      : {ram.free / self.byte:.2f} GB\n", style="tan")
        text.append(f"Kullanım %   : {ram.percent:.1f}%\n", style="bold gold1")

        return text

    def ram_process(self):
        per_page = 12
        now = time.monotonic()

        if not self.process_cache or now - self.last_time >= self.time:
            try:
                processes = list(psutil.process_iter(["pid", "name", "memory_info"]))
                self.process_cache = sorted(
                    processes,
                    key=lambda p: (p.info["memory_info"].rss if p.info.get("memory_info") else 0),
                    reverse=True,
                )
                self.page += 1
                self.last_time = now
            except Exception:
                pass

        total = len(self.process_cache)
        if total == 0:
            return Panel(
                Text("Süreçler taranıyor...", style="dim tan"),
                title="[bold gold1]◈ RAM SÜREÇLERİ ◈[/]",
                box=box.SQUARE,
                border_style="chartreuse3",
            )

        start = (self.page - 1) * per_page
        if start >= total or start < 0:
            self.page = 1
            start = 0

        end = start + per_page

        table = Table(
            title=f"[bold gold1]◈ RAM SÜREÇLERİ // SAYFA {self.page} ◈[/]",
            show_header=True,
            header_style="bold gold1",
            border_style="chartreuse3",
            row_styles=["none", "dim"],
            expand=True,
            box=box.SIMPLE,
        )
        table.add_column("PID", style="bold gold1", justify="center", width=8, no_wrap=True)
        table.add_column("İsim", style="chartreuse3", justify="left", no_wrap=False, overflow="fold")
        table.add_column("RSS (MB)", style="orange1", justify="right", width=10, no_wrap=True)

        for proc in self.process_cache[start:end]:
            try:
                p_info = proc.info
                rss = p_info["memory_info"].rss / (1024**2) if p_info.get("memory_info") else 0.0
                table.add_row(
                    str(p_info.get("pid", 0)),
                    str(p_info.get("name") or "Unknown"),
                    f"{rss:.1f}",
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, KeyError):
                continue

        return table


if __name__ == "__main__":
    ram = RAM()
    ram.ram_process()
