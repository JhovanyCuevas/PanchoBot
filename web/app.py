import json
import os
import re
from datetime import date

import requests
import streamlit as st

API_URL = os.getenv("PANCHOBOT_API_URL", "http://127.0.0.1:5000").rstrip("/")
st.set_page_config(page_title="PanchoBot", page_icon="🥖", layout="centered")

if "mensajes" not in st.session_state:
    st.session_state.mensajes = []
if "contexto" not in st.session_state:
    st.session_state.contexto = {}
if "ultimo_pedido" not in st.session_state:
    st.session_state.ultimo_pedido = None

st.title("🥖 PanchoBot")
st.subheader("Asistente virtual de panadería")
st.write("Consulta productos, precios, sucursales y horarios. También puedes identificar productos mediante una fotografía o enviar una solicitud de pedido.")

with st.expander("Estado del servicio"):
    try:
        r = requests.get(f"{API_URL}/api/health", timeout=5)
        r.raise_for_status()
        st.success("PanchoBot está conectado.")
    except requests.RequestException:
        st.error("No se pudo conectar con Flask. Verifica que la API esté ejecutándose.")

st.divider()
st.subheader("Conversación")
for item in st.session_state.mensajes:
    with st.chat_message(item["rol"]):
        st.markdown(item["contenido"])

mensaje = st.chat_input("Escribe tu consulta...")
if mensaje:
    st.session_state.mensajes.append({"rol": "user", "contenido": mensaje})
    try:
        r = requests.post(
            f"{API_URL}/api/chat",
            json={"mensaje": mensaje, "contexto": st.session_state.contexto},
            timeout=60
        )
        r.raise_for_status()
        resultado = r.json()
        st.session_state.contexto = resultado.get("contexto", st.session_state.contexto)
        texto = resultado.get("respuesta", "No se recibió una respuesta.")
    except requests.Timeout:
        texto = "La solicitud tardó demasiado. Inténtalo nuevamente."
    except requests.HTTPError:
        texto = "La API rechazó la solicitud. Revisa los datos enviados."
    except requests.RequestException:
        texto = "No fue posible conectar con PanchoBot. Verifica que Flask esté activo."
    except ValueError:
        texto = "La API devolvió una respuesta no válida."
    st.session_state.mensajes.append({"rol": "assistant", "contenido": texto})
    st.rerun()

st.divider()
st.subheader("Identificar producto mediante fotografía")
imagen = st.file_uploader(
    "Selecciona una fotografía",
    type=["jpg", "jpeg", "png", "webp"],
    help="Tamaño máximo: 8 MB.",
    key="imagen_producto"
)

if imagen:
    st.image(imagen, caption="Fotografía seleccionada", width=320)
    if st.button("Identificar producto", type="primary"):
        
        contenido = imagen.getvalue()

        if len(contenido) > 8 * 1024 * 1024:
            st.error("La imagen supera el límite de 8 MB.")
        else:
            progreso = st.progress(0, text="Preparando imagen...")

            try:
                progreso.progress(15, text="Enviando imagen al servidor...")

                with st.spinner("PanchoBot está analizando la imagen..."):
                    progreso.progress(35, text="Procesando fotografía...")

                    r = requests.post(
                        f"{API_URL}/api/imagen",
                        files={
                            "imagen": (
                                imagen.name,
                                contenido,
                                imagen.type or "application/octet-stream"
                            )
                        },
                        data={
                            "contexto": json.dumps(
                                st.session_state.contexto,
                                ensure_ascii=False
                            )
                        },
                        timeout=120
                    )

                    progreso.progress(90, text="Interpretando resultados...")
                    r.raise_for_status()
                    resultado = r.json()

                st.session_state.contexto = resultado.get(
                    "contexto",
                    st.session_state.contexto
                )

                st.session_state.mensajes.append({
                    "rol": "user",
                    "contenido": "He compartido una fotografía."
                })

                st.session_state.mensajes.append({
                    "rol": "assistant",
                    "contenido": resultado.get(
                        "respuesta",
                        "No se recibió una respuesta."
                    )
                })

                progreso.progress(100, text="¡Análisis completado!")
                st.rerun()

            except requests.Timeout:
                progreso.empty()
                st.error("El análisis de la imagen tardó demasiado.")

            except requests.HTTPError:
                progreso.empty()
                try:
                    st.error(r.json().get("respuesta", "La API rechazó la imagen."))
                except ValueError:
                    st.error("La API rechazó la imagen.")

            except requests.RequestException:
                progreso.empty()
                st.error("No fue posible conectar con el servicio de visión.")

            except ValueError:
                progreso.empty()
                st.error("La API devolvió una respuesta no válida.")


st.divider()
with st.expander("Registrar un pedido", expanded=False):

    st.write(
        "Completa los datos para enviar una solicitud. "
        "La panadería deberá confirmar el precio y la disponibilidad."
    )



    with st.form("formulario_pedido", clear_on_submit=True):
        nombre = st.text_input("Nombre del cliente")
        producto = st.text_input("Producto que desea")
        cantidad = st.text_input("Cantidad")
        fecha = st.date_input(
            "Fecha de entrega",
            value=date.today(),
            min_value=date.today()
        )
        sucursal = st.selectbox(
            "Sucursal",
            ["Victoria", "San Juditas", "Conchita"]
        )
        telefono = st.text_input("Teléfono de contacto (opcional)")

        enviar = st.form_submit_button(
            "Enviar solicitud de pedido",
            type="primary"
        )

        if enviar:
            errores = []

            if not nombre.strip():
                errores.append("Escribe el nombre del cliente.")
            if not producto.strip():
                errores.append("Especifica el producto.")
            if not cantidad.strip():
                errores.append("Especifica la cantidad.")

            if telefono.strip():
                digitos = re.sub(r"\D", "", telefono)
                if not 10 <= len(digitos) <= 15:
                    errores.append(
                        "El teléfono debe contener entre 10 y 15 dígitos."
                    )

            if errores:
                for error in errores:
                    st.error(error)
            else:
                datos = {
                    "nombre": nombre.strip(),
                    "producto": producto.strip(),
                    "cantidad": cantidad.strip(),
                    "fecha": fecha.isoformat(),
                    "sucursal": sucursal,
                    "telefono": telefono.strip()
                }

                try:
                    r = requests.post(
                        f"{API_URL}/api/pedido",
                        json=datos,
                        timeout=30
                    )
                    r.raise_for_status()
                    resultado = r.json()

                    if resultado.get("exito"):
                        st.session_state.ultimo_pedido = resultado.get(
                            "pedido", datos
                        )
                        st.success(
                            "Solicitud recibida. La panadería deberá "
                            "confirmar el precio y la disponibilidad."
                        )
                    else:
                        st.error(
                            resultado.get(
                                "mensaje",
                                "No fue posible registrar la solicitud."
                            )
                        )

                except requests.Timeout:
                    st.error("El registro tardó demasiado. Inténtalo nuevamente.")
                except requests.HTTPError:
                    st.error("La API rechazó la solicitud.")
                except requests.RequestException:
                    st.error(
                        "No fue posible conectar con PanchoBot. "
                        "Verifica que Flask esté activo."
                    )
                except ValueError:
                    st.error("La API devolvió una respuesta no válida.")


if st.session_state.ultimo_pedido:
    pedido = st.session_state.ultimo_pedido
    with st.container(border=True):
        st.markdown("### Resumen de la solicitud")
        st.write(f"**Cliente:** {pedido.get('nombre', '')}")
        st.write(f"**Producto:** {pedido.get('producto', '')}")
        st.write(f"**Cantidad:** {pedido.get('cantidad', '')}")
        st.write(f"**Fecha de entrega:** {pedido.get('fecha', '')}")
        st.write(f"**Sucursal:** {pedido.get('sucursal', '')}")
        st.write(f"**Teléfono:** {pedido.get('telefono') or 'No proporcionado'}")
