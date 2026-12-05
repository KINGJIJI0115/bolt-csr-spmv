#include <fenv.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

void spmv(size_t, const uint64_t *, const uint32_t *, const double *,
          const double *, double *);

int main(void) {
  uint32_t ci[65];
  double a[65], x[65], y;
  unsigned different = 0, tests = 0;
  const int modes[] = {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO};
  for (unsigned mode = 0; mode < 4; ++mode) {
    if (fesetround(modes[mode]))
      return 2;
    for (unsigned n = 17; n <= 65; ++n) {
      uint64_t rp[2] = {0, n};
      for (unsigned j = 0; j < n; ++j) {
        ci[j] = j;
        a[j] = j == 0 ? -1.0 : j == 1 ? 0x1.0000000000001p0 : 0.0;
        x[j] = j == 1 ? 0x1.fffffffffffffp-1 : 1.0;
      }
      double separate = 0, fused = 0;
      for (unsigned j = 0; j < n; ++j) {
        volatile double product = a[j] * x[j];
        separate += product;
        fused = fma(a[j], x[j], fused);
      }
      spmv(1, rp, ci, a, x, &y);
      if (memcmp(&y, &separate, 8))
        return 3;
      different += memcmp(&separate, &fused, 8) != 0;
      ++tests;
    }
  }
  if (!different)
    return 4;
  fesetround(FE_TONEAREST);
  printf("{\"cases\":%u,\"different_from_fma\":%u,\"separate_rounding_preserved\":true}\n",
         tests, different);
  return 0;
}
