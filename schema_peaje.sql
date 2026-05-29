-- 1. Crear la base de datos si no existe y seleccionarla automáticamente
CREATE DATABASE IF NOT EXISTS sistema_peaje;
USE sistema_peaje;

-- 2. Crear la tabla para el registro de placas leídas
CREATE TABLE IF NOT EXISTS registro_placas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    numero_placa VARCHAR(15) NOT NULL,
    fecha_hora TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
