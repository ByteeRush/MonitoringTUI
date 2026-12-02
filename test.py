from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console
from rich.prompt import Prompt

class MyTerminal:
    def __init__(self):
        self.layout = Layout()
        self.console = Console()
        # Ekranı ikiye bölüyoruz: Üst kısım (Gövde), Alt kısım (Footer)
        self.layout.split_column(
            Layout(name="body", ratio=8),
            Layout(name="footer", size=3)
        )

    def render_ui(self, message="Sistem Hazır"):
        # Üst kısmı güncelle
        self.layout["body"].update(Panel(f"Ana İçerik Burada...\nDurum: {message}", title="Sistem Monitörü"))

        # Footer kısmına sadece görsel paneli koyuyoruz (henüz input değil)
        self.layout["footer"].update(Panel("Komut girmek için aşağıya yazın...", title="[bold cyan]Input[/]", border_style="blue"))

        # Ekranı temizleyip ana yapıyı basıyoruz
        self.console.clear()
        self.console.print(self.layout)

    def get_input(self):
        # Layout'u bastıktan hemen sonra Prompt.ask kullanarak
        # tam footer'ın olduğu hizada giriş bekliyoruz.
        return Prompt.ask("[bold magenta]/> [/]")

# Kullanım:
app = MyTerminal()
while True:
    app.render_ui()
    user_cmd = app.get_input() # Burada bekler, yazınca devam eder.

    if user_cmd == "exit":
        break

    # Gelen komuta göre işlem yap (örneğin fan bilgisi tazele)
    app.render_ui(f"Son komut: {user_cmd}")
