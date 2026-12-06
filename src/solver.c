#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

/* No fast-math, reassociation or FP contraction is requested by this source. */
#ifndef SPMV_DEFAULT_INLINE
__attribute__((noinline))
#endif
void spmv(size_t rows, const uint64_t *rp, const uint32_t *ci,
          const double *a, const double *x, double *y) {
  for (size_t r = 0; r < rows; ++r) {
    double s = 0;
    for (uint64_t j = rp[r]; j < rp[r + 1]; ++j)
      s += a[j] * x[ci[j]];
    y[r] = s;
  }
}

typedef struct {
  size_t n, nnz;
  uint64_t *rp;
  uint32_t *ci;
  double *a;
} Matrix;
static double now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}
static int diagnostic;
static double spmv_seconds;
static uint64_t spmv_calls;
static void multiply(const Matrix *m, const double *x, double *y) {
  double t = diagnostic ? now() : 0;
  spmv(m->n, m->rp, m->ci, m->a, x, y);
  if (diagnostic)
    spmv_seconds += now() - t;
  ++spmv_calls;
}
static double dot(size_t n, const double *x, const double *y) {
  double s = 0;
  for (size_t i = 0; i < n; ++i)
    s += x[i] * y[i];
  return s;
}
static uint64_t bits(double x) {
  uint64_t v;
  memcpy(&v, &x, 8);
  return v;
}
static uint64_t mix(uint64_t h, uint64_t v) {
  return (h ^ v) * UINT64_C(1099511628211);
}
static uint64_t next(uint64_t *s) {
  *s ^= *s << 13;
  *s ^= *s >> 7;
  *s ^= *s << 17;
  return *s;
}
static void fail(const char *s) {
  fprintf(stderr, "%s\n", s);
  exit(2);
}
static void *alloc(size_t n, size_t s) {
  void *p = calloc(n ? n : 1, s);
  if (!p)
    fail("allocation failed");
  return p;
}
static Matrix read_matrix(const char *path) {
  FILE *f = fopen(path, "rb");
  if (!f)
    fail("matrix open failed");
  uint64_t h[4];
  struct stat st;
  if (fstat(fileno(f), &st) || fread(h, 8, 4, f) != 4 ||
      h[0] != UINT64_C(0x3152434454455354) || !h[1] || h[1] != h[2] ||
      h[1] > 10000000 || h[3] > 1000000000 ||
      (uint64_t)st.st_size != 32 + 8 * (h[1] + 1) + 12 * h[3])
    fail("invalid square CSR");
  Matrix m = {h[1], h[3], alloc(h[1] + 1, 8), alloc(h[3], 4), alloc(h[3], 8)};
  if (fread(m.rp, 8, m.n + 1, f) != m.n + 1 ||
      fread(m.ci, 4, m.nnz, f) != m.nnz || fread(m.a, 8, m.nnz, f) != m.nnz ||
      fclose(f))
    fail("matrix read failed");
  if (m.rp[0] || m.rp[m.n] != m.nnz)
    fail("invalid row pointers");
  for (size_t i = 0; i < m.n; ++i)
    if (m.rp[i] > m.rp[i + 1])
      fail("invalid row pointers");
  for (size_t i = 0; i < m.nnz; ++i)
    if (m.ci[i] >= m.n || !isfinite(m.a[i]))
      fail("invalid matrix entry");
  return m;
}

/* True-residual verification and deterministic restart prevent accepting a
 * small recursive residual after accumulated rounding error. */
static int solve(const Matrix *m, const double *b, double *x,
                 const double *invdiag, int pcg, size_t maxiter, FILE *trace,
                 uint64_t *trace_hash, size_t *iterations,
                 double *relative_residual) {
  size_t n = m->n;
  double *r = alloc(n, 8), *z = alloc(n, 8), *p = alloc(n, 8),
         *ap = alloc(n, 8), *truth = alloc(n, 8);
  memset(x, 0, n * 8);
  memcpy(r, b, n * 8);
  double bn = sqrt(dot(n, b, b));
  if (!(bn > 0) || !isfinite(bn))
    fail("invalid right hand side norm");
  for (size_t i = 0; i < n; ++i)
    p[i] = z[i] = pcg ? r[i] * invdiag[i] : r[i];
  double rho = dot(n, r, z);
  int converged = 0;
  *iterations = 0;
  for (size_t k = 0; k < maxiter; ++k) {
    multiply(m, p, ap);
    double denom = dot(n, p, ap);
    if (!(denom > 0) || !isfinite(denom) || !(rho > 0) || !isfinite(rho))
      break;
    double alpha = rho / denom;
    for (size_t i = 0; i < n; ++i) {
      x[i] += alpha * p[i];
      r[i] -= alpha * ap[i];
    }
    double recursive = sqrt(dot(n, r, r)) / bn;
    *iterations = k + 1;
    uint64_t entry[2] = {k + 1, bits(recursive)};
    *trace_hash = mix(mix(*trace_hash, entry[0]), entry[1]);
    if (trace && fwrite(entry, 8, 2, trace) != 2)
      fail("trace write failed");
    int restart = 0;
    if (recursive < 1e-10) {
      multiply(m, x, truth);
      for (size_t i = 0; i < n; ++i)
        truth[i] = b[i] - truth[i];
      double rel = sqrt(dot(n, truth, truth)) / bn;
      *trace_hash = mix(*trace_hash, bits(rel));
      if (trace && fwrite(&rel, 8, 1, trace) != 1)
        fail("trace write failed");
      if (rel < 1e-10) {
        converged = 1;
        break;
      }
      memcpy(r, truth, n * 8);
      restart = 1;
    }
    for (size_t i = 0; i < n; ++i)
      z[i] = pcg ? r[i] * invdiag[i] : r[i];
    double next_rho = dot(n, r, z), beta = next_rho / rho;
    for (size_t i = 0; i < n; ++i)
      p[i] = restart ? z[i] : z[i] + beta * p[i];
    rho = next_rho;
  }
  multiply(m, x, truth);
  for (size_t i = 0; i < n; ++i)
    truth[i] = b[i] - truth[i];
  *relative_residual = sqrt(dot(n, truth, truth)) / bn;
  converged =
      converged && isfinite(*relative_residual) && *relative_residual < 1e-10;
  free(r);
  free(z);
  free(p);
  free(ap);
  free(truth);
  return converged;
}

int main(int argc, char **argv) {
  double process_start = now();
  if (argc < 5 || argc > 7)
    fail("usage: solver matrix.csr rhs_count seed cg|pcg [output-prefix|-] "
         "[diagnostic]");
  char *end;
  errno = 0;
  unsigned long rhs = strtoul(argv[2], &end, 10);
  if (errno || *end || !rhs || rhs > 4096)
    fail("invalid rhs count");
  uint64_t seed = strtoull(argv[3], &end, 10);
  if (*end || !seed)
    fail("invalid seed");
  int pcg = !strcmp(argv[4], "pcg");
  if (!pcg && strcmp(argv[4], "cg"))
    fail("invalid solver");
  diagnostic = argc == 7 && !strcmp(argv[6], "diagnostic");
  Matrix m = read_matrix(argv[1]);
  size_t n = m.n;
  double *b = alloc(n, 8), *x = alloc(n, 8), *known = alloc(n, 8),
         *inverse = alloc(n, 8);
  for (size_t i = 0; i < n; ++i) {
    double d = 0;
    for (uint64_t j = m.rp[i]; j < m.rp[i + 1]; ++j)
      if (m.ci[j] == i)
        d += m.a[j];
    if (pcg && (!(d > 0) || !isfinite(d)))
      fail("Jacobi requires a finite positive diagonal");
    inverse[i] = pcg ? 1. / d : 1.;
  }
  FILE *sol = NULL, *trace = NULL;
  if (argc >= 6 && strcmp(argv[5], "-")) {
    size_t len = strlen(argv[5]) + 32;
    char *name = alloc(len, 1);
    snprintf(name, len, "%s.solution.f64", argv[5]);
    sol = fopen(name, "wb");
    snprintf(name, len, "%s.trace.bin", argv[5]);
    trace = fopen(name, "wb");
    free(name);
    if (!sol || !trace)
      fail("output open failed");
  }
  size_t maxiter = n * 20;
  if (maxiter < 1000)
    maxiter = 1000;
  if (maxiter > 50000)
    maxiter = 50000;
  uint64_t trace_hash = UINT64_C(1469598103934665603),
           solution_hash = trace_hash, residual_hash = trace_hash;
  size_t iterations = 0;
  unsigned long completed = 0;
  double max_residual = 0;
  double solve_start = now();
  for (unsigned long k = 0; k < rhs; ++k) {
    for (size_t i = 0; i < n; ++i)
      known[i] = ((int)(next(&seed) % 2003) - 1001) / 1009.;
    multiply(&m, known, b);
    size_t it;
    double rel;
    int ok =
        solve(&m, b, x, inverse, pcg, maxiter, trace, &trace_hash, &it, &rel);
    iterations += it;
    completed += ok;
    max_residual = fmax(max_residual, rel);
    residual_hash = mix(residual_hash, bits(rel));
    for (size_t i = 0; i < n; ++i)
      solution_hash = mix(solution_hash, bits(x[i]));
    if (sol && fwrite(x, 8, n, sol) != n)
      fail("solution write failed");
  }
  double seconds = now() - solve_start;
  if (sol && (fclose(sol) || fclose(trace)))
    fail("output close failed");
  double total = now() - process_start;
  printf("{\"schema\":\"csr-solver-output-v1\",\"rhs\":%lu,\"converged\":%lu,"
         "\"iterations\":%zu,\"max_iterations_per_rhs\":%zu,\"relative_true_"
         "residual\":%.17g,\"solution_hash\":\"%016" PRIx64
         "\",\"residual_hash\":\"%016" PRIx64 "\",\"trace_hash\":\"%016" PRIx64
         "\",\"solve_seconds\":%.9f,\"in_process_seconds\":%.9f,\"spmv_seconds_"
         "diagnostic\":%.9f,\"spmv_calls\":%" PRIu64 ",\"diagnostic\":%s}\n",
         rhs, completed, iterations, maxiter, max_residual, solution_hash,
         residual_hash, trace_hash, seconds, total, spmv_seconds, spmv_calls,
         diagnostic ? "true" : "false");
  free(b);
  free(x);
  free(known);
  free(inverse);
  free(m.rp);
  free(m.ci);
  free(m.a);
  return 0;
}
