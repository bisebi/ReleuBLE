# ble_core.py
# Gestionează inițializarea BLE, advertising-ul și evenimentele IRQ.

from micropython import const
import struct
import bluetooth

# Importă funcțiile auxiliare pentru payload
try:
    from ble_advertising import advertising_payload
except ImportError:
    # Asumăm că ble_advertising.py există și funcționează.
    print("WARNING: ble_advertising.py nu a fost găsit. Asigurați-vă că este pe placa.")
    def advertising_payload(*args, **kwargs): return b''

# UUID-urile serviciului și caracteristicii (folosite și în aplicația Android)
_IRQ_GATTS_WRITE = const(3)

# Serviciul Releu (Custom Service)
_RELAY_SERVICE_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
# Caracteristica Releu (Write Without Response)
_RELAY_CHAR_UUID = bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")
# Caracteristica Temperatură (vom adăuga un UUID nou)
# Exemplu: Folosim un UUID standard pentru Temperatura (0x2A6E)
_TEMP_CHAR_UUID = bluetooth.UUID(0x2A6E)


class BLEIRQCatcher:
    """
    Clasa de bază pentru gestionarea stării de conexiune și a evenimentelor de scriere.
    Callback-ul de control al releului va fi setat de main.py
    """
    def __init__(self, ble):
        self._ble = ble
        self._ble.irq(self._irq_handler)
        self.conn_handle = None
        self.on_write_callback = None

    def _irq_handler(self, event, data):
        """Handler general pentru toate evenimentele IRQ."""
        
        if event == _IRQ_GATTS_WRITE:
            # IRQ 3 (Scriere Caracteristică)
            conn_handle, attr_handle = data
            
            # Execută callback-ul de scriere (setat de main.py)
            if self.on_write_callback:
                self.on_write_callback(conn_handle, attr_handle)

        elif event == 1:
            # IRQ 1 (Conectare)
            self.conn_handle, _ = data
            print(f"[BLE] Conectat la: {self.conn_handle}")
        
        elif event == 2:
            # IRQ 2 (Deconectare)
            print(f"[BLE] Deconectat de la: {self.conn_handle}")
            self.conn_handle = None
            # Relansează Advertising-ul după deconectare
            self._ble.gap_advertise(100_000, adv_data=self._adv_payload)
            print("[INFO] Aștept conexiunea BLE...")


class RelayBLEService:
    """
    Gestionează serviciile GATT specifice pentru Releu și Senzor.
    """
    def __init__(self, ble):
        self._ble = ble
        self.RELAY_CHAR_HANDLE = -1
        self.TEMP_CHAR_HANDLE = -1
        self.SERVICE_HANDLE = -1

        # Definiția Serviciului Releu și a Caracteristicilor:
        # Releu: Scriere Fără Răspuns (0x04)
        RELAY_CHAR = (
            _RELAY_CHAR_UUID,
            bluetooth.FLAG_WRITE_NO_RESPONSE | bluetooth.FLAG_NOTIFY, # Adaugă NOTIFY pentru actualizări de stare
        )
        # Temperatură: Citire (0x02) și Notificare (0x10)
        TEMP_CHAR = (
            _TEMP_CHAR_UUID,
            bluetooth.FLAG_READ | bluetooth.FLAG_NOTIFY,
        )

        RELAY_SERVICE = (
            _RELAY_SERVICE_UUID,
            (RELAY_CHAR, TEMP_CHAR),
        )

        _GATT_TUPLE = (RELAY_SERVICE,)
        
        # Înregistrează Serviciile
        self._register_services(_GATT_TUPLE)

    def _register_services(self, gatt_tuple):
        """Înregistrează serviciile și extrage handle-urile necesare."""
        service_handles = self._ble.gatts_register_services(gatt_tuple)

        # Logica de extragere a handle-urilor (rezolvarea erorilor din sesiunea anterioară)
        # Service Handles RAW: ((H_Serv, (H_Char1, H_Char2), ...),)
        try:
            # Accesul la tuplul Serviciu Releu
            service_tuplu = service_handles[0]
            self.SERVICE_HANDLE = service_tuplu[0]
            
            # Handle-ul Caracteristicii Releu (prima caracteristică din tuplu, index [1][0])
            self.RELAY_CHAR_HANDLE = service_tuplu[1][0]
            
            # Handle-ul Caracteristicii Temperatură (a doua caracteristică din tuplu, index [1][1])
            self.TEMP_CHAR_HANDLE = service_tuplu[1][1]
            
            print(f"[GATT] Service Handle: {self.SERVICE_HANDLE}")
            print(f"[GATT] Releu Handle (Write): {self.RELAY_CHAR_HANDLE}")
            print(f"[GATT] Temp Handle (Read/Notify): {self.TEMP_CHAR_HANDLE}")

        except Exception as e:
            print(f"[Eroare FATALĂ la Handle] Nu s-au putut extrage handle-urile GATT: {e}")
            print("Încercare: Deducție bazată pe structura minimală ((H_Serv,),): H_Char = H_Serv + 1")
            
            # Logica de deducție (pentru firmware-ul care a dat eroarea ((9,),))
            if service_handles[0] and isinstance(service_handles[0], tuple):
                self.SERVICE_HANDLE = service_handles[0][0]
                self.RELAY_CHAR_HANDLE = self.SERVICE_HANDLE + 1
                self.TEMP_CHAR_HANDLE = self.SERVICE_HANDLE + 2
                print(f"[Deducție] Releu Handle: {self.RELAY_CHAR_HANDLE}, Temp Handle: {self.TEMP_CHAR_HANDLE}")
            else:
                print("Eroare de extragere persistentă.")

    def update_temperature(self, conn_handle, temp_celsius):
        """Actualizează valoarea temperaturii și trimite notificare (dacă este conectat)."""
        if self.TEMP_CHAR_HANDLE != -1:
            # Convertim valoarea Float (de exemplu, 25.5) într-un format binar (Little Endian Float)
            temp_data = struct.pack('<f', temp_celsius)
            
            # Scrie valoarea pe caracteristică
            self._ble.gatts_write(self.TEMP_CHAR_HANDLE, temp_data)
            
            # Trimite notificare clientului Android (dacă este activată)
            if conn_handle is not None:
                 self._ble.gatts_notify(conn_handle, self.TEMP_CHAR_HANDLE)
                 print(f"[BLE-Temp] Notificare trimisă: {temp_celsius}°C")
            else:
                 print(f"[BLE-Temp] Valoare actualizată local: {temp_celsius}°C")

