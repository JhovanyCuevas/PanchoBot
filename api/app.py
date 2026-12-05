import json
import os
import tempfile
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.utils import secure_filename

from agente.agente import AgentePanchoBot
from chatbot.pedidos import registrar_pedido_web

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

agente = AgentePanchoBot()
EXTENSIONES_PERMITIDAS = {"png", "jpg", "jpeg", "webp"}


@app.errorhandler(413)
def archivo_demasiado_grande(_error):
    return jsonify({"exito": False, "respuesta": "La imagen supera el límite permitido de 8 MB."}), 413


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"estado": "activo", "aplicacion": "PanchoBot API"}), 200


@app.route("/api/chat", methods=["POST"])
def chat():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({"exito": False, "respuesta": "El cuerpo debe ser JSON."}), 400

    mensaje = datos.get("mensaje", "")
    contexto = datos.get("contexto", {})
    if not isinstance(mensaje, str):
        return jsonify({"exito": False, "respuesta": "El mensaje debe ser texto."}), 400
    if not isinstance(contexto, dict):
        return jsonify({"exito": False, "respuesta": "El contexto debe ser un objeto JSON."}), 400

    try:
        return jsonify(agente.procesar(mensaje=mensaje, contexto=contexto)), 200
    except Exception:
        app.logger.exception("Error al procesar mensaje")
        return jsonify({"exito": False, "respuesta": "Ocurrió un error al procesar tu mensaje."}), 500


@app.route("/api/imagen", methods=["POST"])
def imagen():
    if "imagen" not in request.files:
        return jsonify({"exito": False, "respuesta": "No se recibió ninguna imagen."}), 400

    archivo = request.files["imagen"]
    if not archivo.filename:
        return jsonify({"exito": False, "respuesta": "Selecciona una imagen."}), 400

    nombre = secure_filename(archivo.filename)
    extension = Path(nombre).suffix.lower().lstrip(".")
    if extension not in EXTENSIONES_PERMITIDAS:
        return jsonify({"exito": False, "respuesta": "Formato de imagen no permitido."}), 400

    try:
        contexto = json.loads(request.form.get("contexto", "{}"))
        if not isinstance(contexto, dict):
            raise ValueError("Contexto inválido")
    except (json.JSONDecodeError, ValueError):
        return jsonify({"exito": False, "respuesta": "El contexto enviado no es válido."}), 400

    ruta_temporal = None
    try:
        with tempfile.NamedTemporaryFile(suffix=f".{extension}", delete=False) as temporal:
            archivo.save(temporal)
            ruta_temporal = temporal.name

        resultado = agente.procesar(ruta_imagen=ruta_temporal, contexto=contexto)
        return jsonify(resultado), 200
    except Exception:
        app.logger.exception("Error al procesar imagen")
        return jsonify({"exito": False, "respuesta": "No fue posible procesar la imagen."}), 500
    finally:
        if ruta_temporal and os.path.exists(ruta_temporal):
            os.remove(ruta_temporal)


@app.route("/api/pedido", methods=["POST"])
def registrar_pedido():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({"exito": False, "mensaje": "Los datos deben enviarse en formato JSON."}), 400

    try:
        resultado = registrar_pedido_web(datos)
        if not resultado.get("exito"):
            return jsonify(resultado), 400
        return jsonify(resultado), 200
    except Exception:
        app.logger.exception("Error al registrar pedido")
        return jsonify({"exito": False, "mensaje": "Ocurrió un error al recibir el pedido."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
