import psutil
from rich.text import Text
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn
import time
import platform
import subprocess


class Disk:
    def __init__(self) -> None:
        self._last_io = psutil.disk_io_counters()
        self._last_time = time.time()

    def disk_usage(self):
        text = Text()

        for part in psutil.disk_partitions():
            if not part.fstype:
                continue

            usage = psutil.disk_usage(part.mountpoint)

            text.append(f"Disk : {part.mountpoint}\n", style="bold green")
            text.append(f"Toplam : {usage.total / (1024**3):.1f} GB\n")
            text.append(f"Kullanılan : {usage.used / (1024**3):.1f} GB\n")
            text.append(f"Boş : {usage.free / (1024**3):.1f} GB\n")
            text.append("-" * 40 + "\n", style="dim")

        return text

    def disk_usage_progressbar(self):
        progress = Progress(
            TextColumn("{task.description}"),
            BarColumn(bar_width=80, style="cyan"),
            TextColumn("{task.percentage:.0f}%"),
            expand=False,
        )

        for part in psutil.disk_partitions():
            if not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except PermissionError:
                continue

            progress.add_task(
                f"Disk {part.mountpoint}",
                total=100,
                completed=usage.percent,
            )

        return progress

    def disk_io_info(self):
	    text = Text()
	    io = psutil.disk_io_counters()

	    text.append(f"Read Bytes  : {io.read_bytes / (1024 ** 3):.4f} GB\n", style="bold green")
	    text.append(f"Write Bytes : {io.write_bytes / (1024 ** 3):.4f} GB\n", style="orange1")
	    text.append(f"Read Count  : {io.read_count}\n", style="cyan")
	    text.append(f"Write Count : {io.write_count}\n", style="cyan")

	    return text


    def disk_partitions_info(self):
        text = Text()

        for part in psutil.disk_partitions(all=False):
            text.append(f"Aygıt        : {part.device}\n", style="bold cyan")
            text.append(f"Mount Point : {part.mountpoint}\n")
            text.append(f"Dosya Sist. : {part.fstype}\n")
            text.append(f"Opsiyonlar  : {part.opts}\n")
            text.append("-" * 40 + "\n", style="dim")

        return text



    def disk_io_speed(self):
        now = time.time()
        io = psutil.disk_io_counters()

        dt = now - self._last_time
        if dt == 0:
            return Text("IO hesaplanıyor...\n")

        read_speed = (io.read_bytes - self._last_io.read_bytes) / dt / (1024**2)
        write_speed = (io.write_bytes - self._last_io.write_bytes) / dt / (1024**2)

        self._last_io = io
        self._last_time = now

        text = Text()
        text.append(f"Okuma Hızı : {read_speed:.2f} MB/s\n", style="green")
        text.append(f"Yazma Hızı : {write_speed:.2f} MB/s\n", style="orange1")
        return text



  


    def disk_health(self):
        text = Text()
        system = platform.system()

        if system == "Windows":
            try:
                import wmi

                c = wmi.WMI()

                for disk in c.Win32_DiskDrive():
                    text.append(f"Disk: {disk.Model}\n", style="bold green")
                    text.append(f"Status: {disk.Status}\n")
                    text.append("-" * 30 + "\n", style="dim")

            except Exception as e:
                text.append(f"Disk health error: {e}", style="red")

        elif system == "Linux":
            try:
                result = subprocess.run(
                    ["lsblk", "-d", "-o", "NAME,MODEL,SIZE"],
                    capture_output=True,
                    text=True,
                    check=True
                )

                text.append("Disk Bilgileri\n", style="bold green")
                text.append(result.stdout)

            except Exception as e:
                text.append(f"Disk bilgisi alınamadı: {e}", style="red")

        else:
            text.append(f"Desteklenmeyen işletim sistemi: {system}", style="red")

        return text



if __name__ == "__main__":
    disk = Disk()
    disk.disk_usage()
    disk.disk_io_info()

