# SuryaSetu website on a Hugging Face Space (Docker SDK, free CPU tier: 2 vCPU, 16 GB RAM).
# The Space holds only this file and README.md; the code and public data are fetched at build time.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /home/user/app
RUN git clone --depth 1 https://github.com/Mav-e-r-ick/SuryaSetu.git .
RUN pip install --no-cache-dir --user -r requirements-website.txt
RUN bash data/fetch_data.sh
EXPOSE 7860
# public-safe: no single-household series or bills; binds to all interfaces inside the container
CMD ["python", "tools/fullsite_serve.py", "--host", "0.0.0.0", "--port", "7860", "--public-safe"]
