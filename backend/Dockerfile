FROM python:3.11-slim

# libgomp1: PaddlePaddle; libgl1/libglib2.0-0: OpenCV/Paddle imports; libzbar0: barcode reading (pyzbar)
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 libzbar0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless \
 && pip install --no-cache-dir --no-deps opencv-python-headless==4.11.0.86 \
 && pip install --no-cache-dir reportlab==5.0.1 pyzbar==0.1.9 google-genai==2.25.0 \
 && pip install --no-cache-dir protobuf==3.20.2

COPY . .
ENV PYTHONIOENCODING=utf-8 \
    CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
