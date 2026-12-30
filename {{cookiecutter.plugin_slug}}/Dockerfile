# Backend workload image: a uv-managed standalone CPython and the locked dependencies on a distroless glibc
# base (no shell or package manager). Python needs an interpreter, so a scratch image is not possible.
# distroless/python3 is avoided on purpose: it ships GNU readline (GPL-3.0) and Berkeley DB, which the
# license policy forbids. The standalone CPython bundles its own OpenSSL, SQLite and libedit-based readline.
# Builds natively for the runner's architecture; CI builds linux/amd64 and linux/arm64.
FROM ghcr.io/astral-sh/uv@sha256:985526cf2c514df2d1c7ad2d4bd795f5042f27c79fc97177d39c387cb36db78d AS build
# git fetches the FuzzyPeanut SDK at the commit pinned in uv.lock.
RUN apt-get update && apt-get install -y --no-install-recommends git=1:2.47.3-0+deb13u1 \
    ca-certificates=20250419+deb13u1 && rm -rf /var/lib/apt/lists/*
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_PYTHON_PREFERENCE=only-managed UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
# Install the interpreter and dependencies first so source edits reuse the cached layers.
COPY backend/.python-version backend/pyproject.toml backend/uv.lock ./
RUN uv python install && uv sync --locked --no-dev --no-install-project
# Remove what a server never uses, including every part whose license the policy forbids: _dbm statically links
# Berkeley DB (Sleepycat); _tkinter brings Tcl/Tk and X11. Also drops IDLE, pip, headers and manuals.
RUN cd /opt/python/cpython-*-linux-*-gnu && \
    rm -rf bin/idle3* bin/pip* bin/pydoc3* bin/*-config include share lib/pkgconfig lib/itcl* lib/libtcl* \
        lib/tcl9* lib/thread* lib/tk9* lib/python3.*/lib-dynload/_dbm.* lib/python3.*/lib-dynload/_tkinter.* \
        lib/python3.*/tkinter lib/python3.*/idlelib lib/python3.*/turtledemo lib/python3.*/ensurepip \
        lib/python3.*/pydoc_data && \
    rm -rf lib/python3.*/site-packages/* && \
    bin/python3 -c "import ssl, sqlite3, asyncio, decimal, ctypes, lzma, bz2, zlib"
COPY backend/src src
RUN uv sync --locked --no-dev --no-editable

# Unit tests and lint: `docker build --target test .` reuses the cached layers above.
FROM build AS test
COPY backend/tests tests
RUN uv sync --locked && uv run --no-sync ruff check src tests && uv run --no-sync pytest -q -p no:cacheprovider

FROM gcr.io/distroless/cc-debian13@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd AS runtime
COPY --from=build /opt/python /opt/python
COPY --from=build /app/.venv /app/.venv
COPY backend/migrations /usr/share/fp-plugin/migrations
COPY LICENSE THIRD_PARTY_LICENSES.md THIRD-PARTY-NOTICES.txt /usr/share/licenses/plugin/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 999:999
EXPOSE 8080
ENTRYPOINT ["/app/.venv/bin/fp-plugin-api"]
