# Build from the repo root:  docker build -f backend/Dockerfile -t hearthline .
FROM python:3.12-slim
WORKDIR /app
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/hearthline backend/hearthline
COPY frontend frontend
RUN pip install --no-cache-dir "./backend[server]"
ENV HEARTHLINE_FRONTEND=/app/frontend/dashboard HEARTHLINE_CALIB=/data/calibration.json
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "hearthline.api:app", "--host", "0.0.0.0", "--port", "8000"]
