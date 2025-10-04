# DHT22 (AM2302) Sensor Control Module
# Pin de date: GP2
from machine import Pin
import utime

# Configuratia pentru DHT22 este pe pinul GP2
DHT_PIN = 2
MAX_UNCHANGED = 1000  # Timp maxim de așteptare pentru schimbarea stării
EXPECTED_BITS = 40    # DHT22 trimite 40 de biți de date

class DHTSensor:
    """Clasa pentru citirea datelor de temperatură și umiditate de la un senzor DHT22."""

    def __init__(self, pin_number=DHT_PIN):
        """Initializează senzorul pe pinul specificat."""
        self.pin = Pin(pin_number, Pin.OUT, Pin.PULL_DOWN)
        self.last_temp = 0.0
        self.last_hum = 0.0
        print(f"[DHT22] Senzor inițializat pe GP{pin_number}")

    def _wait(self, value, max_unchanged=MAX_UNCHANGED):
        """Așteaptă până când pinul își schimbă starea la 'value'."""
        unchanged = 0
        while self.pin.value() != value:
            unchanged += 1
            if unchanged > max_unchanged:
                # print("Eroare de Timeout la așteptare")
                return False
        return True

    def _read_data_raw(self):
        """Trimite semnalul de start și citește toți cei 40 de biți."""
        data = bytearray(5)
        
        # 1. Semnal de start (Output LOW 1ms, apoi HIGH 20-40us)
        self.pin.init(Pin.OUT, Pin.PULL_DOWN)
        self.pin.value(0)
        utime.sleep_ms(1)
        self.pin.value(1)
        # Scurtă pauză (20-40us), MicroPython ar trebui să gestioneze
        utime.sleep_us(30)
        
        # 2. Comută la intrare (Input) și așteaptă răspunsul de la senzor
        self.pin.init(Pin.IN, Pin.PULL_UP)
        
        # Senzorul trage în jos pentru 80us (Răspuns 1)
        if not self._wait(0):
            # print("Eroare 1: Senzorul nu răspunde (LOW)")
            return None
            
        # Senzorul trage în sus pentru 80us (Răspuns 2)
        if not self._wait(1):
            # print("Eroare 2: Senzorul nu răspunde (HIGH)")
            return None

        # 3. Senzorul trage în jos pentru 50us pentru a începe transmiterea datelor
        if not self._wait(0):
            return None

        # 4. Citirea celor 40 de biți
        for i in range(EXPECTED_BITS):
            # Așteaptă 50us LOW (semnalul de start al bitului)
            if not self._wait(1):
                # print(f"Eroare de sincronizare la bitul {i}")
                return None
            
            # Măsoară lățimea impulsului HIGH:
            # Scurt (26-28us) = 0
            # Lung (70us) = 1
            
            # MicroPython Pin Read Time: O citire imediată este cel mai bun mod
            start_time = utime.ticks_us()
            if not self._wait(0):
                # print(f"Eroare de citire la bitul {i} (nu s-a întors la LOW)")
                return None
            
            # Timpul în care pinul a fost HIGH
            pulse_duration = utime.ticks_diff(utime.ticks_us(), start_time)

            # Stabilim bitul (folosim 40us ca prag)
            data_bit = 1 if pulse_duration > 40 else 0

            # Stocăm bitul în buffer-ul de 5 octeți (40 de biți)
            data[i // 8] = (data[i // 8] << 1) | data_bit

        return data

    def read_data(self):
        """Citește senzorul, decodează datele și le stochează."""
        
        raw_data = self._read_data_raw()
        
        if raw_data is None:
            # print("[DHT22] Eroare: Citire eșuată sau timeout. Se returnează ultima valoare.")
            return self.last_temp, self.last_hum

        # Verificarea Checksum: Suma primilor 4 octeți trebuie să fie egală cu octetul 5 (CRC)
        checksum = (raw_data[0] + raw_data[1] + raw_data[2] + raw_data[3]) & 0xFF
        
        if checksum != raw_data[4]:
            # print(f"[DHT22] Eroare CRC: Calculat={checksum}, Primit={raw_data[4]}. Se returnează ultima valoare.")
            return self.last_temp, self.last_hum

        # Decodare date (pentru DHT22):
        # Bytes 0 și 1 = Umiditate (MSB/LSB)
        # Bytes 2 și 3 = Temperatură (MSB/LSB)

        humidity = ((raw_data[0] << 8) | raw_data[1]) / 10.0
        
        temp_raw = ((raw_data[2] & 0x7F) << 8) | raw_data[3]
        temperature = temp_raw / 10.0
        
        # Verificare bit de semn negativ (Bitul 7 al Byte-ului 2)
        if raw_data[2] & 0x80:
            temperature = -temperature
        
        # Dacă valorile par valide (nu sunt valori de eroare sau extreme)
        if -50 <= temperature <= 150 and 0 <= humidity <= 100:
            self.last_temp = round(temperature, 1)
            self.last_hum = round(humidity, 1)
            # print(f"[DHT22] Citire reușită: T={self.last_temp}°C, H={self.last_hum}%")
        else:
            # print(f"[DHT22] Eroare: Valori citite în afara intervalului normal. Se returnează ultima valoare.")
            pass # Păstrează ultima valoare validă

        return self.last_temp, self.last_hum

    def get_temperature(self):
        """Returnează ultima temperatură citită (sau 0.0 inițial)."""
        return self.last_temp

    def get_humidity(self):
        """Returnează ultima umiditate citită (sau 0.0 inițial)."""
        return self.last_hum

