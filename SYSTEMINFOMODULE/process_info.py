import platform
import socket
import threading
import time
from datetime import datetime
import psutil
from rich import box
from rich.table import Table


class Process:
    def __init__(self) -> None:
        self.indices = {"basic": 0, "cpu": 0, "ram": 0, "system": 0, "network": 0}
        self.last_times = {"basic": 0.0, "cpu": 0.0, "ram": 0.0, "system": 0.0, "network": 0.0}
        self.page_interval = 2.0
        self.collect_interval = 10
        self.os_name = platform.system().lower()
        self.page_size = 6

        self.main_process_cache: list[dict] = []
        self.cpu_process_cache: list[dict] = []
        self.ram_process_cache: list[dict] = []
        self.system_process_cache: list[dict] = []
        self.network_process_cache: list = []

        self._rows_by_mode: dict[str, list[dict]] = {
            "basic": [],
            "cpu": [],
            "ram": [],
            "system": [],
            "network": [],
        }

        self.threading_lock = threading.Lock()

        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        for target in (
            self.main_process,
            self.cpu_process,
            self.system_process,
            self.ram_process,
            self.network_process,
        ):
            threading.Thread(target=target, daemon=True).start()

    @staticmethod
    def _fmt_time(ts: float | int | None) -> str:
        if not ts:
            return "N/A"
        try:
            return datetime.fromtimestamp(ts).strftime("%H:%M:%S")
        except (OSError, ValueError, OverflowError):
            return "N/A"

    @staticmethod
    def _fmt_mb(val: float | int | None) -> str:
        if val is None:
            return "0M"
        return f"{val / (1024**2):.0f}M"

    def foreach_process(self, mode: str = "basic") -> list[dict]:
        with self.threading_lock:
            now = time.monotonic()

            if mode == "network":
                cache = sorted(self.network_process_cache, key=lambda x: x.pid if x.pid else 0)
            elif mode == "ram":
                cache = sorted(
                    self.ram_process_cache,
                    key=lambda x: x["memory_info"].rss if x.get("memory_info") else 0,
                    reverse=True,
                )
            elif mode == "cpu":
                cache = sorted(
                    self.cpu_process_cache,
                    key=lambda x: x.get("cpu_percent", 0.0),
                    reverse=True,
                )
            elif mode == "system":
                cache = list(self.system_process_cache)
            else:
                mode = "basic"
                cache = list(self.main_process_cache)

            if not cache:
                return self._rows_by_mode.get(mode, [])

            if now - self.last_times[mode] >= self.page_interval:
                self.indices[mode] += self.page_size
                if self.indices[mode] >= len(cache):
                    self.indices[mode] = 0
                self.last_times[mode] = now

            start = self.indices[mode]
            subset = cache[start : start + self.page_size]
            rows: list[dict] = []

            for info in subset:
                if mode == "basic":
                    mem = info.get("memory_info")
                    rows.append(
                        {
                            "pid": info.get("pid", 0),
                            "name": info.get("name") or "Unknown",
                            "status": info.get("status") or "Unknown",
                            "memory": f"{mem.rss / (1024**2):.1f} MB" if mem else "0 MB",
                            "cpu": f"{info.get('cpu_percent', 0.0):.1f}%",
                            "user_name": info.get("username") or "N/A",
                            "create_time_zone": self._fmt_time(info.get("create_time")),
                        }
                    )

                elif mode == "cpu":
                    rows.append(
                        {
                            "pid": info.get("pid", 0),
                            "name": info.get("name") or "Unknown",
                            "status": info.get("status") or "Unknown",
                            "cpu": f"{info.get('cpu_percent', 0.0):.1f}%",
                            "cpu_user": info.get("cpu_user", 0.0),
                            "cpu_system": info.get("cpu_system", 0.0),
                            "children_user": info.get("children_user", 0.0),
                            "children_system": info.get("children_system", 0.0),
                            "create_time_zone": self._fmt_time(info.get("create_time")),
                        }
                    )

                elif mode == "ram":
                    mem = info.get("memory_info")
                    mem_full = info.get("memory_full_info")
                    io_data = info.get("io_info")
                    rows.append(
                        {
                            "pid": info.get("pid", 0),
                            "name": info.get("name") or "Unknown",
                            "rss": self._fmt_mb(mem.rss if mem else 0),
                            "vms": self._fmt_mb(mem.vms if mem else 0),
                            "ram_percent": f"{info.get('memory_percent', 0.0):.1f}%",
                            "uss": self._fmt_mb(mem_full.uss if mem_full and hasattr(mem_full, "uss") else None)
                            if mem_full and hasattr(mem_full, "uss")
                            else "N/A",
                            "pss": self._fmt_mb(mem_full.pss if mem_full and hasattr(mem_full, "pss") else None)
                            if mem_full and hasattr(mem_full, "pss")
                            else "N/A",
                            "swap": self._fmt_mb(mem_full.swap if mem_full and hasattr(mem_full, "swap") else 0),
                            "read_bytes": self._fmt_mb(io_data.read_bytes if io_data else None) if io_data else "N/A",
                            "write_bytes": self._fmt_mb(io_data.write_bytes if io_data else None) if io_data else "N/A",
                            "create_time_zone": self._fmt_time(info.get("create_time")),
                        }
                    )

                elif mode == "system":
                    cmdline = info.get("cmdline")
                    cmd_str = " ".join(cmdline) if isinstance(cmdline, (list, tuple)) and cmdline else "N/A"
                    rows.append(
                        {
                            "name": info.get("name") or "Unknown",
                            "parentpid": info.get("ppid", "N/A"),
                            "cmd_line": cmd_str[:60],
                            "exe_name": (info.get("exe") or "N/A")[:45],
                            "_num_handle": info.get("num_handles", "N/A"),
                            "_num_threads": info.get("num_threads", 0),
                        }
                    )

                elif mode == "network":
                    conn = info
                    pid = conn.pid
                    p_name = "System"
                    if pid:
                        try:
                            p_name = psutil.Process(pid).name()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            p_name = "Unknown"

                    laddr = f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else "N/A"
                    raddr = f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else "*:*"
                    proto = "TCP" if conn.type == socket.SOCK_STREAM else "UDP"
                    fd = getattr(conn, "fd", -1)
                    family = "IPv4" if conn.family == socket.AF_INET else "IPv6"
                    conn_type = "Stream" if conn.type == socket.SOCK_STREAM else "Dgram"

                    rows.append(
                        {
                            "pid": str(pid) if pid else "0",
                            "process": p_name,
                            "local": laddr,
                            "remote": raddr,
                            "status": str(conn.status),
                            "protocol": proto,
                            "fd": fd,
                            "family": family,
                            "type": conn_type,
                        }
                    )

            self._rows_by_mode[mode] = rows
            return rows

    def _base_table(self, title: str | None = None) -> Table:
        return Table(
            title=title,
            show_header=True,
            header_style="bold gold1",
            border_style="chartreuse3",
            row_styles=["none", "dim"],
            expand=True,
            box=box.SIMPLE,
        )

    def main_process(self) -> None:
        while True:
            raw = []
            for proc in psutil.process_iter(
                ["pid", "name", "status", "memory_info", "create_time", "username"]
            ):
                try:
                    info = proc.info
                    info["cpu_percent"] = proc.cpu_percent(None)
                    raw.append(info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            with self.threading_lock:
                self.main_process_cache = raw
            time.sleep(self.collect_interval)

    def print_main_process(self) -> Table:
        rows = self.foreach_process("basic")
        table = self._base_table("[bold gold1]◈ TEMEL SÜREÇLER // BASIC ◈[/]")
        table.add_column("PID", style="bold gold1", width=7, no_wrap=True)
        table.add_column("Süreç Adı", style="chartreuse3", width=16, no_wrap=True)
        table.add_column("Durum", style="tan", width=9, no_wrap=True)
        table.add_column("RAM", style="orange1", width=10, no_wrap=True)
        table.add_column("CPU", style="bold gold1", width=7, no_wrap=True)
        table.add_column("Kullanıcı", style="chartreuse3", width=12, no_wrap=True)
        table.add_column("Başlangıç", style="tan", width=9, no_wrap=True)

        for proc in rows:
            table.add_row(
                str(proc["pid"]),
                str(proc["name"])[:16],
                str(proc["status"])[:9],
                str(proc["memory"]),
                str(proc["cpu"]),
                str(proc["user_name"])[:12],
                str(proc["create_time_zone"]),
            )
        return table

    def cpu_process(self) -> None:
        for proc in psutil.process_iter():
            try:
                proc.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        while True:
            raw = []
            for proc in psutil.process_iter(["pid", "name", "status", "create_time"]):
                try:
                    info = proc.info
                    info["cpu_percent"] = proc.cpu_percent(None)
                    cpu_times = proc.cpu_times()
                    info["cpu_user"] = cpu_times.user
                    info["cpu_system"] = cpu_times.system
                    info["children_user"] = cpu_times.children_user
                    info["children_system"] = cpu_times.children_system
                    raw.append(info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            with self.threading_lock:
                self.cpu_process_cache = raw
            time.sleep(self.collect_interval)

    def print_cpu_process(self) -> Table:
        rows = self.foreach_process("cpu")
        table = self._base_table("[bold gold1]◈ CPU SÜREÇLERİ // TIMES ◈[/]")
        table.add_column("PID", style="bold gold1", width=7, no_wrap=True)
        table.add_column("Süreç", style="chartreuse3", width=16, no_wrap=True)
        table.add_column("Durum", style="tan", width=9, no_wrap=True)
        table.add_column("CPU %", style="orange1", width=7, no_wrap=True)
        table.add_column("User", style="chartreuse3", width=8, no_wrap=True)
        table.add_column("Sys", style="gold1", width=8, no_wrap=True)
        table.add_column("Ch.User", style="tan", width=8, no_wrap=True)
        table.add_column("Ch.Sys", style="tan", width=8, no_wrap=True)
        table.add_column("Saat", style="chartreuse3", width=9, no_wrap=True)

        for proc in rows:
            table.add_row(
                str(proc["pid"]),
                str(proc["name"])[:16],
                str(proc["status"])[:9],
                str(proc["cpu"]),
                f"{proc.get('cpu_user', 0.0):.1f}",
                f"{proc.get('cpu_system', 0.0):.1f}",
                f"{proc.get('children_user', 0.0):.1f}",
                f"{proc.get('children_system', 0.0):.1f}",
                str(proc["create_time_zone"]),
            )
        return table

    def system_process(self) -> None:
        while True:
            raw = []
            for proc in psutil.process_iter(
                ["pid", "name", "status", "create_time", "cmdline", "exe", "num_threads", "ppid"]
            ):
                try:
                    info = proc.info
                    if self.os_name.startswith("win"):
                        try:
                            info["num_handles"] = proc.num_handles()
                        except Exception:
                            info["num_handles"] = "N/A"
                    else:
                        info["num_handles"] = "N/A"
                    raw.append(info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            with self.threading_lock:
                self.system_process_cache = raw
            time.sleep(self.collect_interval)

    def print_system_process(self) -> Table:
        rows = self.foreach_process("system")
        table = self._base_table("[bold gold1]◈ SİSTEM SÜREÇLERİ // EXEC ◈[/]")
        table.add_column("Süreç", style="bold gold1", width=16, no_wrap=True)
        table.add_column("PPID", style="chartreuse3", width=7, no_wrap=True)
        table.add_column("Komut Satırı", style="tan", ratio=3, no_wrap=True)
        table.add_column("Yol", style="orange1", ratio=2, no_wrap=True)
        table.add_column("Handles", style="gold1", width=8, no_wrap=True)
        table.add_column("Threads", style="chartreuse3", width=8, no_wrap=True)

        for proc in rows:
            table.add_row(
                str(proc["name"])[:16],
                str(proc["parentpid"]),
                str(proc["cmd_line"]),
                str(proc["exe_name"]),
                str(proc["_num_handle"]),
                str(proc["_num_threads"]),
            )
        return table

    def ram_process(self) -> None:
        while True:
            raw = []
            for proc in psutil.process_iter(["pid", "name", "create_time", "username"]):
                try:
                    info = proc.info
                    mem = proc.memory_info()
                    try:
                        mem_full = proc.memory_full_info()
                    except Exception:
                        mem_full = None
                    try:
                        io = proc.io_counters()
                    except Exception:
                        io = None

                    raw.append(
                        {
                            "pid": info.get("pid"),
                            "name": info.get("name") or "Unknown",
                            "memory_info": mem,
                            "memory_full_info": mem_full,
                            "memory_percent": proc.memory_percent(),
                            "io_info": io,
                            "create_time": info.get("create_time", 0),
                            "username": info.get("username") or "N/A",
                        }
                    )
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            with self.threading_lock:
                self.ram_process_cache = raw
            time.sleep(self.collect_interval)

    def print_ram_process(self) -> Table:
        rows = self.foreach_process("ram")
        table = self._base_table("[bold gold1]◈ BELLEK SÜREÇLERİ // MEM & IO ◈[/]")
        table.add_column("Süreç", style="chartreuse3", ratio=2, no_wrap=False, overflow="fold")
        table.add_column("RSS", style="gold1", width=6, justify="right", no_wrap=True)
        table.add_column("VMS", style="tan", width=6, justify="right", no_wrap=True)
        table.add_column("RAM%", style="orange1", width=5, justify="right", no_wrap=True)
        table.add_column("SWP", style="gold1", width=5, justify="right", no_wrap=True)
        table.add_column("R/W", style="chartreuse3", width=9, justify="right", no_wrap=True)

        for proc in rows:
            rw = f"{proc['read_bytes']}/{proc['write_bytes']}"
            table.add_row(
                str(proc["name"]),
                str(proc["rss"]),
                str(proc["vms"]),
                str(proc["ram_percent"]),
                str(proc["swap"]),
                rw,
            )
        return table

    def network_process(self) -> None:
        while True:
            try:
                raw = psutil.net_connections(kind="inet")
            except Exception:
                raw = []

            with self.threading_lock:
                self.network_process_cache = raw
            time.sleep(self.collect_interval)

    def print_network_process(self) -> Table:
        rows = self.foreach_process("network")
        table = self._base_table("[bold gold1]◈ AĞ SÜREÇLERİ // SOCKETS ◈[/]")
        table.add_column("PID", style="bold gold1", width=7, no_wrap=True)
        table.add_column("Süreç", style="chartreuse3", width=14, no_wrap=True)
        table.add_column("Yerel", style="tan", width=18, no_wrap=True)
        table.add_column("Uzak", style="orange1", width=18, no_wrap=True)
        table.add_column("Durum", style="chartreuse3", width=11, no_wrap=True)
        table.add_column("Proto", style="bold gold1", width=6, no_wrap=True)
        table.add_column("FD", style="tan", justify="right", width=5, no_wrap=True)
        table.add_column("Aile", style="chartreuse3", width=6, no_wrap=True)
        table.add_column("Tip", style="orange1", width=7, no_wrap=True)

        for item in rows:
            table.add_row(
                str(item["pid"]),
                str(item["process"])[:14],
                str(item["local"])[:18],
                str(item["remote"])[:18],
                str(item["status"])[:11],
                str(item["protocol"]),
                str(item["fd"]),
                str(item["family"]),
                str(item["type"]),
            )
        return table
