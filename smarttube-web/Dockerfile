ARG BUILD_FROM
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8000
WORKDIR /app
COPY requirements.txt .
# deno lets yt-dlp solve YouTube's JavaScript checks, so more videos and qualities play
RUN pip install --no-cache-dir -r requirements.txt deno
COPY app.py run.sh ./
COPY static ./static
RUN chmod +x run.sh
CMD ["./run.sh"]
