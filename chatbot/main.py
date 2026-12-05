import re
import unicodedata
import threading
from pathlib import Path

import joblib
from nltk.tokenize import RegexpTokenizer
from nltk.stem import SnowballStemmer
from nltk.corpus import stopwords
from vision.clasificar_imagen import clasificar_imagen

import chatbot.productos as productos
import chatbot.pedidos as pedidos

BASE_DIR = Path(__file__).resolve().parent.parent
modelo_svm = joblib.load(BASE_DIR / "nlp" / "modelo_svm.pkl")
vectorizador = joblib.load(BASE_DIR / "nlp" / "vectorizador_tfidf.pkl")

tokenizer = RegexpTokenizer(r"\w+")
stemmer = SnowballStemmer("spanish")
stop_words = set(stopwords.words("spanish"))
stop_words.discard("no")
stop_words.discard("ni")

producto_seleccionado = None
esperando_producto = False
esperando_mayoreo = False
_contexto_lock = threading.RLock()


def normalizar_texto(texto):
    texto = texto.lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = texto.encode("ascii", "ignore").decode("utf-8")
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def procesar_mensaje(texto):
    tokens = tokenizer.tokenize(normalizar_texto(texto))
    tokens_limpios = [palabra for palabra in tokens if palabra not in stop_words]
    return " ".join(stemmer.stem(palabra) for palabra in tokens_limpios)


def identificar_intencion(mensaje):
    texto_procesado = procesar_mensaje(mensaje)
    if not texto_procesado:
        return None
    return modelo_svm.predict(vectorizador.transform([texto_procesado]))[0]


def identificar_producto(texto):
    texto = normalizar_texto(texto)
    productos_conocidos = [
        "pan de dulce", "pan dulce", "bolillo", "feite",
        "pasteles", "pastel", "pan de temporada"
    ]
    for producto in productos_conocidos:
        if producto in texto:
            if producto == "pan dulce":
                return "pan de dulce"
            if producto == "pastel":
                return "pasteles"
            return producto
    return None


def identificar_producto_imagen():
    # Se conserva para el modo de consola. La web usa el endpoint de imágenes.
    global producto_seleccionado, esperando_producto
    print("\nPanchoBot: Comparte la ruta de la imagen del producto.")
    ruta = input("Ruta de la imagen: ").strip().strip('"')
    resultado = clasificar_imagen(ruta)
    if not isinstance(resultado, dict):
        return resultado

    categoria = resultado["categoria"]
    confianza = resultado["confianza"]
    nombres = {
        "bolillo": "bolillo", "feite": "feite",
        "pan_dulce": "pan de dulce", "pasteles": "pasteles"
    }
    if confianza < 60:
        return (
            "No pude identificar el producto con suficiente seguridad.\n"
            f"Resultados: {resultado['probabilidades']}\n"
            "Intenta con otra fotografía."
        )

    producto_seleccionado = nombres.get(categoria, categoria)
    esperando_producto = False
    return (
        f"Identifiqué el producto como: {producto_seleccionado}.\n"
        f"Confianza del modelo: {confianza}%.\n"
        "¿Quieres consultar su precio o realizar un pedido?"
    )


def responder(mensaje):
    global producto_seleccionado, esperando_producto, esperando_mayoreo
    texto = normalizar_texto(mensaje)

    solicitudes_imagen = [
        "identificar imagen", "identificar una imagen",
        "identificar producto", "identificar un producto",
        "identificar fotografia", "identificar una fotografia",
        "identificar foto", "identificar una foto",
        "reconocer imagen", "reconocer una imagen",
        "reconocer producto", "reconocer un producto",
        "reconocer fotografia", "reconocer una fotografia",
        "reconocer foto", "reconocer una foto",
        "analizar imagen", "analizar una imagen",
        "analizar producto", "analizar un producto",
        "analizar fotografia", "analizar una fotografia",
        "analizar foto", "analizar una foto",
        "clasificar imagen", "clasificar una imagen",
        "clasificar producto", "clasificar una fotografia",
        "clasificar foto", "clasificar una foto",
        "que producto es", "que pan es", "que es esto",
        "hacen este", "hacen esto", "que tipo de pan es"
    ]
    if any(frase in texto for frase in solicitudes_imagen):
        return "Para identificar el producto, comparte una imagen en la sección correspondiente."


    # Detectar despedidas antes de procesar el contexto de mayoreo
    despedidas = [
        "adios",
        "hasta luego",
        "hasta pronto",
        "nos vemos",
        "me despido",
        "bye"
    ]

    if texto in despedidas:
        producto_seleccionado = None
        esperando_producto = False
        esperando_mayoreo = False
        return "¡Gracias por comunicarte con PanchoBot! Que tengas un excelente día."


    
    # Continuación de una solicitud de mayoreo
    if esperando_mayoreo:
        producto = identificar_producto(texto)

        coincidencia = re.search(
            r"\b(\d+)\s*(?:piezas?|pz|pzas|unidades?)?\b",
            texto
        )

        cantidad = int(coincidencia.group(1)) if coincidencia else None

        if not producto and not cantidad:
            return "Indícame qué producto necesitas y qué cantidad deseas."

        if not producto:
            return f"¿De qué producto necesitas las {cantidad} piezas?"

        if not cantidad:
            return f"¿Cuántas piezas de {producto} necesitas?"

        esperando_mayoreo = False
        producto_seleccionado = producto

        return (
            "He identificado tu solicitud de mayoreo:\n"
            f"- Producto: {producto}\n"
            f"- Cantidad: {cantidad} piezas\n\n"
            "Para enviar la solicitud de cotización a la panadería, "
            "completa el formulario de registro de pedido. "
            "El precio y la disponibilidad deberán confirmarse."
        )



    # Detección prioritaria de consultas sobre mayoreo
    solicitudes_mayoreo = [
        "mayoreo",
        "mayorista",
        "por mayoreo",
        "precio de mayoreo",
        "precios de mayoreo",
        "venta al mayoreo",
        "comprar al mayoreo",
        "compra por mayoreo"
    ]

    if any(frase in texto for frase in solicitudes_mayoreo):
        producto_seleccionado = None
        esperando_producto = False
        esperando_mayoreo = True

        return (
            "¡Sí! Podemos atender solicitudes de pan por mayoreo o reventa. "
            "Los precios dependen del producto y la cantidad solicitada.\n\n"
            "Para enviar la solicitud de cotización a la panadería, completa el formulario de registro de pedido.\n\n"
            "Nos pondremos en contacto contigo lo antes posible para darme la información necesaria"
        )


    if esperando_producto:
        producto = identificar_producto(texto)
        if producto:
            producto_seleccionado = producto
            esperando_producto = False
            return productos.consultar_precio(producto)
        return "No identifiqué el producto. ¿Puedes escribir su nombre?"

    intencion = identificar_intencion(mensaje)
    if intencion is None:
        return "No entendí tu consulta. ¿Puedes escribirla nuevamente?"

    if intencion == "consultar_precios":
        producto = identificar_producto(texto)
        if producto:
            producto_seleccionado = producto
            return productos.consultar_precio(producto)
        if producto_seleccionado:
            return productos.consultar_precio(producto_seleccionado)
        esperando_producto = True
        return "¿De qué producto quieres conocer el precio?"

    elif intencion == "mayoreo":
        producto_seleccionado = None
        esperando_producto = False
        return (
            "Podemos atender solicitudes de pan para reventa. "
            "Los precios dependen del producto y la cantidad solicitada. "
            "¿Qué productos y qué cantidad te interesan?"
        )

    elif intencion == "consultar_productos":
        producto = identificar_producto(texto)

        if producto:
            producto_seleccionado = producto
            return productos.consultar_precio(producto)

        return (
            f"{productos.mostrar_productos()}\n\n"
            "¿Sobre cuál producto te gustaría recibir información?"
        )



    elif intencion == "pasteles":
        return "Los pasteles se preparan bajo pedido. Escribe 'hacer pedido' para registrar tu solicitud."

    elif intencion == "horarios":
        return (
            "Contamos con dos horarios diferentes:"
            "\nSucursal Victoria: Lunes a domingo, de 7:00 a.m. a 10:00 p.m."
            "\nSucursal San Juditas y Conchita: Lunes a domingo, "
            "de 7:00 a.m. a 11:00 a.m. y de 4:00 p.m. a 9:00 p.m."
        )

    elif intencion == "sucursales":
        return (
            "Contamos con tres sucursales:"
            "\nVictoria: C. Nicolas Bravo #74, Barrio San Juan."
            "\nSan Juditas: Camino Viejo a Melchor Ocampo #53, Barrio San Miguel Otlica."
            "\nConchita: Cerrada Nicolas Bravo S/N, Barrio San Juan."
        )

    elif intencion == "registrar_pedido":
        return "Para registrar tu pedido, completa el formulario que aparece en esta página."

    elif intencion == "ayuda":
        return (
            "Puedo ayudarte con lo siguiente:"
            "\n- Consultar productos y precios."
            "\n- Conocer las sucursales y sus horarios."
            "\n- Solicitar pasteles y pedidos especiales."
            "\n- Consultar información para compras de mayoreo."
            "\n¿Qué información necesitas?"
        )

    elif intencion == "saludo":
        return "¡Hola! Soy PanchoBot. ¿En qué puedo ayudarte?"
    elif intencion == "despedida":
        return "¡Gracias por comunicarte con nosotros!"

    return "No entendí tu consulta. Puedes preguntar por productos, precios, ubicaciones o escribir 'hacer pedido'."


def responder_con_contexto(mensaje, contexto=None):
    global producto_seleccionado, esperando_producto, esperando_mayoreo
    if not isinstance(contexto, dict):
        contexto = {}

    # El bloqueo hace atómica la restauración/actualización del estado.
    # Cada sesión de Streamlit envía su propio contexto a través de la API.
    with _contexto_lock:
        producto_seleccionado = contexto.get("producto_actual")
        esperando_producto = bool(contexto.get("esperando_producto", False))
        esperando_mayoreo = bool(contexto.get("esperando_mayoreo", False))
        respuesta = responder(mensaje)
        contexto["producto_actual"] = producto_seleccionado
        contexto["esperando_producto"] = esperando_producto
        contexto["esperando_mayoreo"] = esperando_mayoreo

    return respuesta


def iniciar_chat():
    print("======================================")
    print("              PANCHOBOT")
    print("     Asistente virtual de panadería")
    print("Escribe 'salir' para terminar.")
    print("======================================")
    contexto = {}
    while True:
        mensaje = input("\nTú: ")
        if normalizar_texto(mensaje) == "salir":
            print("PanchoBot: ¡Gracias por comunicarte con nosotros!")
            break
        print(f"\nPanchoBot: {responder_con_contexto(mensaje, contexto)}")


if __name__ == "__main__":
    iniciar_chat()
