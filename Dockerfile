FROM openjdk:17-slim

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv \
    hunspell \
    libvoikko1 voikko-fi python3-libvoikko \
    wget unzip curl \
    && rm -rf /var/lib/apt/lists/*

# Python deps
RUN pip3 install flask gunicorn

# LanguageTool
RUN mkdir -p /opt/languagetool && \
    wget -q "https://languagetool.org/download/LanguageTool-stable.zip" -O /tmp/lt.zip && \
    unzip -q /tmp/lt.zip -d /opt/languagetool && \
    rm /tmp/lt.zip

# Flatten LT directory (remove version subfolder)
RUN cd /opt/languagetool && \
    if ls -d LanguageTool-*/ 2>/dev/null; then \
        mv LanguageTool-*/* . 2>/dev/null || true; \
        rmdir LanguageTool-*/ 2>/dev/null || true; \
    fi

# Verify LT JAR exists
RUN ls /opt/languagetool/languagetool-server.jar || \
    (echo "ERROR: LT server JAR not found!" && find /opt/languagetool -name "*.jar" && exit 1)

# Hunspell dicts from apt
RUN apt-get update && apt-get install -y --no-install-recommends \
    hunspell-bg hunspell-cs hunspell-hu hunspell-hr \
    && rm -rf /var/lib/apt/lists/*

# Additional dicts from phunspell (et, nb)
COPY copy_dicts.py /tmp/copy_dicts.py
RUN pip3 install phunspell && \
    python3 /tmp/copy_dicts.py && \
    pip3 uninstall -y phunspell && \
    rm -rf /root/.cache/pip /tmp/copy_dicts.py

# Symlink apt hunspell dicts to /opt/dictionaries
RUN for f in /usr/share/hunspell/*.dic; do \
        base=$(basename "$f" .dic); \
        if [ ! -f "/opt/dictionaries/${base}.dic" ]; then \
            ln -s "$f" "/opt/dictionaries/${base}.dic"; \
            aff="${f%.dic}.aff"; \
            [ -f "$aff" ] && ln -s "$aff" "/opt/dictionaries/${base}.aff"; \
        fi; \
    done

# List installed dictionaries for verification
RUN echo "=== Installed dictionaries ===" && ls /opt/dictionaries/

# App
WORKDIR /app
COPY app.py .

EXPOSE 7860

CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:7860", "--timeout", "300", "--workers", "1", "--preload"]
