
from chatbot.main import responder_con_contexto
from vision.clasificar_imagen import clasificar_imagen


class AgentePanchoBot:
    """
    Agente híbrido que coordina NLP, visión por computadora
    y respuestas del chatbot.
    """

    UMBRAL_CONFIANZA = 60.0

    def procesar(self, mensaje="", ruta_imagen=None, contexto=None):

        if contexto is None:
            contexto = {}

        try:
            # Procesamiento de imágenes
            if ruta_imagen:

                resultado = clasificar_imagen(ruta_imagen)

                if not isinstance(resultado, dict):
                    return {
                        "exito": False,
                        "respuesta": str(resultado),
                        "contexto": contexto
                    }

                categoria = resultado["categoria"]
                confianza = float(resultado["confianza"])

                if confianza < self.UMBRAL_CONFIANZA:
                    return {
                        "exito": False,
                        "tipo": "imagen",
                        "respuesta": (
                            "No pude identificar el producto "
                            "con suficiente seguridad. "
                            "Intenta con otra fotografía."
                        ),
                        "confianza": confianza,
                        "contexto": contexto
                    }

                nombres = {
                    "bolillo": "bolillo",
                    "feite": "feite",
                    "pan_dulce": "pan de dulce",
                    "pasteles": "pasteles"
                }

                producto = nombres.get(categoria, categoria)
                contexto["producto_actual"] = producto

                return {
                    "exito": True,
                    "tipo": "imagen",
                    "producto": producto,
                    "confianza": confianza,
                    "respuesta": (
                        f"Identifiqué el producto como: {producto}. "
                        "¿Quieres consultar su precio o realizar un pedido?"
                    ),
                    "contexto": contexto
                }

            # Procesamiento de texto
            if mensaje and mensaje.strip():

                respuesta = responder_con_contexto(
                    mensaje,
                    contexto
                )

                return {
                    "exito": True,
                    "tipo": "texto",
                    "respuesta": respuesta,
                    "contexto": contexto
                }

            return {
                "exito": False,
                "respuesta": "Escribe un mensaje o proporciona una imagen.",
                "contexto": contexto
            }

        except Exception as error:

            print(f"Error en AgentePanchoBot: {error}")

            return {
                "exito": False,
                "respuesta": (
                    "Ocurrió un problema al procesar tu solicitud. "
                    "Inténtalo nuevamente."
                ),
                "contexto": contexto
            }
