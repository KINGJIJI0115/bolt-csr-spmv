FROM bolt-modulo-course:20261105-v3
WORKDIR /opt/csr-course
COPY bin/ bin/
COPY data/ data/
COPY profiles/ profiles/
COPY solver/ solver/
COPY tests/ tests/
COPY src/ src/
COPY scripts/ scripts/
COPY lib/ lib/
COPY bolt/ bolt/
COPY LICENSES/ LICENSES/
COPY llvm-bolt content-manifest.json holdout-source-manifest.json v12-independent-source-manifest.json grouped-scalar-loop.patch LLVM-BASE.txt ./
RUN chmod +x llvm-bolt bin/* solver/*/original solver/*/pgo solver/*/old solver/*/tail solver/*/dispatch tests/*/original tests/*/pgo tests/*/old tests/*/tail tests/*/dispatch
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "/opt/csr-course/scripts/run.py"]
