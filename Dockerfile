FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 1000 atlas
WORKDIR /home/atlas/app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=atlas:atlas app.py ./
COPY --chown=atlas:atlas src ./src
COPY --chown=atlas:atlas .streamlit ./.streamlit
COPY --chown=atlas:atlas data/processed ./data/processed

USER atlas
EXPOSE 7860
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=7860", "--server.headless=true"]
