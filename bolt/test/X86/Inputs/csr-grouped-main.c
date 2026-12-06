#include <stdint.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
struct state {uint64_t j,end,column,flags;double sum;};
extern void probe_entry(uint64_t,const uint32_t*,const double*,const double*,struct state*);
int main(void){
#ifdef FMA_REFERENCE
if(!__builtin_cpu_supports("fma"))return 0;
#endif
uint32_t ci[65];double a[65],x[64];uint64_t hash=0;
for(int k=0;k<64;k++)x[k]=(k-32)/17.0;
for(int k=0;k<65;k++){ci[k]=(k*13+7)%64;a[k]=(k%37-18)/31.0;}
for(uint64_t n=1;n<=65;n++){struct state s;memset(&s,0,sizeof s);probe_entry(n,ci,x,a,&s);
double ref=0;for(uint64_t j=0;j<n;j++){
#ifdef FMA_REFERENCE
ref=fma(a[j],x[ci[j]],ref);
#else
volatile double p=a[j]*x[ci[j]];ref+=p;
#endif
}
if(s.j!=n||s.end!=n||s.column!=ci[n-1]||s.flags!=0x44||memcmp(&s.sum,&ref,8))return 1;
uint64_t bits;memcpy(&bits,&s.sum,8);hash=hash*31+bits;}
printf("{\"exit_lengths\":65,\"flags\":68,\"hash\":\"%016lx\"}\n",hash);return 0;}
