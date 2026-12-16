import html
import os
import re
import sqlite3
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader

EXTENSIONES = (".pdf", ".docx", ".txt")
TOKEN = re.compile(r'\s*(?:(\()|(\))|"([^"]*)"(?:~(\d+))?|(&&|\|\||!|-(?=[\w"(]))|([^\s()"]+))')
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extraer(ruta):
    """Devuelve una lista de (ubicación, texto)."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".pdf":
        return [(f"Página {i}", p.extract_text() or "")
                for i, p in enumerate(PdfReader(ruta).pages, 1)]
    if ext == ".docx":
        with zipfile.ZipFile(ruta) as z:
            raiz = ElementTree.fromstring(z.read("word/document.xml"))
        parrafos = ("".join(t.text or "" for t in p.iter(W + "t")) for p in raiz.iter(W + "p"))
    else:
        with open(ruta, "rb") as f:
            datos = f.read()
        try:
            texto = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = datos.decode("cp1252", errors="replace")
        parrafos = texto.split("\n")
    return [(f"Párrafo {i}", t) for i, t in enumerate(parrafos, 1) if t.strip()]


def traducir(consulta):
    """Convierte la sintaxis tipo Lucene a FTS5. Devuelve (consulta, términos positivos)."""
    salida, positivos, grupos = [], [], []
    operando = negado = False  # operando: lo último fue un término o ")"
    consulta = consulta.strip()
    pos = 0
    while pos < len(consulta):
        m = TOKEN.match(consulta, pos)
        if not m:
            raise ValueError("Revisa las comillas de la consulta.")
        pos = m.end()
        abre, cierra, frase, dist, simbolo, palabra = m.groups()
        op = {"&&": "AND", "||": "OR", "!": "NOT", "-": "NOT"}.get(simbolo)
        if palabra in ("AND", "OR", "NOT"):
            op = palabra
        if op == "NOT":
            if salida and salida[-1] == "AND":
                salida.pop()
            elif not operando:
                raise ValueError("NOT necesita un término delante: informe NOT borrador")
            salida.append("NOT")
            operando, negado = False, True
        elif op:
            salida.append(op)
            operando = False
        elif cierra:
            salida.append(")")
            if grupos:
                grupos.pop()
            operando = True
        else:
            if operando:
                salida.append("AND")
            if abre:
                salida.append("(")
                grupos.append(negado or any(grupos))
                operando = negado = False
                continue
            if frase is not None:
                palabras = frase.split()
                if not palabras:
                    raise ValueError("Hay una frase vacía.")
                if dist:
                    term = "NEAR(%s, %s)" % (" ".join(f'"{p}"' for p in palabras), dist)
                else:
                    term = f'"{frase}"'
            else:
                prefijo = palabra.endswith("*")
                base = palabra[:-1] if prefijo else palabra
                if not base or any(c in base for c in "*?~"):
                    raise ValueError("Solo se admite * al final de la palabra (vent*).")
                term = f'"{base}"' + ("*" if prefijo else "")
            salida.append(term)
            if not (negado or any(grupos)):
                positivos.append(term)
            operando, negado = True, False
    if not salida:
        raise ValueError("Escribe algo para buscar.")
    return " ".join(salida), positivos


class Indice:
    def __init__(self, ruta_db):
        self.db = sqlite3.connect(ruta_db, timeout=30)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, ruta TEXT UNIQUE,
                mtime REAL, tam INTEGER);
            CREATE VIRTUAL TABLE IF NOT EXISTS f_docs USING fts5(texto,
                tokenize='unicode61 remove_diacritics 2');
            CREATE VIRTUAL TABLE IF NOT EXISTS f_frag USING fts5(texto, doc UNINDEXED,
                loc UNINDEXED, tokenize='unicode61 remove_diacritics 2');
        """)

    def borrar(self, doc):
        self.db.execute("DELETE FROM docs WHERE id=?", (doc,))
        self.db.execute("DELETE FROM f_docs WHERE rowid=?", (doc,))
        self.db.execute("DELETE FROM f_frag WHERE doc=?", (doc,))

    def indexar(self, ruta):
        ruta = os.path.abspath(ruta)
        info = os.stat(ruta)
        previo = self.db.execute("SELECT id, mtime, tam FROM docs WHERE ruta=?", (ruta,)).fetchone()
        if previo and previo[1:] == (info.st_mtime, info.st_size):
            return
        partes = extraer(ruta)
        if not any(t.strip() for _, t in partes):
            raise ValueError("sin texto (¿escaneado?)")
        with self.db:
            if previo:
                self.borrar(previo[0])
            doc = self.db.execute("INSERT INTO docs(ruta, mtime, tam) VALUES(?,?,?)",
                                  (ruta, info.st_mtime, info.st_size)).lastrowid
            self.db.execute("INSERT INTO f_docs(rowid, texto) VALUES(?,?)",
                            (doc, "\n".join(t for _, t in partes)))
            self.db.executemany("INSERT INTO f_frag(texto, doc, loc) VALUES(?,?,?)",
                                [(t, doc, loc) for loc, t in partes])

    def limpiar_borrados(self, carpeta):
        base = os.path.join(os.path.abspath(carpeta), "")
        with self.db:
            for doc, ruta in self.db.execute("SELECT id, ruta FROM docs").fetchall():
                if ruta.startswith(base) and not os.path.exists(ruta):
                    self.borrar(doc)

    def total(self):
        return self.db.execute("SELECT count(*) FROM docs").fetchone()[0]

    def buscar(self, consulta):
        fts, positivos = traducir(consulta)
        filas = self.db.execute(
            "SELECT d.id, d.ruta, d.tam FROM f_docs JOIN docs d ON d.id=f_docs.rowid "
            "WHERE f_docs MATCH ? ORDER BY rank LIMIT 200", (fts,)).fetchall()
        return filas, " OR ".join(positivos)

    def fragmentos(self, doc, terminos):
        filas = self.db.execute(
            "SELECT loc, snippet(f_frag, 0, char(1), char(2), '…', 24) FROM f_frag "
            "WHERE f_frag MATCH ? AND doc=? LIMIT 30", (terminos, doc)).fetchall()
        return [{"loc": loc, "texto": html.escape(t)
                 .replace("\x01", '<span style="background-color:#ffe566"><b>')
                 .replace("\x02", "</b></span>")} for loc, t in filas]
