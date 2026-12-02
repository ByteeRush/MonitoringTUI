import platform
import re
import socket
import subprocess
import threading
import time
import psutil
import requests
import speedtest
from rich import box
from rich.table import Table
from rich.text import Text


class Network:
    def __init__(self) -> None:
        self._running = True
        self._lock = threading.Lock()
        self.system = platform.system()
        self.connections: list[dict[str, str]] = []

        self.ip_address = "Calculating..."
        self.netmask = "Calculating..."
        self.network_address = "N/A"
        self.broadcast_address = "N/A"
        self.public_ip_address = "Calculating..."
        self.dhcp_server = "Calculating..."
        self.mac_address = "Calculating..."
        self.dns_list: list[str] = []
        self.gateway = "Calculating..."
        self.open_public_info: dict = {}
        self.speedtest_result = Text("Speedtest bekleniyor...", style="dim tan")

        self.ipconfig_command = ""
        self.ip_route_command = ""

        self._last = psutil.net_io_counters()
        self._traffic_last_time = time.time()
        self.current_net_io = self._last
        self._cached_connections = []
        self._process_cache: dict[int, str] = {}
        self.page = 0
        self._page_last_time = time.time()
        self._public_ip_last_fetch = 0.0

        self.info_ipv4()

        threading.Thread(target=self._heavy_init_worker, daemon=True).start()
        threading.Thread(target=self.connection_collector, daemon=True).start()

    def _heavy_init_worker(self) -> None:
        try:
            if self.system.lower() == "windows":
                self.ipconfig_command = subprocess.check_output(
                    "ipconfig /all", shell=True, text=True, stderr=subprocess.DEVNULL
                )
            else:
                self.ip_route_command = subprocess.check_output(
                    "ip route", shell=True, text=True, stderr=subprocess.DEVNULL
                )

            self.info_public_ip()
            self.dhcp_server_info()
            self.mac_address_info()
            self.dns_servers()
            self.gateway_info()

            req = requests.get("http://ip-api.com/json/", timeout=5)
            if req.status_code == 200:
                with self._lock:
                    self.open_public_info = req.json()
        except Exception:
            pass

    def n_update(self) -> None:
        self.current_net_io = psutil.net_io_counters()

    def public_info(self):
        if not self.open_public_info:
            return Text("Veri yok / Offline", style="orange1")
        return self.print_open_public_info()

    def print_open_public_info(self) -> Text:
        text = Text()
        with self._lock:
            items = list(self.open_public_info.items())

        if not items:
            text.append("Konum / ISP bilgisi bekleniyor...\n", style="dim tan")
            return text

        for key, value in items[:10]:
            text.append(f"{str(key).capitalize():13}", style="bold gold1")
            text.append(f": {value}\n", style="chartreuse3")
        return text

    def connection_collector(self) -> None:
        while self._running:
            try:
                data = psutil.net_connections(kind="inet")
                with self._lock:
                    self._cached_connections = data
            except Exception:
                pass
            time.sleep(3)

    def update_connections(self) -> None:
        per_page = 18
        now = time.time()

        if now - self._page_last_time >= 5:
            self._page_last_time = now
            self.page += 1

        with self._lock:
            raw = list(self._cached_connections)

        if not raw:
            return

        total = len(raw)
        start = self.page * per_page
        if start >= total:
            self.page = 0
            start = 0

        end = start + per_page
        self.connections.clear()

        for conn in raw[start:end]:
            if not conn.pid:
                continue

            pid = conn.pid
            if pid not in self._process_cache:
                try:
                    self._process_cache[pid] = psutil.Process(pid).name()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    self._process_cache[pid] = "N/A"

            process_name = self._process_cache[pid]
            local = f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else "0.0.0.0:*"
            remote = f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else "*:*"
            protocol = "TCP" if conn.type == socket.SOCK_STREAM else "UDP"

            self.connections.append(
                {
                    "pid": str(pid),
                    "process": process_name,
                    "local": local,
                    "remote": remote,
                    "status": str(conn.status),
                    "protocol": protocol,
                }
            )

    def print_it(self) -> Table:
        self.update_connections()
        table = Table(
            title=f"[bold gold1]◈ AKTİF BAĞLANTILAR // SAYFA {self.page + 1} ◈[/]",
            show_header=True,
            header_style="bold gold1",
            border_style="chartreuse3",
            row_styles=["none", "dim"],
            expand=True,
            box=box.SIMPLE,
        )

        table.add_column("PID", style="bold gold1", width=7)
        table.add_column("Süreç", style="chartreuse3", ratio=2)
        table.add_column("Yerel Adres", style="tan", ratio=3)
        table.add_column("Uzak Adres", style="orange1", ratio=3)
        table.add_column("Durum", style="bold chartreuse3", width=12)
        table.add_column("Proto", justify="center", style="bold gold1", width=6)

        for conn in self.connections:
            table.add_row(
                conn["pid"],
                conn["process"][:18],
                conn["local"],
                conn["remote"],
                conn["status"],
                conn["protocol"],
            )

        return table

    def info_public_ip(self) -> str:
        now = time.time()
        if now - self._public_ip_last_fetch < 60 and self.public_ip_address not in ("Calculating...", "Offline"):
            return self.public_ip_address

        try:
            response = requests.get("https://api.ipify.org?format=json", timeout=3)
            if response.status_code == 200:
                self.public_ip_address = response.json().get("ip", "N/A")
                self._public_ip_last_fetch = now
        except Exception:
            self.public_ip_address = "Offline"

        return self.public_ip_address

    def dns_servers(self) -> None:
        try:
            if self.system.lower() == "windows":
                self.dns_list = re.findall(r"DNS Servers[ .]*: (\d+\.\d+\.\d+\.\d+)", self.ipconfig_command)
            else:
                with open("/etc/resolv.conf", encoding="utf-8", errors="ignore") as f:
                    self.dns_list = re.findall(r"nameserver (\d+\.\d+\.\d+\.\d+)", f.read())
        except Exception:
            self.dns_list = []

    def gateway_info(self) -> None:
        try:
            if self.system.lower() == "windows":
                match = re.search(r"Default Gateway[ .]*: (\d+\.\d+\.\d+\.\d+)", self.ipconfig_command)
                self.gateway = match.group(1) if match else "N/A"
            else:
                match = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", self.ip_route_command)
                self.gateway = match.group(1) if match else "N/A"
        except Exception:
            self.gateway = "N/A"

    def dhcp_server_info(self) -> None:
        try:
            if self.system.lower() == "windows":
                for line in self.ipconfig_command.splitlines():
                    if re.search(r"DHCP", line, re.IGNORECASE):
                        ip_match = re.search(r"\d+\.\d+\.\d+\.\d+", line)
                        if ip_match:
                            self.dhcp_server = ip_match.group()
                            return
                self.dhcp_server = "N/A"
            else:
                for line in self.ip_route_command.splitlines():
                    if line.startswith("default"):
                        ip_match = re.search(r"\d+\.\d+\.\d+\.\d+", line)
                        if ip_match:
                            self.dhcp_server = ip_match.group()
                            return
                self.dhcp_server = "N/A"
        except Exception as e:
            self.dhcp_server = f"Hata: {e}"

    def broadcast_calculator(self) -> None:
        try:
            ipo1, ipo2, ipo3, ipo4 = [int(x) for x in self.ip_address.split(".")]
            net1, net2, net3, net4 = [int(x) for x in self.netmask.split(".")]
            self.broadcast_address = (
                f"{ipo1 | (255 - net1)}."
                f"{ipo2 | (255 - net2)}."
                f"{ipo3 | (255 - net3)}."
                f"{ipo4 | (255 - net4)}"
            )
        except Exception:
            self.broadcast_address = "N/A"

    def network_address_calculator(self) -> None:
        try:
            ipo1, ipo2, ipo3, ipo4 = [int(x) for x in self.ip_address.split(".")]
            net1, net2, net3, net4 = [int(x) for x in self.netmask.split(".")]
            self.network_address = f"{ipo1 & net1}.{ipo2 & net2}.{ipo3 & net3}.{ipo4 & net4}"
        except Exception:
            self.network_address = "N/A"

    def info_ipv4(self) -> Text:
        net_if_addrs = psutil.net_if_addrs()
        text = Text()

        for interface_name, addresses in net_if_addrs.items():
            for addr in addresses:
                if addr.family == socket.AF_INET:
                    if addr.address == "127.0.0.1":
                        continue

                    if self.ip_address != addr.address and addr.netmask:
                        self.ip_address = addr.address
                        self.netmask = addr.netmask
                        self.network_address_calculator()
                        self.broadcast_calculator()

                    text.append(f"{'Arayüz:':12}", style="bold gold1")
                    text.append(f"{interface_name}\n", style="chartreuse3")
                    text.append(f"{'IPv4:':12}", style="bold gold1")
                    text.append(f"{addr.address}\n", style="tan")
                    text.append(f"{'Netmask:':12}", style="bold gold1")
                    text.append(f"{addr.netmask}\n", style="tan")
                    text.append(f"{'Network:':12}", style="bold gold1")
                    text.append(f"{self.network_address}\n", style="chartreuse3")
                    text.append(f"{'Broadcast:':12}", style="bold gold1")
                    text.append(f"{self.broadcast_address}\n", style="orange1")
                    text.append("-" * 24 + "\n", style="dim tan")

        return text

    def info_ipv6(self) -> Text:
        text = Text()
        net_if_addrs = psutil.net_if_addrs()

        for interface_name, addresses in net_if_addrs.items():
            for addr in addresses:
                if addr.family == socket.AF_INET6:
                    clean_addr = addr.address.split("%")[0]
                    text.append(f"{'Arayüz:':12}", style="bold gold1")
                    text.append(f"{interface_name}\n", style="chartreuse3")
                    text.append(f"{'IPv6:':12}", style="bold gold1")
                    text.append(f"{clean_addr}\n", style="tan")
                    text.append("-" * 24 + "\n", style="dim tan")

        return text

    def host_info(self) -> Text:
        text = Text()
        hostname = socket.gethostname()
        dns_str = ", ".join(self.dns_list) if self.dns_list else "N/A"
        mac = self.mac_address.replace("-", ":") if self.mac_address else "N/A"

        text.append(f"{'Hostname:':13}", style="bold gold1")
        text.append(f"{hostname}\n", style="chartreuse3")
        text.append(f"{'Public IP:':13}", style="bold gold1")
        text.append(f"{self.public_ip_address}\n", style="orange1")
        text.append(f"{'Gateway:':13}", style="bold gold1")
        text.append(f"{self.gateway}\n", style="chartreuse3")
        text.append(f"{'DHCP:':13}", style="bold gold1")
        text.append(f"{self.dhcp_server}\n", style="tan")
        text.append(f"{'MAC:':13}", style="bold gold1")
        text.append(f"{mac}\n", style="tan")
        text.append(f"{'DNS:':13}", style="bold gold1")
        text.append(f"{dns_str}\n", style="chartreuse3")
        return text

    def mac_address_info(self) -> None:
        if self.system.lower() == "windows":
            try:
                output = subprocess.check_output("getmac", shell=True, text=True, stderr=subprocess.DEVNULL)
                match = re.search(r"([0-9A-F]{2}-){5}[0-9A-F]{2}", output, re.I)
                self.mac_address = match.group(0) if match else "N/A"
            except Exception:
                self.mac_address = "N/A"
        else:
            try:
                output = subprocess.check_output("ip link", shell=True, text=True, stderr=subprocess.DEVNULL)
                match = re.search(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", output, re.I)
                self.mac_address = match.group(0) if match else "N/A"
            except Exception:
                self.mac_address = "N/A"

    def first_panel_network_info(self) -> Text:
        out = Text()
        out.append_text(self.host_info())
        out.append("\n")
        out.append_text(self.info_ipv4())
        out.append("\n")
        out.append_text(self.net_info2())
        return out

    def upload_and_download_info(self) -> Text:
        text = Text()
        value = psutil.net_io_counters()
        if value is None:
            return Text("I/O N/A\n", style="dim tan")
        text.append(f"Download : {value.bytes_recv / (1024**2):.2f} MB\n", style="bold chartreuse3")
        text.append(f"Upload   : {value.bytes_sent / (1024**2):.2f} MB\n", style="bold gold1")
        return text

    def network_speed_in(self) -> Text:
        now = time.time()
        cur = psutil.net_io_counters()
        if cur is None or self._last is None:
            return Text("Hız N/A\n", style="dim tan")

        dt = now - self._traffic_last_time
        if dt <= 0:
            return Text("Hesaplanıyor...\n", style="dim tan")

        down = (cur.bytes_recv - self._last.bytes_recv) / dt / 1024
        up = (cur.bytes_sent - self._last.bytes_sent) / dt / 1024

        self._last = cur
        self._traffic_last_time = now

        text = Text()
        text.append(f"↓ {down:.1f} KB/s\n", style="bold chartreuse3")
        text.append(f"↑ {up:.1f} KB/s\n", style="bold gold1")
        return text

    def start_speedtest(self) -> None:
        threading.Thread(target=self._run_speedtest, daemon=True).start()

    def _run_speedtest(self) -> None:
        try:
            self.speedtest_result = Text("Ölçüm yapılıyor...", style="bold gold1")
            st = speedtest.Speedtest(secure=True)
            st.get_best_server()
            download_speed = st.download() / (1024 * 1024)
            upload_speed = st.upload() / (1024 * 1024)
            ping = st.results.ping

            res = Text()
            res.append(f"Download : {download_speed:.2f} MB/s\n", style="bold chartreuse3")
            res.append(f"Upload   : {upload_speed:.2f} MB/s\n", style="bold gold1")
            res.append(f"Ping     : {ping:.0f} ms\n", style="bold orange1")
            self.speedtest_result = res
        except Exception as e:
            self.speedtest_result = Text(f"Speedtest N/A: {str(e)[:32]}", style="bold orange1")

    def net_info2(self) -> Text:
        net_if_stats = psutil.net_if_stats()
        text = Text()
        for iface_name, stats in net_if_stats.items():
            status_txt = "UP" if stats.isup else "DOWN"
            status_style = "bold chartreuse3" if stats.isup else "bold orange1"
            text.append(f"{iface_name}: ", style="bold gold1")
            text.append(f"{status_txt} ", style=status_style)
            text.append(f"({stats.speed}Mb / MTU {stats.mtu})\n", style="tan")
        return text
