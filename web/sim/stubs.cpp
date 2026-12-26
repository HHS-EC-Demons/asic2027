// verilator asks which cpus it may use, wasm has no answer
#include <pthread.h>
#include <sched.h>

extern "C" {
int sched_getcpu() { return 0; }
int pthread_getaffinity_np(pthread_t, size_t, cpu_set_t*) { return 1; }
int pthread_setaffinity_np(pthread_t, size_t, const cpu_set_t*) { return 1; }
}
