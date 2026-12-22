# Ember benchmark results

Machine: AMD64 Family 25 Model 68 Stepping 1, AuthenticAMD | Windows 10 | Python 3.11.9 | LLVM 22.1.0 | linker: gcc.EXE
Native times are the best of 5 runs and include process start-up; Python times are the best of 1 run(s). Starting an empty native Ember program takes 33.6 ms on this machine.

## IR size (instructions in defined functions)

| Benchmark | -O0 instr | -O2 instr | reduction | -O0 alloca | -O2 alloca | -O0 load+store | -O2 load+store |
|---|---:|---:|---:|---:|---:|---:|---:|
| collatz | 80 | 29 | 64% | 6 | 0 | 27 | 0 |
| fib | 23 | 18 | 22% | 1 | 0 | 5 | 0 |
| matmul | 200 | 78 | 61% | 18 | 3 | 64 | 6 |
| primes_trial | 65 | 27 | 58% | 5 | 0 | 21 | 0 |
| sieve | 61 | 27 | 56% | 5 | 1 | 21 | 2 |

## Execution time

| Benchmark | Output | Ember -O0 | Ember -O2 | Python | -O2 vs -O0 | -O2 vs Python | outputs match |
|---|---|---:|---:|---:|---:|---:|:---:|
| collatz | `837799 524` | 858.2 ms | 143.9 ms | 24180 ms | 6.0x | 168x | yes |
| fib | `9227465` | 79.7 ms | 52.8 ms | 2135 ms | 1.5x | 40x | yes |
| matmul | `367192894` | 118.7 ms | 48.3 ms | 4455 ms | 2.5x | 92x | yes |
| primes_trial | `78498` | 206.9 ms | 160.6 ms | 5955 ms | 1.3x | 37x | yes |
| sieve | `664579` | 99.2 ms | 51.2 ms | 4292 ms | 1.9x | 84x | yes |

## Compile time (source to linked executable)

| Benchmark | -O0 | -O2 |
|---|---:|---:|
| collatz | 1129 ms | 730 ms |
| fib | 590 ms | 600 ms |
| matmul | 588 ms | 629 ms |
| primes_trial | 609 ms | 612 ms |
| sieve | 609 ms | 596 ms |
