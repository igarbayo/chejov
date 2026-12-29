"""Los fallos como los da un compilador: código, sitio exacto, frase subrayada, dónde se presenta y qué hacer."""
import re

from .documento import Documento

DUDA = "dudosa"
# regla -> (código, título, qué hacer). Los códigos no cambian nunca: se citan en excepciones y en conversaciones.
REGLAS = {
    "orden": ("CH01", "Se usa antes de presentarse", "Preséntalo antes, o remite con \\ref a la sección donde se presenta."),
    "sin-presentar": ("CH02", "Se usa y no se presenta", "Dilo con una frase la primera vez, o márcalo como ya conocido. Primero las que más se repiten por su cuenta, que suelen ser las que más importan."),
    "retomar": ("CH03", "Se presenta y no se retoma", "Úsalo más adelante, o quítalo."),
    "llegar": ("CH04", "No lleva a ninguna parte", "Ni se usa en las raíces ni ayuda a presentar algo que se use en ellas."),
    "nuevo-al-final": ("CH05", "Nuevo en las conclusiones", "Preséntalo antes."),
    "sin-fundar": ("CH06", "Afirmaciones sin nada detrás", "Cita una fuente, señala la tabla o figura que lo muestra, o quítala. Si no le hace falta apoyo, dilo en doc.toml con [[fundada]]."),
    "apoyo-flojo": ("CH07", "Afirmaciones con apoyo flojo", "Hay una razón o una cita cerca, pero la frase no señala su prueba. Mira si queda claro de dónde sale."),
    "no-aparece": ("CH08", "Está en la lista, pero no en el texto", "Quítalo de la lista o revisa cómo se escribe."),
    "sin-decidir": ("CH09", "Sin clasificar", "Clasifícalo en la página de clasificar. Hasta entonces el informe no es completo."),
    "excepcion-sobra": ("CH10", "Excepción que ya no hace falta", "Quítala de doc.toml."),
    DUDA: ("CH11", "La segunda opinión no está de acuerdo", "Mira la frase: o la regla se ha equivocado de clase, o la frase se entiende mal. No cambia ningún otro resultado."),
}
ANCHO = 100


def codigo(regla: str) -> str:
    return REGLAS[regla][0] if regla in REGLAS else f"CH:{regla}"


def trozo(doc: Documento, i: int, a: int, b: int, dice: str) -> list[str]:
    """La línea del texto con lo que interesa subrayado, recortada a lo que cabe."""
    f = doc.fs[i]
    u, v = f.tex.rfind("\n", 0, a) + 1, f.tex.find("\n", a)
    v = len(f.tex) if v < 0 else v
    b = min(b, v)
    x = max(u, a - ANCHO // 2)
    y = min(v, max(b, x + ANCHO))
    antes = ("…" if x > u else "") + f.tex[x:a]
    linea = re.sub(r"\s", " ", antes + f.tex[a:y] + ("…" if y < v else ""))
    n = str(f.linea(a))
    m = " " * len(n)
    return [f"{m}--> {doc.donde(i, a)}", f"{m} |", f"{n} | {linea}", f"{m} | {' ' * len(antes)}{'^' * max(1, b - a)} {dice}"]


def mensaje(doc: Documento, r: dict, f: dict) -> str:
    ind = {x.nombre: i for i, x in enumerate(doc.fs)}
    titulo, ayuda = REGLAS.get(f["regla"], ("", f"regla «{f['regla']}»", ""))[1:]
    nivel = "error" if f["nivel"] == "bloquea" else "aviso"
    o = [f"{nivel}[{codigo(f['regla'])}]: {titulo[0].lower() + titulo[1:]}: {f['concepto']}"]
    c = r["conceptos"].get(f["concepto"]) or r.get("candidatos", {}).get(f["concepto"])
    if "oracion" in f:
        x = r["oraciones"][f["oracion"]]
        o += trozo(doc, ind[x["fichero"]], x["ini"], x["fin"], f["texto"])
    elif c:
        ap = [(ind[n], a, b) for n, a, b, _ in c["apariciones"]]
        if f["regla"] == "orden":
            o += trozo(doc, *ap[f["usos"][0]], "se usa aquí" + (f", y {len(f['usos']) - 1} más" if len(f["usos"]) > 1 else ""))
        if "presentado" in c:
            o += trozo(doc, *ap[c["presentado"]], "se presenta aquí: " + "; ".join(c["pruebas"]))
        else:
            o += trozo(doc, *next(x for x in ap if not doc.fs[x[0]].en_titulo(x[1])), "; ".join(c["pruebas"]))
    else:
        o += [f"   --> {x}" for x in f["lugares"][:3]] + [f"   = {f['texto']}"]
    return "\n".join(o + ([f"   = ayuda: {ayuda}"] if ayuda else [])) + "\n"
