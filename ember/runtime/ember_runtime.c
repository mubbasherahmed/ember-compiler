/* Ember run-time support library, linked into every native executable.
 *
 * The generated code calls these functions for printing and for run-time
 * errors (division by zero, array index out of bounds). In JIT mode the same
 * functions are provided by Python callbacks instead (see ember/driver.py).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

void ember_rt_print_int(int64_t v) { printf("%lld", (long long)v); }

void ember_rt_print_bool(int32_t v) { fputs(v ? "true" : "false", stdout); }

void ember_rt_print_str(const char *s) { fputs(s, stdout); }

void ember_rt_print_space(void) { putchar(' '); }

void ember_rt_print_newline(void) { putchar('\n'); }

void ember_rt_panic(const char *msg, int64_t line) {
    fflush(stdout);
    fprintf(stderr, "runtime error: %s (line %lld)\n", msg, (long long)line);
    exit(101);
}
