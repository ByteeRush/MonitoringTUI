import locale
import platform
import subprocess
import threading
import time
import keyboard
from rich import box
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.spinner import Spinner
from rich.text import Text

# -----------------------------
from SYSTEMINFOMODULE.cpu_info import CPU
from SYSTEMINFOMODULE.disk_info import Disk
from SYSTEMINFOMODULE.network_info import Network
from SYSTEMINFOMODULE.process_info import Process
from SYSTEMINFOMODULE.ram_info import RAM
from SYSTEMINFOMODULE.sysinfo import Sysinfo


class System:
    def __init__(self) -> None:
        keyboard.add_hotkey("1", self.toggle_network_info)
        keyboard.add_hotkey("2", self.toogle_all_process_info)
        keyboard.add_hotkey("i", self.toogle_input)

        self.input = False
        self.show_network_info = False
        self.all_process_info = False
        self.show_sysinfo = False
        self.system = platform.system()

        self.proc = Process()
        self.cpu = CPU()
        self.ram = RAM()
        self.disk = Disk()
        self.network = Network()
        self.sysinfo = Sysinfo()

        self._speedtest_started = False
        self._speedtest_lock = threading.Lock()
        self._speedtest_renderable = Text("Speedtest bekleniyor...", style="dim tan")

        self._cycle_state: dict[str, tuple[float, int]] = {}
        self._render_cache: dict[str, tuple[float, object]] = {}
        self._last_sys_update = 0.0
        self._last_cmd_panel: Panel | None = None

        self.console = Console(
            color_system="truecolor",
            force_terminal=True,
            emoji=True,
            highlight=False,
            soft_wrap=True,
            record=False,
        )
        self.prompt = Prompt()
        self.layout = Layout(name="root")
        self.built_layout()

    def _cached_panel(
        self,
        cache_key: str,
        ttl: float,
        builder,
        title: str,
        border: str = "gold1",
        subtitle: str | None = None,
        padding: tuple[int, int] = (0, 1),
    ) -> Panel:
        now = time.monotonic()
        cached = self._render_cache.get(cache_key)
        if cached is not None and (now - cached[0]) < ttl:
            renderable = cached[1]
        else:
            renderable = builder()
            self._render_cache[cache_key] = (now, renderable)

        return Panel(
            renderable,
            title=f"[bold {border}]◈ {title} ◈[/]",
            subtitle=f"[dim tan]{subtitle}[/]" if subtitle else None,
            title_align="left",
            subtitle_align="right",
            box=box.SQUARE,
            border_style=border,
            padding=padding,
        )

    def _panel(
        self,
        renderable,
        title: str,
        border: str = "gold1",
        subtitle: str | None = None,
        padding: tuple[int, int] = (0, 1),
    ) -> Panel:
        return Panel(
            renderable,
            title=f"[bold {border}]◈ {title} ◈[/]",
            subtitle=f"[dim tan]{subtitle}[/]" if subtitle else None,
            title_align="left",
            subtitle_align="right",
            box=box.SQUARE,
            border_style=border,
            padding=padding,
        )

    def _section(self, label: str, style: str = "dim tan") -> Rule:
        return Rule(title=f"[{style}]░░ {label} ░░[/]", style=style)

    def _cycle_view(self, key: str, interval: float, items: list[tuple[str, object]]) -> tuple[str, object, int]:
        now = time.monotonic()
        if key not in self._cycle_state:
            self._cycle_state[key] = (now, 0)

        last_t, idx = self._cycle_state[key]
        if now - last_t >= interval:
            last_t = now
            idx = (idx + 1) % max(1, len(items))
            self._cycle_state[key] = (last_t, idx)

        label, renderable = items[idx]
        left = max(0, int(interval - (now - last_t)))
        return label, renderable, left

    # Toggle Functions
    def toggle_network_info(self) -> None:
        self.show_network_info = not self.show_network_info
        if self.show_network_info:
            self.all_process_info = False
            self._trigger_speedtest_async()
        self._render_cache.clear()

    def toogle_all_process_info(self) -> None:
        self.all_process_info = not self.all_process_info
        if self.all_process_info:
            self.show_network_info = False
        self._render_cache.clear()

    def toogle_input(self) -> None:
        if not self.input:
            self.input = True

    def _trigger_speedtest_async(self) -> None:
        with self._speedtest_lock:
            if self._speedtest_started or not hasattr(self.network, "start_speedtest"):
                return
            self._speedtest_started = True
            self._speedtest_renderable = Text("Speedtest çalışıyor...", style="bold gold1")

        def _worker() -> None:
            try:
                self.network.start_speedtest()
                res = getattr(self.network, "speedtest_result", None)
                with self._speedtest_lock:
                    self._speedtest_renderable = (
                        res if res is not None else Text("Speedtest tamamlandı.", style="chartreuse3")
                    )
            except Exception as exc:
                with self._speedtest_lock:
                    self._speedtest_renderable = Text(f"Speedtest N/A: {exc}", style="orange1")

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_cmd_panel(self) -> None:
        cmd_slot = self.layout.get("cmd_panel")
        if not cmd_slot:
            return

        if self._last_cmd_panel is not None:
            cmd_slot.update(self._last_cmd_panel)
        else:
            spinner = Spinner(
                "dots",
                text=" [bold gold1]HOLO-CMD >:[/] [dim tan]Komut girmek için [bold chartreuse3]i[/] basın...[/]",
            )
            cmd_slot.update(
                self._panel(
                    spinner,
                    title="KOMUT TERMİNALİ // BEKLEMEDE",
                    border="gold1",
                    subtitle="cmd <komut> • exit",
                    padding=(0, 1),
                )
            )

    # Layout Design Function
    def built_layout(self) -> None:
        if self.show_network_info:
            self.layout.split(
                Layout(name="net_header", size=3),
                Layout(name="net_body"),
                Layout(name="net_footer", size=3),
            )
            self.layout["net_body"].split_row(
                Layout(name="network_panel_one", ratio=2),
                Layout(name="network_panel_two", ratio=3),
                Layout(name="network_process_panel", ratio=4),
            )
            self.layout["network_panel_two"].split_column(
                Layout(name="net_metrics_top", ratio=1),
                Layout(name="net_metrics_bottom", ratio=1),
            )

        elif self.all_process_info:
            self.layout.split_column(
                Layout(name="proc_top", ratio=1),
                Layout(name="proc_bottom", ratio=1),
            )
            self.layout["proc_top"].split_row(
                Layout(name="basic_proc", ratio=1),
                Layout(name="cpu_proc", ratio=1),
            )
            self.layout["proc_bottom"].split_row(
                Layout(name="ram", ratio=1),
                Layout(name="proc_sub_main2", ratio=1),
                Layout(name="network", ratio=1),
            )

        else:
            self.layout.split(
                Layout(name="header", size=4),
                Layout(name="sysinfo_body"),
                Layout(name="footer", size=3),
            )
            self.layout["sysinfo_body"].split_row(
                Layout(name="left_stack", ratio=2),
                Layout(name="cmd_panel", ratio=2),
                Layout(name="right_stack", ratio=3),
            )
            self.layout["left_stack"].split_column(
                Layout(name="ram_block", ratio=1),
                Layout(name="disk_block", ratio=1),
            )
            self.layout["right_stack"].split_column(
                Layout(name="cpu_block", ratio=3),
                Layout(name="net_sys_block", ratio=2),
            )

            self._apply_cmd_panel()

    # Process Mode Panels
    def main_process_layout(self) -> None:
        self.layout["basic_proc"].update(
            self._cached_panel("proc_basic", 1.0, self.proc.print_main_process, "TEMEL İŞLEMLER // PROC", "gold1")
        )

    def cpu_process_layout(self) -> None:
        self.layout["cpu_proc"].update(
            self._cached_panel("proc_cpu", 1.0, self.proc.print_cpu_process, "CPU İŞLEMLERİ // PROC", "chartreuse3")
        )

    def sys_process_layout(self) -> None:
        self.layout["proc_sub_main2"].update(
            self._cached_panel("proc_sys", 1.0, self.proc.print_system_process, "SİSTEM İŞLEMLERİ // SYS", "orange1")
        )

    def ram_process_layout(self) -> None:
        self.layout["ram"].update(
            self._cached_panel("proc_ram", 1.0, self.proc.print_ram_process, "BELLEK İŞLEMLERİ // RAM", "chartreuse3")
        )

    def network_process_layout(self) -> None:
        self.layout["network"].update(
            self._cached_panel("proc_net", 1.0, self.proc.print_network_process, "AĞ İŞLEMLERİ // NET", "gold1")
        )

    # Network Mode Panels
    def network_header(self) -> None:
        self.layout["net_header"].update(
            self._panel(
                Text("SYSINFO V6 // GELİŞMİŞ AĞ İZLEME", style="bold gold1"),
                "AĞ MODU // AKTİF",
                "chartreuse3",
                subtitle=f"{self.system} • {time.strftime('%H:%M:%S')}",
            )
        )

    def network_body_b1(self) -> None:
        def _build() -> Group:
            sub_label, view, left = self._cycle_view(
                "net_left_info",
                16.0,
                [
                    (
                        "HOST & IPV4",
                        Group(
                            self.network.host_info(),
                            self._section("IPV4"),
                            self.network.info_ipv4(),
                        ),
                    ),
                    (
                        "ARAYÜZLER & IPV6",
                        Group(
                            self.network.net_info2(),
                            self._section("IPV6"),
                            self.network.info_ipv6(),
                        ),
                    ),
                ],
            )
            return Group(Text(f"[{sub_label} • {left}s]", style="dim tan"), view)

        self.layout["network_panel_one"].update(
            self._cached_panel("net_b1", 0.75, _build, "AĞ ÖZETİ // IFACE", "chartreuse3")
        )

    def network_body_b2(self) -> None:
        def _build_top() -> Group:
            return Group(
                self.network.upload_and_download_info(),
                self._section("ANLIK HIZ"),
                self.network.network_speed_in(),
            )

        self.layout["net_metrics_top"].update(
            self._cached_panel("net_top", 0.75, _build_top, "TRAFİK & HIZ // TX-RX", "gold1", "LIVE")
        )

        with self._speedtest_lock:
            st_view = self._speedtest_renderable

        def _build_bottom() -> Group:
            return Group(
                st_view,
                self._section("KONUM & ISP"),
                self.network.print_open_public_info(),
            )

        self.layout["net_metrics_bottom"].update(
            self._cached_panel("net_bottom", 1.0, _build_bottom, "SPEEDTEST & BAĞLANTI // NET", "orange1", "GEO/BENCH")
        )

    def network_body_b3(self) -> None:
        self.layout["network_process_panel"].update(
            self._cached_panel("net_b3", 1.0, self.network.print_it, "AĞ BAĞLANTILARI // SOCKETS", "gold1", "TCP/UDP")
        )

    def network_footer(self) -> None:
        self.layout["net_footer"].update(
            Panel(
                f"[bold gold1]NET-CMD >:[/] [dim tan][1] Ana/Ağ Çıkış • [2] Süreçler • [i] Komut • Saat: {time.strftime('%H:%M:%S')}[/]",
                title="[bold gold1]◈ AĞ İZLEME // AKTİF ◈[/]",
                box=box.SQUARE,
                border_style="gold1",
                padding=(0, 1),
            )
        )

    # Sysinfo Mode Panels
    def sysinfo_header(self) -> None:
        self.layout["header"].update(
            self._cached_panel(
                "sys_hdr",
                1.0,
                self.sysinfo.get_header_text,
                "SYSINFO V6 // HOLO-TELEMETRİ",
                "gold1",
                subtitle=f"{self.system} • {time.strftime('%H:%M:%S')}",
            )
        )

    def sysinfo_cpu_block(self) -> None:
        def _build() -> tuple[str, int, Group]:
            sub_label, view, left = self._cycle_view(
                "cpu_block",
                18.0,
                [
                    (
                        "GENEL & ÇEKİRDEK",
                        Group(
                            self.cpu.progress_cpu_info(),
                            self._section("ÇEKİRDEKLER"),
                            self.cpu.all_core(),
                        ),
                    ),
                    (
                        "ISI & FREKANS",
                        Group(
                            self.cpu.progress_cpu_info(),
                            self._section("TERMAL & SAAT"),
                            self.cpu.thermal_state(),
                            self.cpu.freq_info(),
                        ),
                    ),
                    (
                        "ZAMAN & İSTATİSTİK",
                        Group(
                            self.cpu.progress_cpu_info(),
                            self._section("CPU TIMES & STATS"),
                            self.cpu.cpu_times_info(),
                            self.cpu.cpu_stats_info(),
                        ),
                    ),
                ],
            )
            return sub_label, left, view

        now = time.monotonic()
        cached = self._render_cache.get("cpu_block_data")
        if cached is not None and (now - cached[0]) < 0.6:
            sub_label, left, view = cached[1]
        else:
            sub_label, left, view = _build()
            self._render_cache["cpu_block_data"] = (now, (sub_label, left, view))

        self.layout["cpu_block"].update(
            self._panel(view, f"CPU // {sub_label}", "gold1", f"{left}s")
        )

    def sysinfo_ram_block(self) -> None:
        def _build() -> tuple[str, int, object]:
            sub_label, view, left = self._cycle_view(
                "ram_block",
                16.0,
                [
                    (
                        "RAM & SÜREÇLER",
                        Group(
                            self.ram.ram_usage_info(),
                            self._section("SÜREÇLER"),
                            self.ram.ram_process(),
                        ),
                    ),
                    (
                        "SÜREÇ TABLOSU",
                        self.ram.ram_process(),
                    ),
                ],
            )
            return sub_label, left, view

        now = time.monotonic()
        cached = self._render_cache.get("ram_block_data")
        if cached is not None and (now - cached[0]) < 0.75:
            sub_label, left, view = cached[1]
        else:
            sub_label, left, view = _build()
            self._render_cache["ram_block_data"] = (now, (sub_label, left, view))

        self.layout["ram_block"].update(
            self._panel(view, f"RAM // {sub_label}", "chartreuse3", f"{left}s")
        )

    def sysinfo_disk_block(self) -> None:
        def _build() -> tuple[str, int, Group]:
            sub_label, view, left = self._cycle_view(
                "disk_block",
                18.0,
                [
                    (
                        "BAR & HIZ",
                        Group(
                            self.disk.disk_usage_progressbar(),
                            self._section("I/O HIZ"),
                            self.disk.disk_io_speed(),
                        ),
                    ),
                    (
                        "I/O & BÖLÜMLER",
                        Group(
                            self.disk.disk_io_info(),
                            self._section("BÖLÜMLER"),
                            self.disk.disk_usage(),
                        ),
                    ),
                ],
            )
            return sub_label, left, view

        now = time.monotonic()
        cached = self._render_cache.get("disk_block_data")
        if cached is not None and (now - cached[0]) < 0.75:
            sub_label, left, view = cached[1]
        else:
            sub_label, left, view = _build()
            self._render_cache["disk_block_data"] = (now, (sub_label, left, view))

        self.layout["disk_block"].update(
            self._panel(view, f"DİSK // {sub_label}", "chartreuse3", f"{left}s")
        )

    def sysinfo_net_sys_block(self) -> None:
        with self._speedtest_lock:
            st_view = self._speedtest_renderable

        def _build() -> tuple[str, int, Group]:
            sub_label, view, left = self._cycle_view(
                "net_sys_block",
                16.0,
                [
                    (
                        "SİSTEM & TRAFİK",
                        Group(
                            self.sysinfo.all_info(),
                            self._section("AĞ TRAFİĞİ"),
                            self.network.upload_and_download_info(),
                            self.network.network_speed_in(),
                        ),
                    ),
                    (
                        "SPEEDTEST & SİSTEM",
                        Group(
                            st_view,
                            self._section("SİSTEM"),
                            self.sysinfo.all_info(),
                        ),
                    ),
                ],
            )
            return sub_label, left, view

        now = time.monotonic()
        cached = self._render_cache.get("net_sys_block_data")
        if cached is not None and (now - cached[0]) < 0.75:
            sub_label, left, view = cached[1]
        else:
            sub_label, left, view = _build()
            self._render_cache["net_sys_block_data"] = (now, (sub_label, left, view))

        self.layout["net_sys_block"].update(
            self._panel(view, f"SİSTEM & AĞ // {sub_label}", "gold1", f"{left}s")
        )

    def sysinfo_footer(self) -> None:
        self.layout["footer"].update(
            Panel(
                "[bold gold1]HOLO-CMD >:[/] [dim tan][i] Komut gir • [1] Ağ • [2] Süreçler • 'exit' Çıkış[/]",
                title="[bold gold1]◈ KOMUT GIRISI // AKTIF ◈[/]",
                box=box.SQUARE,
                border_style="gold1",
                padding=(0, 1),
            )
        )

    def run(self) -> None:
        current_mode = -1
        encoding = locale.getpreferredencoding(False) or "utf-8"

        def _format_cmd_panel(
            body_text: str,
            title: str,
            border: str,
            meta: str,
            prefix_lines: bool = False,
        ) -> Panel:
            header = Text.from_markup(f"[bold {border}]▶ {meta}[/]\n[dim tan]{'─' * 28}[/]\n")

            if prefix_lines:
                formatted_lines = [
                    f"[bold {border}]>[/] [bold white]{ln}[/]"
                    for ln in body_text.splitlines()
                ]
                content = Text.from_markup("\n".join(formatted_lines), overflow="fold")
            else:
                content = Text(body_text, style=f"bold {border}", overflow="fold")

            return self._panel(
                Group(header, content),
                title=title,
                border=border,
                subtitle="HOLO-SHELL",
                padding=(0, 1),
            )

        with Live(self.layout, console=self.console, refresh_per_second=6, screen=True) as live:
            while True:
                if self.input:
                    keyboard.unhook_all()
                    live.stop()
                    self.console.clear()
                    self.console.print(
                        Panel(
                            "[bold gold1]HOLO-CMD >:[/] [dim tan]Komut girin (örn: cmd ls veya cmd ping -c 4 8.8.8.8)...[/]",
                            title="[bold gold1]◈ KOMUT GIRISI // AKTIF ◈[/]",
                            box=box.SQUARE,
                            border_style="gold1",
                        )
                    )
                    raw_msg = self.prompt.ask(" [bold gold1]  />[/]")
                    message = (raw_msg or "").strip()
                    if message.lower().startswith("icmd"):
                        message = message[1:].strip()

                    if message.lower() == "exit":
                        break

                    if message.lower().startswith("cmd"):
                        parts = message.split(maxsplit=1)
                        if len(parts) < 2 or not parts[1].strip():
                            self._last_cmd_panel = _format_cmd_panel(
                                "Kullanım: cmd <komut>\nÖrnek: cmd ls -la",
                                title="KOMUT UYARISI // CMD",
                                border="orange1",
                                meta="SYNTAX // EKSIK ARGUMAN",
                            )
                        else:
                            command_str = parts[1].strip()
                            try:
                                proc = subprocess.run(
                                    command_str,
                                    shell=True,
                                    text=True,
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT,
                                    encoding=encoding,
                                    errors="replace",
                                    timeout=6,
                                )
                                combined = proc.stdout or ""
                                lines = [ln.rstrip() for ln in combined.splitlines() if ln.strip()]
                                shown = lines[-14:]
                                display_text = "\n".join(shown) if shown else "[BOŞ ÇIKTI]"

                                if proc.returncode == 0:
                                    self._last_cmd_panel = _format_cmd_panel(
                                        display_text,
                                        title=f"TERMİNAL // {command_str}",
                                        border="chartreuse3",
                                        meta=f"EXIT:0 • {len(shown)} SATIR",
                                        prefix_lines=True,
                                    )
                                else:
                                    self._last_cmd_panel = _format_cmd_panel(
                                        display_text,
                                        title="KOMUT HATASI // ERR",
                                        border="orange1",
                                        meta=f"EXIT:{proc.returncode} • HATA",
                                        prefix_lines=True,
                                    )
                            except subprocess.TimeoutExpired as e:
                                partial = ""
                                if e.output:
                                    raw_out = (
                                        e.output.decode(encoding, errors="replace")
                                        if isinstance(e.output, bytes)
                                        else e.output
                                    )
                                    p_lines = [ln.rstrip() for ln in raw_out.splitlines() if ln.strip()]
                                    partial = "\n".join(p_lines[-10:])
                                msg = partial or "Komut 6 saniyede bitmedi (zaman aşımı)."
                                self._last_cmd_panel = _format_cmd_panel(
                                    msg,
                                    title="ZAMAN AŞIMI // TIMEOUT",
                                    border="orange1",
                                    meta="TIMEOUT:6s",
                                    prefix_lines=True,
                                )
                            except Exception as e:
                                self._last_cmd_panel = _format_cmd_panel(
                                    f"Sistem Hatası: {e}",
                                    title="HATA // SYS",
                                    border="orange1",
                                    meta="EXCEPTION // SYS",
                                )
                    else:
                        self._last_cmd_panel = _format_cmd_panel(
                            f"Girdi: {message or '(boş)'}\nKomut çalıştırmak için 'cmd <komut>' yazın.",
                            title="KOMUT BİLGİSİ // HOLO-CMD",
                            border="gold1",
                            meta="STANDBY // CMD BEKLENIYOR",
                        )

                    self.input = False
                    self._render_cache.clear()
                    keyboard.add_hotkey("1", self.toggle_network_info)
                    keyboard.add_hotkey("2", self.toogle_all_process_info)
                    keyboard.add_hotkey("i", self.toogle_input)
                    self.built_layout()
                    self._apply_cmd_panel()
                    current_mode = 0 if (not self.show_network_info and not self.all_process_info) else (
                        1 if self.show_network_info else 2
                    )
                    live.start()
                    live.update(self.layout, refresh=True)

                if self.show_network_info:
                    mode = 1
                elif self.all_process_info:
                    mode = 2
                else:
                    mode = 0

                if mode != current_mode:
                    self.built_layout()
                    live.update(self.layout, refresh=True)
                    current_mode = mode

                now = time.monotonic()
                if now - self._last_sys_update >= 0.5:
                    self._last_sys_update = now
                    try:
                        self.cpu.c_update()
                        if hasattr(self.disk, "d_update"):
                            self.disk.d_update()
                        if hasattr(self.network, "n_update"):
                            self.network.n_update()
                    except Exception as e:
                        error_msg = Text(f"Hata: {e}", style="bold orange1")
                        footer = self.layout.get("footer") or self.layout.get("net_footer")
                        if footer:
                            footer.update(self._panel(error_msg, "UYARI // HATA", "orange1"))

                try:
                    if mode == 1:
                        self.network_header()
                        self.network_body_b1()
                        self.network_body_b2()
                        self.network_body_b3()
                        if self.layout.get("net_footer"):
                            self.network_footer()

                    elif mode == 2:
                        self.main_process_layout()
                        self.cpu_process_layout()
                        self.sys_process_layout()
                        self.ram_process_layout()
                        self.network_process_layout()

                    else:
                        self.sysinfo_header()
                        self.sysinfo_cpu_block()
                        self.sysinfo_ram_block()
                        self.sysinfo_disk_block()
                        self.sysinfo_net_sys_block()
                        self._apply_cmd_panel()
                        if self.layout.get("footer"):
                            self.sysinfo_footer()

                except Exception as e:
                    error_msg = Text(f"Hata: {e}", style="bold orange1")
                    footer = self.layout.get("footer") or self.layout.get("net_footer")
                    if footer:
                        footer.update(self._panel(error_msg, "UYARI // HATA", "orange1"))

                time.sleep(0.1)
if __name__ == "__main__":
    app = System()
    app.run()
