# 1. Python 3.12 hafif resmi Linux imajı
FROM python:3.12-slim

# 2. Python loglarının tamponlanmadan anında terminale yazılması
ENV PYTHONUNBUFFERED=1

# 3. Konteyner içi çalışma dizini
WORKDIR /app

# 4. PostgreSQL sürücüsü için gerekli sistem derleyicileri
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*

# 5. Önce bağımlılıkları kur (Docker önbellek avantajı için)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 6. Proje dosyalarını (src, templates, data, sql) konteynere kopyala
COPY . .

# 7. Flask uygulamasının çalışacağı portu bildir
EXPOSE 5000

# 8. Konteyner başladığında çalışacak ana komut
CMD ["python", "src/app.py"]