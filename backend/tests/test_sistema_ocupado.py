"""18/12/2026: el sistema no se apaga mientras se sincronizan cuentas."""
import threading
import time

from src.features.sistema import ocupado


def test_marca_y_espera():
    assert not ocupado.hay_sincronizacion()
    listo = threading.Event()

    def trabajo():
        with ocupado.sincronizando():
            listo.set()
            time.sleep(0.3)

    h = threading.Thread(target=trabajo)
    h.start()
    listo.wait(1)
    assert ocupado.hay_sincronizacion()
    assert ocupado.esperar_libre(maximo_s=2, paso_s=0.05)
    h.join()
    assert not ocupado.hay_sincronizacion()


def test_estado_informa_sincronizando():
    from fastapi.testclient import TestClient
    from src.main import app

    client = TestClient(app)
    r = client.get("/api/sesion/estado")
    assert r.status_code == 200 and r.json()["sincronizando"] is False
