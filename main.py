import bluetooth
import struct
import machine
from micropython import const
from utime import sleep_ms
import ubinascii

# 1. Importul Modulului Auxiliar
# Asigură-te că fișierul ble_advertising.py (din repo-ul oficial Pico) este prezent pe Pico W
from ble_advertising import advertising_payload

# 2. Definirea UUID-urilor GATT personalizate
# Service: Identifică serviciul nostru unic de control al releului
_RELAY_SERVICE_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
# Characteristic: Punctul de date unde clientul va scrie (1 sau 0)
_RELAY_CHAR_UUID = bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")

# 3. Constante și Hardware
# Constante BLE (folosit pentru a specifica proprietățile Characteristic-ei)
_ADV_PROP_WRITE       = const(0x0008) # Write Without Response (Write Command)
_ADV_PROP_WRITE_REQ   = const(0x0010) # Write Request (Scriere cu Răspuns)
# Combinăm flag-urile de scriere
_RELAY_CHAR_PROPS = const(_ADV_PROP_WRITE | _ADV_PROP_WRITE_REQ) 

# Numele dispozitivului (scurtat pentru a preveni trunchierea pachetului de advertising)
_DEV_NAME = 'PicoR'

# Pin-ul GPIO la care este conectat releul
RELAY_PIN_NUM = 15
RELAY_PIN = machine.Pin(RELAY_PIN_NUM, machine.Pin.OUT)

# Stare inițială: Releul OPRIT (0)
relay_state = 0
RELAY_PIN.value(relay_state)

# 4. Definirea Structurii GATT
# Structure: Service (UUID), Characteristic (UUID, flags)
_RELAY_SERVICE = (
    _RELAY_SERVICE_UUID,
    (
        (_RELAY_CHAR_UUID, _RELAY_CHAR_PROPS,),  # Characteristic-a acceptă ambele tipuri de scriere
    ),
)
_GATT_TUPLE = (_RELAY_SERVICE,)

# Variabile globale pentru handler-uri
conn_handle = None
# Variabile globale pentru handle-urile Service și Characteristic
SERVICE_HANDLE = None
RELAY_CHAR_HANDLE = None 

# --- Funcții de Bază ---

def display_mac_address(ble_obj):
    """Obține și afișează adresa MAC Bluetooth (BLE) a dispozitivului."""
    try:
        addr_type, addr_bytes = ble_obj.config('mac')
        mac_hex = ubinascii.hexlify(addr_bytes, ':').decode().upper()
        print(f"Adresa MAC BLE: {mac_hex}")
        return mac_hex
    except Exception as e:
        print(f"Eroare la citirea adresei MAC: {e}")
        return "MAC Error"

def ble_advertise(ble_obj):
    """Începe Advertising-ul BLE."""
    payload = advertising_payload(
        services=[_RELAY_SERVICE_UUID], 
        name=_DEV_NAME
    )
    ble_obj.gap_advertise(500000, adv_data=payload)
    print(f"Începe Advertising sub numele: {_DEV_NAME}")


def ble_irq(event, data):
    """Handler pentru evenimentele IRQ (Interrupt Request) Bluetooth."""
    # SERVICE_HANDLE și RELAY_CHAR_HANDLE sunt citite, nu modificate, 
    # dar le includem pentru claritate și pentru a le face disponibile.
    global relay_state, conn_handle, SERVICE_HANDLE, RELAY_CHAR_HANDLE 

    if event == const(1):  # _IRQ_CENTRAL_CONNECT (Conexiune stabilită)
        conn_handle, addr_type, addr = data
        mac_addr = ubinascii.hexlify(addr, ':').decode().upper()
        print(f"\n[BLE] Conectat la: {mac_addr}")
        ble.gap_advertise(None)
        
    elif event == const(2):  # _IRQ_CENTRAL_DISCONNECT (Deconectare)
        conn_handle, addr_type, addr = data
        print("[BLE] Deconectat. Reîncepe Advertising...")
        ble_advertise(ble)
        
    elif event == const(3):  # _IRQ_GATTS_WRITE (Date scrise către o Characteristic)
        
        print("[TRACE] IRQ 3 (WRITE) primit.") 
        
        # CORECTARE UNPACKING
        if len(data) == 3:
            conn_handle, value_handle, response_needed = data
            print(f"[DEBUG] IRQ Write data (3 vals): Handle={value_handle}, Response={response_needed}")
        elif len(data) == 2:
            conn_handle, value_handle = data
            response_needed = False
            print(f"[DEBUG] IRQ Write data (2 vals): Handle={value_handle}")
        else:
            print(f"[Eroare IRQ] Format de date necunoscut: {data}")
            return
        
        # 💡 NOUA LOGICĂ DE VERIFICARE A HANDLE-ULUI
        handle_to_read = -1
        
        if value_handle == RELAY_CHAR_HANDLE:
            # Cazul standard: Handle-ul IRQ se potrivește cu Handle-ul Characteristic (10 == 10)
            handle_to_read = RELAY_CHAR_HANDLE
            print(f"[DEBUG] Characteristic Handles: Primite={value_handle}, Așteptate={RELAY_CHAR_HANDLE} (OK)")
            
        elif SERVICE_HANDLE is not None and value_handle == SERVICE_HANDLE:
            # Cazul special/bug firmware: IRQ se declanșează pe Handle-ul Serviciului (9), dar citim din Handle-ul Caracteristicii (10)
            handle_to_read = RELAY_CHAR_HANDLE
            print(f"[AVERTISMENT] IRQ primit pe Handle Serviciu ({SERVICE_HANDLE}). Se citește din Handle Caracteristică dedus ({RELAY_CHAR_HANDLE}).")
        
        else:
            print(f"[EROARE HANDLE] IRQ Handle ({value_handle}) nu se potrivește cu Serviciu ({SERVICE_HANDLE}) sau Caracteristică ({RELAY_CHAR_HANDLE}).")
            return


        if handle_to_read != -1:
            try:
                # Citirea valorii (ne așteptăm la un singur octet: 0x00 sau 0x01)
                # Folosim handle-ul dedus (10), chiar dacă IRQ a venit pe 9
                value = ble.gatts_read(handle_to_read)
                
                print(f"[BLE] Valoare primită (RAW): {value}") 
                
                # 'B' (unsigned char/octet), citim valoarea (0 sau 1)
                new_state = struct.unpack('<B', value)[0] 
                
                if new_state in [0, 1]:
                    print(f"[BLE] Valoare prelucrată: {new_state}") 

                    if new_state != relay_state:
                        relay_state = new_state
                        RELAY_PIN.value(relay_state)
                        status = "ON" if relay_state == 1 else "OFF"
                        print(f"[RELEU] Stare schimbată: {status} (Pin GP{RELAY_PIN_NUM})")
                    else:
                        status = "ON" if relay_state == 1 else "OFF"
                        print(f"[RELEU] Valoare primită, dar starea (curentă: {status}) nu s-a schimbat.")

                else:
                    print(f"[RELEU] Valoare nerecunoscută pentru releu (trebuie 0 sau 1): {new_state}")

            except Exception as e:
                print(f"[Eroare FATALĂ în Try Block] Citire/Scriere Characteristică: {e}")
                
# --- Bucla Principală de Execuție ---
if __name__ == "__main__":
    # 1. Inițializare Bluetooth
    ble = bluetooth.BLE()
    ble.active(True)
    ble.irq(ble_irq) # Setarea funcției de gestionare a evenimentelor

    # 2. Afișează Adresa MAC
    display_mac_address(ble)
    
    # 3. Crearea Structurii GATT și capturarea handle-urilor
    service_handles = ble.gatts_register_services(_GATT_TUPLE)
    
    # Debugging: Afișăm structura completă
    print(f"[DEBUG] Service Handles RAW: {service_handles}")
    
    # DEDUCȚIE HANDLE-URI:
    if len(service_handles) > 0 and len(service_handles[0]) > 0:
        # Cazul special: ((9,),) -> Handle Serviciu este 9.
        if len(service_handles[0]) == 1 and isinstance(service_handles[0][0], int):
            SERVICE_HANDLE = service_handles[0][0] # 9
            RELAY_CHAR_HANDLE = SERVICE_HANDLE + 1 # 10 (Deducem)
            print(f"[DEBUG] Handle extras prin deducție (H_Serv + 1): {RELAY_CHAR_HANDLE}")
        else:
            # Logică de fallback pentru alte structuri (păstrată pentru compatibilitate)
            try:
                # Încercare 1: Accesare simplă ((service_handle, char_handle),)
                SERVICE_HANDLE = service_handles[0][0]
                RELAY_CHAR_HANDLE = service_handles[0][1]
                print(f"[DEBUG] Handle extras presupunând structura: SERVICE={SERVICE_HANDLE}, CHAR={RELAY_CHAR_HANDLE}")
            except IndexError as e:
                print(f"[Eroare Fatală la Handle] Nu s-a putut extrage handle-ul caracteristicii din structura complexă: {e}")
                SERVICE_HANDLE = -1
                RELAY_CHAR_HANDLE = -1
    else:
        print("[Eroare Fatală la Handle] service_handles este gol sau structură nevalidă.")
        SERVICE_HANDLE = -1
        RELAY_CHAR_HANDLE = -1
            
    print(f"[GATT] Handle Serviciu: {SERVICE_HANDLE}, Handle Caracteristică: {RELAY_CHAR_HANDLE}")

    # 4. Pornește Advertising
    ble_advertise(ble)

    print("\n[INFO] Aștept conexiunea BLE...")
    
    # 5. Bucla de Menținere a Programului
    while True:
        # Menține programul activ.
        sleep_ms(100)
