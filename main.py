# main.py
# Inițializarea sistemului și logica de legătură între BLE, Releu, Senzori și Afișaj.

import bluetooth
from machine import Pin
import time
import struct
import binascii # Folosit pentru afișarea MAC-ului

# Asigură-te că următoarele fișiere sunt pe placa Pico W:
# ble_core.py, relay_control.py, dht_sensor.py, display_util.py
from ble_core import BLEIRQCatcher, RelayBLEService
from relay_control import Relay # Releul este pe GP15
from dht_sensor import DHTSensor # DHT22 este pe GP2
from display_util import OLEDDisplay # OLED este pe I2C (GP4/GP5)

# Pinul Releului (Pinul 20 pe Pico W)
RELAY_GPIO_PIN = 15

# Inițializarea hardware-ului (obiecte globale)
ble = bluetooth.BLE()
ble_irq_handler = BLEIRQCatcher(ble)
relay_device = Relay(RELAY_GPIO_PIN, initial_state=0)
dht_sensor = DHTSensor()
oled_display = OLEDDisplay()

# Variabilă globală pentru serviciul BLE (pentru a fi accesibilă în main și callback)
relay_service = None 


def handle_ble_write(conn_handle, attr_handle):
    """
    Callback apelat de ble_core.py când primește un eveniment IRQ de scriere (WRITE)
    pentru o caracteristică (doar Releu în acest caz).
    """
    global relay_service 

    # Verifică dacă evenimentul este pentru caracteristica releului
    if attr_handle == relay_service.RELAY_CHAR_HANDLE:
        
        # 1. Citește datele trimise de aplicația Android (b'\x01' sau b'\x00')
        try:
            raw_value = ble.gatts_read(relay_service.RELAY_CHAR_HANDLE)
            
            if raw_value and len(raw_value) > 0:
                new_state = raw_value[0]
                print(f"[BLE] Valoare primită (RAW): {raw_value}")
                
                # 2. Setează starea releului
                if relay_device.set_state(new_state):
                    # 3. Trimite notificare înapoi (pentru sincronizare UI în Android)
                    relay_service._ble.gatts_notify(conn_handle, relay_service.RELAY_CHAR_HANDLE, raw_value)
                    
                    # 4. Actualizează afișajul OLED imediat
                    conn_status = True if ble_irq_handler.conn_handle else False
                    oled_display.show_status(
                        dht_sensor.get_temperature(), 
                        dht_sensor.get_humidity(), 
                        relay_device.get_state(), 
                        conn_status
                    )
                
        except Exception as e:
            print(f"[Eroare FATALĂ la scriere] Nu s-a putut citi sau acționa releul: {e}")
            
    
def main():
    """Funcția principală de execuție a programului."""
    global relay_service 

    # REZOLVARE ERROARE: Asigură-te că BLE este activ și stabil
    ble.active(False) # Dezactivează pentru a curăța starea veche
    time.sleep_ms(100)
    ble.active(True) # Activează din nou
    print("[BLE] Modul reinițializat și activat.")

    # Aici inițializăm serviciul GATT după ce BLE este activ și stabil
    relay_service = RelayBLEService(ble)


    # Afișează adresa MAC pentru debug
    mac_addr = binascii.hexlify(ble.config('mac')[1], ':').decode().upper()
    print(f"Adresa MAC BLE: {mac_addr}")

    # Setează callback-ul de scriere pentru IRQ handler
    ble_irq_handler.on_write_callback = handle_ble_write

    # Reclame (Advertising) începe automat la inițializare
    ble.gap_advertise(100_000, adv_data=ble_irq_handler._adv_payload)
    print("[INFO] Aștept conexiunea BLE...")

    # Variabile pentru bucla principală
    last_dht_read = 0
    # Senzorul DHT22 necesită minim 2 secunde între citiri. Folosim 10s pentru eficiență.
    DHT_READ_INTERVAL = 10 
    
    # Afișaj inițial
    oled_display.show_status(0.0, 0.0, 0, False) 


    # Buclează la nesfârșit
    while True:
        current_time = time.time()
        
        # 1. Citirea Senzorului DHT22 (la intervale regulate)
        if current_time - last_dht_read >= DHT_READ_INTERVAL:
            
            # Citirea datelor (stochează ultima citire reușită intern)
            temp_celsius, humidity_percent = dht_sensor.read_data()
            
            # 2. Actualizare BLE (Trimite Notificări)
            conn_status = ble_irq_handler.conn_handle
            if conn_status is not None:
                # Funcție care scrie valorile pe GATT și trimite notificările
                relay_service.update_measurement(conn_status, temp_celsius, humidity_percent)
            
            # 3. Actualizare Afișaj OLED
            oled_display.show_status(
                temp_celsius, 
                humidity_percent, 
                relay_device.get_state(), 
                conn_status is not None # True dacă e conectat, False altfel
            )
            
            last_dht_read = current_time
        
        time.sleep_ms(100) # O mică pauză pentru a nu bloca CPU-ul


if __name__ == "__main__":
    try:
        # Setează payload-ul de advertising (mutat aici pentru a folosi _RELAY_SERVICE_UUID)
        from ble_advertising import advertising_payload
        _RELAY_SERVICE_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
        adv_services = [_RELAY_SERVICE_UUID] # Adaugă UUID-ul serviciului principal
        ble_irq_handler._adv_payload = advertising_payload(
            name="PicoR", services=adv_services
        )
        
        main()
    except KeyboardInterrupt:
        print("Program oprit.")
        oled_display.clear()
        ble.active(False) # Dezactivează BLE la oprire
