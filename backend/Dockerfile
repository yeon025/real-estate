FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 로컬 개발(--reload)은 docker-compose.yml의 command가 오버라이드한다.
# $PORT는 Cloud Run이 주입(기본 8080); 로컬에서 그냥 docker run 할 때는 8000.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
