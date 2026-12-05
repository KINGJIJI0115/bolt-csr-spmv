FROM bolt-modulo-course:20261105-v3
WORKDIR /opt/csr-course
COPY frozen/ frozen/
COPY data/ data/
COPY tests/ tests/
COPY scripts/ scripts/
COPY src/ src/
COPY LICENSES/ LICENSES/
COPY content-manifest.json independent-source-manifest.json mul-add-on-v1.1.patch grouped-scalar-loop.patch LLVM-BASE.txt ./
RUN chmod +x frozen/llvm-bolt frozen/original frozen/pgo frozen/v11 frozen/old frozen/tail tests/*/original tests/*/pgo tests/*/old tests/*/tail
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "/opt/csr-course/scripts/run.py"]
