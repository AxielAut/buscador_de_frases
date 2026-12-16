import os
import sys
import threading

from PySide6.QtCore import QObject, QStandardPaths, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from motor import EXTENSIONES, Indice


class Backend(QObject):
    progreso = Signal(int, int, str)
    terminado = Signal(str)

    def __init__(self, ruta_db):
        super().__init__()
        self.ruta_db = ruta_db
        self.indice = Indice(ruta_db)
        self.cancelado = threading.Event()
        self.terminos = ""

    @Slot("QVariantList")
    def indexarArchivos(self, urls):
        self._lanzar([QUrl(u).toLocalFile() for u in urls], None)

    @Slot(str)
    def indexarCarpeta(self, url):
        self._lanzar([], QUrl(url).toLocalFile())

    def _lanzar(self, archivos, carpeta):
        self.cancelado.clear()
        threading.Thread(target=self._indexar, args=(archivos, carpeta), daemon=True).start()

    def _indexar(self, archivos, carpeta):
        errores, hechos = [], 0
        try:
            indice = Indice(self.ruta_db)  # SQLite: una conexión por hilo
            if carpeta:
                indice.limpiar_borrados(carpeta)
                archivos = [os.path.join(r, n) for r, _, nombres in os.walk(carpeta)
                            for n in nombres
                            if n.lower().endswith(EXTENSIONES) and not n.startswith("~$")]
            for i, ruta in enumerate(archivos, 1):
                if self.cancelado.is_set():
                    break
                self.progreso.emit(i, len(archivos), os.path.basename(ruta))
                try:
                    if not ruta.lower().endswith(EXTENSIONES):
                        raise ValueError("formato no admitido")
                    indice.indexar(ruta)
                    hechos += 1
                except Exception as e:
                    errores.append(f"{os.path.basename(ruta)}: {e}")
            resumen = f"Procesados: {hechos}. Con error: {len(errores)}."
            if errores:
                resumen += "\n" + "\n".join(errores[:5])
        except Exception as e:
            resumen = f"No se pudo indexar: {e}"
        self.terminado.emit(resumen)

    @Slot()
    def cancelar(self):
        self.cancelado.set()

    @Slot(result=int)
    def total(self):
        return self.indice.total()

    @Slot(str, result="QVariantMap")
    def buscar(self, consulta):
        try:
            filas, self.terminos = self.indice.buscar(consulta)
        except ValueError as e:
            return {"error": str(e), "docs": []}
        except Exception:
            return {"error": "Consulta no válida. Revisa la ayuda.", "docs": []}
        docs = [{"id": i, "ruta": r, "nombre": os.path.basename(r),
                 "carpeta": os.path.dirname(r),
                 "tipo": os.path.splitext(r)[1][1:].upper(),
                 "tam": f"{max(1, t // 1024)} KB"} for i, r, t in filas]
        return {"error": "", "docs": docs}

    @Slot(int, result="QVariantList")
    def fragmentos(self, doc):
        return self.indice.fragmentos(doc, self.terminos)

    @Slot(str, result=bool)
    def abrir(self, ruta):
        return os.path.exists(ruta) and QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    app.setApplicationName("BuscadorDocumentos")
    QQuickStyle.setStyle("Material")
    datos = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    os.makedirs(datos, exist_ok=True)
    backend = Backend(os.path.join(datos, "indice.db"))
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"backend": backend})
    engine.load(QUrl.fromLocalFile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Main.qml")))
    sys.exit(app.exec() if engine.rootObjects() else 1)
