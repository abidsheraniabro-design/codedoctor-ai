# CodeDoctor AI with a real Android toolchain for APK builds.
# This image is large (JDK + Android SDK + Gradle). Use the default Dockerfile
# when you only need analysis, conversion, preview and screenshots.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    ANDROID_HOME=/opt/android-sdk \
    ANDROID_SDK_ROOT=/opt/android-sdk \
    CODEDOCTOR_GRADLE=gradle \
    CODEDOCTOR_DATA_DIR=/data \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-pip build-essential \
        openjdk-21-jdk-headless unzip curl ca-certificates git \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s "$(dirname "$(dirname "$(readlink -f "$(which java)")")")" /opt/java-home

ENV JAVA_HOME=/opt/java-home \
    PATH=/opt/gradle/bin:/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/platform-tools:$PATH

# Gradle 8.9 (AGP 8.7 compatible)
RUN curl -sSLo /tmp/gradle.zip https://services.gradle.org/distributions/gradle-8.9-bin.zip \
    && unzip -q /tmp/gradle.zip -d /opt \
    && ln -s /opt/gradle-8.9 /opt/gradle \
    && rm /tmp/gradle.zip

# Android command-line tools + a platform/build-tools pair used by generated wrappers.
RUN mkdir -p /opt/android-sdk/cmdline-tools \
    && curl -sSLo /tmp/cmdline-tools.zip https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip \
    && unzip -q /tmp/cmdline-tools.zip -d /tmp/cmdline-tools \
    && mv /tmp/cmdline-tools/cmdline-tools /opt/android-sdk/cmdline-tools/latest \
    && rm -rf /tmp/cmdline-tools /tmp/cmdline-tools.zip \
    && yes | sdkmanager --licenses >/dev/null \
    && sdkmanager "platform-tools" "platforms;android-35" "build-tools;35.0.0" >/dev/null \
    && chmod -R a+rX /opt/android-sdk /opt/gradle

WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r backend/requirements.txt
ENV PATH=/opt/venv/bin:$PATH

# Optional Flutter SDK support: build with --build-arg INSTALL_FLUTTER=true.
ARG INSTALL_FLUTTER=false
RUN if [ "$INSTALL_FLUTTER" = "true" ]; then \
        git clone --depth 1 --branch stable https://github.com/flutter/flutter.git /opt/flutter && \
        /opt/flutter/bin/flutter --version && \
        /opt/flutter/bin/flutter config --android-sdk /opt/android-sdk && \
        chmod -R a+rX /opt/flutter; \
    fi
ENV PATH=/opt/flutter/bin:$PATH

# Build the frontend in a throwaway stage inside this image to keep one Dockerfile.
COPY frontend/package.json frontend/package-lock.json /tmp/frontend/
RUN if ! command -v node >/dev/null; then \
        curl -sSL https://deb.nodesource.com/setup_20.x | bash - && \
        apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*; \
    fi \
    && cd /tmp/frontend && npm ci --no-audit --no-fund
COPY frontend/ /tmp/frontend/
RUN cd /tmp/frontend && npm run build \
    && mkdir -p /app/frontend \
    && cp -r dist /app/frontend/dist \
    && rm -rf /tmp/frontend

COPY backend ./backend
RUN mkdir -p /data && chmod 777 /data

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
