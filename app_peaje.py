import cv2
import numpy as np
import base64
import easyocr
import mysql.connector
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

# Configuración del servidor de base de datos MySQL (XAMPP)
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'sistema_peaje'
}

# Inicialización global de EasyOCR (Carga los pesos de red una sola vez al iniciar)
# Esto garantiza que el tiempo de reconocimiento por cada imagen sea menor a 2 segundos.
print("[INFO] Inicializando EasyOCR Reader (CPU)...")
reader = easyocr.Reader(['es', 'en'], gpu=False)
print("[INFO] EasyOCR listo para recibir peticiones.")

@app.route('/', methods=['GET', 'POST'])
def index():
    mensaje_servidor = request.args.get('mensaje')
    mensaje_tipo = request.args.get('tipo', 'success')
    
    if request.method == 'POST':
        # 1. Validar archivo
        if 'archivo_imagen' not in request.files:
            return "Archivo de imagen no enviado", 400
        
        file = request.files['archivo_imagen']
        if file.filename == '':
            return "No se ha seleccionado ningún archivo", 400

        # 2. Leer la imagen en memoria usando OpenCV
        filestr = file.read()
        npimg = np.frombuffer(filestr, np.uint8)
        img = cv2.imdecode(npimg, cv2.IMREAD_COLOR)
        
        if img is None:
            return "La imagen no es válida", 400

        # 3. Procesar con EasyOCR
        # Convertimos a escala de grises para optimizar la legibilidad del OCR en imágenes oscuras
        gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Ejecutar reconocimiento de texto
        ocr_resultados = reader.readtext(gris)
        
        resultados_json = None
        img_salida = img.copy()

        if ocr_resultados:
            # Ordenar por el nivel de confianza (el mayor primero)
            ocr_resultados = sorted(ocr_resultados, key=lambda x: x[2], reverse=True)
            
            # Tomamos la placa con mayor fiabilidad
            bbox, texto_placa, confianza = ocr_resultados[0]
            
            # Limpiar el texto (eliminar espacios innecesarios y pasar a mayúsculas)
            texto_placa = texto_placa.strip().upper().replace(" ", "")
            confianza_porcentaje = int(confianza * 100)
            
            # Determinar estado según fiabilidad (> 50% es óptimo)
            if confianza_porcentaje > 50:
                estado = "APROBADO"
                color_marcador = (0, 185, 16) # Verde esmeralda (BGR)
            else:
                estado = "ALERTA"
                color_marcador = (68, 68, 239) # Rojo coral (BGR)

            # Extraer puntos del cuadrilátero (bbox) para dibujar con OpenCV
            pts = np.array(bbox, dtype=np.int32)
            cv2.polylines(img_salida, [pts], isClosed=True, color=color_marcador, thickness=4)
            
            # Poner el texto sobre el recuadro
            x_min = int(min(pt[0] for pt in bbox))
            y_min = int(min(pt[1] for pt in bbox))
            
            cv2.putText(img_salida, f"{texto_placa} ({confianza_porcentaje}%)", (x_min, y_min - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color_marcador, 2)
            
            resultados_json = {
                "placa": texto_placa,
                "confianza": confianza_porcentaje,
                "estado": estado,
                "nombre_imagen": file.filename
            }
            
            # 4. Flujo Automático: Guardar en Base de Datos si la confianza > 50%
            if estado == "APROBADO":
                try:
                    conexion = mysql.connector.connect(**DB_CONFIG)
                    cursor = conexion.cursor()
                    query = "INSERT INTO registro_placas (numero_placa) VALUES (%s)"
                    cursor.execute(query, (texto_placa,))
                    conexion.commit()
                    cursor.close()
                    conexion.close()
                    mensaje_servidor = f"Placa '{texto_placa}' registrada de manera automática. Acceso Autorizado."
                    mensaje_tipo = "success"
                except Exception as e:
                    print(f"[ERROR DB] Error al guardar de manera automática: {e}")
                    mensaje_servidor = "Conexión a MySQL fallida. Verifique que XAMPP esté encendido."
                    mensaje_tipo = "danger"
            else:
                mensaje_servidor = "Lectura insegura. Requiere verificación del operador."
                mensaje_tipo = "danger"
                
        else:
            # No se detectó ningún texto en la fotografía
            resultados_json = {
                "placa": "NO DETECTADA",
                "confianza": 0,
                "estado": "ALERTA",
                "nombre_imagen": file.filename
            }
            mensaje_servidor = "No se pudo identificar texto en la placa. Ingrese el registro manualmente."
            mensaje_tipo = "danger"

        # 5. Convertir imagen procesada a Base64 para mostrar en el navegador
        _, buffer = cv2.imencode('.jpg', img_salida)
        imagen_base64 = base64.b64encode(buffer).decode('utf-8')
        
        return render_template('index_peaje.html', 
                               imagen_procesada=imagen_base64, 
                               resultados=resultados_json,
                               mensaje_servidor=mensaje_servidor,
                               mensaje_tipo=mensaje_tipo)
        
    return render_template('index_peaje.html', 
                           imagen_procesada=None, 
                           resultados=None,
                           mensaje_servidor=mensaje_servidor,
                           mensaje_tipo=mensaje_tipo)

@app.route('/registro_manual', methods=['POST'])
def registro_manual():
    # Flujo de Contingencia: Registro manual provisto por el operador humano
    placa_manual = request.form.get('placa_manual', '').strip().upper()
    nombre_imagen = request.form.get('nombre_imagen', 'manual_upload.jpg')
    
    if not placa_manual:
        return redirect(url_for('index', mensaje="La placa no puede estar vacía", tipo="danger"))
        
    try:
        conexion = mysql.connector.connect(**DB_CONFIG)
        cursor = conexion.cursor()
        query = "INSERT INTO registro_placas (numero_placa) VALUES (%s)"
        cursor.execute(query, (placa_manual,))
        conexion.commit()
        cursor.close()
        conexion.close()
        
        return redirect(url_for('index', 
                                mensaje=f"Placa '{placa_manual}' registrada manualmente con éxito. Barrera Abierta.", 
                                tipo="success"))
    except Exception as e:
        print(f"[ERROR DB] Error al registrar manualmente: {e}")
        return redirect(url_for('index', 
                                mensaje="Error al conectar con la base de datos de XAMPP.", 
                                tipo="danger"))

if __name__ == '__main__':
    app.run(debug=True, port=8000) # Corremos en el puerto 8000 para no chocar con el otro sistema
