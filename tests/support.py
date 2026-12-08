from contextlib import contextmanager
from threading import Thread

from app import AppServer
from kunci.storage import Archive


EXAMPLE = {
    "name": "Penempatan tutor",
    "attributes": "SISWA, MODUL, TUTOR",
    "dependencies": "SISWA, MODUL → TUTOR\nTUTOR → MODUL",
}


@contextmanager
def live_server(path):
    with AppServer(0, Archive(path)) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=2)
