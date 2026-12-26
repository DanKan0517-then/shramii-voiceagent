FROM mongo:8.0-noble
RUN apt-get update && apt-get install -y --no-install-recommends postgresql python3 python3-pip && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt
COPY . .
ENTRYPOINT []
CMD ["sh", "start.sh"]
