# Proyecto Red

Aplicacion Flask con simulacion de perfiles de corriente, ejecutada con Docker y respaldada por PostgreSQL.

## Que incluye

- Contenedor web para la app Flask
- Contenedor PostgreSQL para guardar simulaciones
- Volumen persistente para no perder los datos de la base
- Configuracion portable para subir a GitHub y correr en otra maquina con Docker

## Requisitos

- Docker Desktop o Docker Engine
- Docker Compose

## Importante

Esto funciona en otra computadora o en una placa que soporte Linux y Docker, por ejemplo una Raspberry Pi.

No funciona en microcontroladores puros como Arduino, ESP32 o STM32, porque esos equipos no pueden ejecutar Docker ni Python de este tipo.

## Como usarlo en otra maquina

1. Clona el repositorio:

```bash
git clone <URL_DE_TU_REPOSITORIO>
cd Proyecto_Red
```

2. Crea tu archivo de entorno a partir del ejemplo:

```bash
cp .env.example .env
```

En Windows PowerShell puedes usar:

```powershell
Copy-Item .env.example .env
```

3. Levanta los contenedores:

```bash
docker compose up --build -d
```

4. Abre la aplicacion en el navegador:

```text
http://localhost:8080
```

## Variables de entorno

El archivo `.env` controla puertos y credenciales:

```env
APP_PORT=8080
POSTGRES_PORT=5432
POSTGRES_DB=proyecto_red
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
```

## Comandos utiles

Levantar:

```bash
docker compose up --build -d
```

Ver estado:

```bash
docker compose ps
```

Ver logs:

```bash
docker compose logs -f
```

Detener:

```bash
docker compose down
```

Detener y borrar volumen de base de datos:

```bash
docker compose down -v
```

## Ver simulaciones guardadas

Entrar a PostgreSQL:

```bash
docker compose exec postgres psql -U postgres -d proyecto_red
```

Consultar datos:

```sql
SELECT id, mode, simulation_time, created_at
FROM simulation_runs
ORDER BY created_at DESC;
```

## Estructura

- `app.py`: aplicacion Flask
- `Dockerfile`: imagen de la app
- `docker-compose.yml`: orquestacion de web + PostgreSQL
- `templates/`: interfaz web
- `Datos_ciclo/`: archivos de entrada para simulacion

## GitHub

Sube estos archivos al repositorio:

- `app.py`
- `Dockerfile`
- `docker-compose.yml`
- `requirements.txt`
- `templates/`
- `Datos_ciclo/`
- `.dockerignore`
- `.env.example`
- `README.md`

No subas tu archivo `.env` real si contiene credenciales propias.
