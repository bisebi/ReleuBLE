# display_util.py
# Clasa pentru a gestiona display-ul OLED 128x64 (SSD1306 compatibil)

from machine import Pin, I2C
import framebuf
# Asigurați-vă că librăria ssd1306.py (sau similară) este pe placa Pico W
try:
    from ssd1306 import SSD1306_I2C
except ImportError:
    print("WARNING: Librăria ssd1306.py nu a fost găsită. Afișajul nu va funcționa.")
    # Definiție dummy pentru a preveni erorile fatale în main.py
    class SSD1306_I2C: 
        def __init__(self, *args, **kwargs): 
            print("[OLED DUMMY] Initializat.")
        def init_display(self): pass
        def fill(self, color): pass
        def text(self, *args, **kwargs): print(f"[OLED SIMULAT] Text: {args[0]}")
        def show(self): pass
        def poweroff(self): print("[OLED SIMULAT] Oprit.")


# Configurația I2C standard pentru Pico W (I2C0)
I2C_SDA_PIN = 4 # GP4 (Pin 6)
I2C_SCL_PIN = 5 # GP5 (Pin 7)
OLED_WIDTH = 128
OLED_HEIGHT = 64

class OLEDDisplay:
    """
    Clasă pentru a gestiona ecranul OLED I2C 128x64.
    """
    def __init__(self, width=OLED_WIDTH, height=OLED_HEIGHT, sda_pin=I2C_SDA_PIN, scl_pin=I2C_SCL_PIN):
        
        # Inițializarea magistralei I2C
        # Folosim I2C(0) și pinii GP4/GP5
        self.i2c = I2C(0, scl=Pin(scl_pin), sda=Pin(sda_pin), freq=400000)
        
        # Caută adresa OLED-ului (tipic 0x3C sau 0x3D)
        devices = self.i2c.scan()
        if not devices:
            print("[OLED] Eroare: Nu s-a găsit niciun dispozitiv I2C. Verifică cablajul (GP4/GP5).")
            self.display = None
            return

        print(f"[OLED] Dispozitive I2C găsite la adresele: {[hex(d) for d in devices]}")
        
        # Asumăm că primul dispozitiv găsit este OLED-ul
        try:
            self.display = SSD1306_I2C(width, height, self.i2c, addr=devices[0])
            self.display.init_display()
            print(f"[OLED] Afișaj inițializat la adresa: {hex(devices[0])}")
        except Exception as e:
            print(f"[OLED] Eroare la inițializarea SSD1306: {e}")
            self.display = None


    def clear(self):
        """Șterge ecranul."""
        if self.display:
            self.display.fill(0) # 0 = Negru

    def show_status(self, temp, humidity, relay_state, conn_status):
        """Afișează temperatura, umiditatea și starea releului/conexiunii pe ecran."""
        if not self.display:
            # Afișăm în consolă dacă display-ul nu este disponibil
            print(f"[OLED SIMULAT] Status: Conn={conn_status}, Releu={'ON' if relay_state else 'OFF'}, T={temp:.1f} C, H={humidity:.0f} %")
            return

        self.clear()
        
        # 0. Titlu
        self.display.text("PICO-RELAY v1", 0, 0, 1)

        # 1. Starea Conexiunii (Rândul 2)
        conn_text = "BLE: " + ("CONNECTED" if conn_status else "ADVERTISING")
        self.display.text(conn_text, 0, 16, 1)

        # 2. Starea Releului (Rândul 3)
        relay_text = f"RELEU: {'ON' if relay_state else 'OFF'}"
        self.display.text(relay_text, 0, 32, 1)

        # 3. Temperatura (Rândul 4)
        temp_text = f"TEMP: {temp:.1f} C"
        self.display.text(temp_text, 0, 48, 1)
        
        # 4. Umiditatea (Ultimul rând, împărțit cu Temperatura)
        # Mutăm Umiditatea la dreapta jos
        humidity_text = f"UMID: {humidity:.0f} %"
        # Coordonatele (coloană, rând)
        self.display.text(humidity_text, 64, 48, 1) 

        self.display.show()

